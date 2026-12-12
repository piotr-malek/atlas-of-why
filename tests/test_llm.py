import json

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
