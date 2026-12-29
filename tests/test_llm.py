import json
import subprocess

import httpx
import pytest
from pydantic import BaseModel, ValidationError

from atlas import embed, llm


class Answer(BaseModel):
    river: str
    country: str


def ollama(replies: list[str], seen: list[dict]):
    replies = iter(replies)

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append(body)
        if request.url.path == "/api/embed":
            return httpx.Response(200, json={"embeddings": [[0.1, 0.2, 0.3]] * len(body["input"])})
        return httpx.Response(
            200, json={"message": {"content": next(replies)}, "prompt_eval_count": 40, "eval_count": 9}
        )

    return llm.Ollama(transport=httpx.MockTransport(handler))


def test_prompt_file_has_version_and_renders():
    p = llm.prompt("smoke")
    assert p.id == "smoke-1"
    assert "Vembanad" in p.render({"lake": "Vembanad"})


def test_chat_json_validates_logs_and_sends_schema(con):
    seen: list[dict] = []
    client = ollama(['{"river": "Pamba", "country": "India"}'], seen)
    answer, result = llm.chat_json(
        con, llm.prompt("smoke"), {"lake": "Vembanad"}, Answer, step="smoke", entity="v", client=client
    )
    assert answer == Answer(river="Pamba", country="India")
    assert not result.cached
    assert seen[0]["format"]["required"] == ["river", "country"]
    assert seen[0]["options"]["num_ctx"] == client.settings["num_ctx"]
    row = con.execute("SELECT step, status, prompt_version, prompt_tokens, output_tokens FROM runs").fetchone()
    assert row == ("smoke", "ok", "smoke-1", 40, 9)


def test_same_input_is_served_from_runs(con):
    seen: list[dict] = []
    client = ollama(['{"river": "Pamba", "country": "India"}'], seen)
    args = (con, llm.prompt("smoke"), {"lake": "Vembanad"}, Answer)
    llm.chat_json(*args, step="smoke", entity="v", client=client)
    answer, result = llm.chat_json(*args, step="smoke", entity="v", client=client)
    assert result.cached and answer.river == "Pamba"
    assert len(seen) == 1


def test_invalid_json_is_retried_once(con):
    seen: list[dict] = []
    client = ollama(['{"river": "Pamba"}', '{"river": "Pamba", "country": "India"}'], seen)
    answer, result = llm.chat_json(
        con, llm.prompt("smoke"), {"lake": "Vembanad"}, Answer, step="smoke", entity="v", client=client
    )
    assert answer.country == "India"
    assert len(seen) == 2
    assert result.prompt_tokens == 80


def test_two_invalid_answers_log_an_error(con):
    client = ollama(['{"river": 1}', "{}"], [])
    with pytest.raises(ValidationError):
        llm.chat_json(con, llm.prompt("smoke"), {"lake": "V"}, Answer, step="smoke", entity="v", client=client)
    assert con.execute("SELECT status FROM runs").fetchone() == ("error",)


def test_stale_counts_flag_old_prompt_versions(con):
    con.execute(
        "INSERT INTO runs (step, entity, input_hash, prompt_version, status, started_at) "
        "VALUES ('smoke', 'v', 'h', 'smoke-0', 'ok', now())"
    )
    assert llm.stale_counts(con) == {"smoke": 1}


def test_embed_batches_and_logs(con):
    seen: list[dict] = []
    client = ollama([], seen)
    vectors = embed.embed(con, [f"text {i}" for i in range(40)], step="embed", entity="e", client=client)
    assert len(vectors) == 40
    assert [len(b["input"]) for b in seen] == [16, 16, 8]
    assert con.execute("SELECT output FROM runs WHERE step = 'embed'").fetchone()[0] == '{"count": 40, "dims": 3}'


def claude_runner(stdout: dict, seen: list[dict]):
    def run(cmd, **kwargs):
        seen.append({"cmd": cmd, **kwargs})
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(stdout), stderr="")

    return run


def test_claude_code_returns_structured_output_and_tokens(con):
    seen: list[dict] = []
    reply = {
        "is_error": False,
        "structured_output": {"river": "Pamba", "country": "India"},
        "usage": {"input_tokens": 5, "cache_read_input_tokens": 30, "output_tokens": 7},
    }
    client = llm.ClaudeCode(runner=claude_runner(reply, seen))
    answer, _ = llm.chat_json(
        con, llm.prompt("smoke"), {"lake": "Vembanad"}, Answer, step="draft", entity="v", client=client
    )
    assert answer.river == "Pamba"
    cmd = seen[0]["cmd"]
    assert cmd[cmd.index("--model") + 1] == client.claude["models"]["draft"]
    assert cmd[cmd.index("--tools") + 1] == ""
    assert "--allowedTools" not in cmd
    assert "Vembanad" in seen[0]["input"]
    assert con.execute("SELECT prompt_tokens, output_tokens FROM runs").fetchone() == (35, 7)


def test_claude_code_passes_tools_and_reports_a_full_usage_window(con):
    seen: list[dict] = []
    client = llm.ClaudeCode(runner=claude_runner({"is_error": True, "result": "5-hour limit reached"}, seen))
    with pytest.raises(llm.ClaudeLimit):
        client.chat("opus", "s", "u", {}, tools=["WebSearch", "Bash"], allowed=["WebSearch", "Bash(fetch:*)"])
    cmd = seen[0]["cmd"]
    assert cmd[cmd.index("--tools") + 1] == "WebSearch,Bash"
    assert cmd[cmd.index("--allowedTools") + 1] == "WebSearch Bash(fetch:*)"


def test_the_writing_steps_ask_for_their_effort_and_the_others_do_not(con):
    commands = []

    def run(cmd, input, **kwargs):
        commands.append(cmd)
        out = {"is_error": False, "structured_output": {"ok": True, "word": "hi"}, "usage": {}}
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(out), stderr="")

    client = llm.ClaudeCode(runner=run)
    assert client.effort_for("draft") == "xhigh" and client.effort_for("verify") is None
    client.chat("m", "s", "u", {}, effort=client.effort_for("draft"))
    client.chat("m", "s", "u", {}, effort=client.effort_for("verify"))
    assert commands[0][commands[0].index("--effort") + 1] == "xhigh" and "--effort" not in commands[1]
