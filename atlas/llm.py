import json
import os
import subprocess
from dataclasses import dataclass
from functools import cache
from importlib import resources
from string import Template

import duckdb
import httpx
import yaml
from pydantic import BaseModel, ValidationError

from atlas import config, runs


@dataclass(frozen=True)
class Prompt:
    name: str
    version: int
    system: str
    user: Template

    @property
    def id(self) -> str:
        return f"{self.name}-{self.version}"

    def render(self, variables: dict) -> str:
        return self.user.substitute(variables)


@cache
def prompt(name: str) -> Prompt:
    text = (resources.files("atlas.prompts") / f"{name}.md").read_text()
    _, front, body = text.split("---\n", 2)
    meta = yaml.safe_load(front)
    return Prompt(name=name, version=int(meta["version"]), system=meta.get("system", "").strip(), user=Template(body))


def current_prompt_versions() -> dict[str, int]:
    return {
        item.name.removesuffix(".md"): prompt(item.name.removesuffix(".md")).version
        for item in resources.files("atlas.prompts").iterdir()
        if item.name.endswith(".md")
    }


class Ollama:
    def __init__(self, transport: httpx.BaseTransport | None = None):
        settings = config.settings()["models"]
        self.settings = settings
        self.client = httpx.Client(base_url=settings["ollama_url"], timeout=1800, transport=transport)

    def chat(self, model: str, system: str, user: str, schema: dict, num_ctx: int, temperature: float) -> dict:
        messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": user}]
        response = self.client.post(
            "/api/chat",
            json={
                "model": model,
                "messages": messages,
                "stream": False,
                "think": False,
                "format": schema,
                "options": {
                    "num_ctx": num_ctx,
                    "temperature": temperature,
                    "num_predict": self.settings["num_predict"],
                },
            },
        )
        response.raise_for_status()
        return response.json()

    def model_for(self, step: str) -> str:
        return self.settings["chat"]

    def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        response = self.client.post("/api/embed", json={"model": model, "input": texts, "truncate": True})
        response.raise_for_status()
        return response.json()["embeddings"]


class ClaudeLimit(RuntimeError):
    """Claude Code refused a call because a usage window is full; rerun later and cached steps are skipped."""


class ClaudeCode:
    """Claude Code in headless mode (`claude -p`) on the user's subscription: no API key, no tools unless asked."""

    def __init__(self, runner=subprocess.run):
        self.settings = config.settings()["models"]
        self.claude = config.settings()["claude"]
        self.runner = runner

    def model_for(self, step: str) -> str:
        return self.claude["models"].get(step, self.claude["models"]["default"])

    def effort_for(self, step: str) -> str | None:
        return self.claude.get("effort", {}).get(step)

    def chat(
        self,
        model: str,
        system: str,
        user: str,
        schema: dict,
        num_ctx: int = 0,
        temperature: float = 0,
        tools: list[str] | None = None,
        allowed: list[str] | None = None,
        effort: str | None = None,
    ) -> dict:
        cmd = [self.claude["bin"], "-p", "--model", model, "--tools", ",".join(tools or [])]
        cmd += ["--strict-mcp-config", "--setting-sources", "", "--no-session-persistence"]
        cmd += ["--system-prompt", system, "--output-format", "json", "--json-schema", json.dumps(schema)]
        if effort:
            cmd += ["--effort", effort]
        if tools:
            cmd += ["--allowedTools", " ".join(allowed or tools)]
        workdir = config.ROOT / "data" / "claude"
        workdir.mkdir(parents=True, exist_ok=True)
        done = self.runner(
            cmd,
            input=user,
            capture_output=True,
            text=True,
            cwd=workdir,
            env={**os.environ, **self.claude.get("env", {})},
            timeout=self.claude["timeout_s"],
        )
        try:
            reply = json.loads(done.stdout)
        except json.JSONDecodeError as e:
            raise RuntimeError(f"claude -p gave no JSON (exit {done.returncode}): {done.stderr[-500:]}") from e
        if reply.get("is_error") or reply.get("structured_output") is None:
            message = str(reply.get("result", ""))
            if "limit" in message.lower():
                raise ClaudeLimit(message)
            raise RuntimeError(f"claude -p failed: {message[:500]}")
        usage = reply.get("usage", {})
        prompt_tokens = sum(
            usage.get(k, 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
        )
        return {
            "message": {"content": json.dumps(reply["structured_output"])},
            "prompt_eval_count": prompt_tokens,
            "eval_count": usage.get("output_tokens", 0),
            "cost_usd": reply.get("total_cost_usd"),
        }


def default_client() -> "Ollama | ClaudeCode":
    return ClaudeCode()


def chat_json[T: BaseModel](
    con: duckdb.DuckDBPyConnection,
    p: Prompt,
    variables: dict,
    schema: type[T],
    *,
    step: str,
    entity: str,
    model: str | None = None,
    num_ctx: int | None = None,
    refresh: bool = False,
    client: "Ollama | ClaudeCode | None" = None,
    tools: list[str] | None = None,
    allowed: list[str] | None = None,
) -> tuple[T, runs.RunResult]:
    client = client or default_client()
    model = model or client.model_for(step)
    num_ctx = num_ctx or client.settings["num_ctx"]
    user = p.render(variables)
    json_schema = schema.model_json_schema()
    key = runs.input_hash(p.system, user, json_schema, num_ctx)

    def work() -> tuple[object, int, int, float | None]:
        prompt_tokens = output_tokens = 0
        cost = None
        message = user
        for attempt in range(2):
            extra = {"tools": tools, "allowed": allowed} if tools else {}
            if isinstance(client, ClaudeCode) and (effort := client.effort_for(step)):
                extra["effort"] = effort
            reply = client.chat(model, p.system, message, json_schema, num_ctx, client.settings["temperature"], **extra)
            prompt_tokens += reply.get("prompt_eval_count", 0)
            output_tokens += reply.get("eval_count", 0)
            if reply.get("cost_usd") is not None:
                cost = (cost or 0) + reply["cost_usd"]
            content = reply["message"]["content"]
            try:
                return schema.model_validate_json(content).model_dump(mode="json"), prompt_tokens, output_tokens, cost
            except ValidationError as e:
                if attempt == 1:
                    raise
                message = f"{user}\n\nYour previous answer was invalid:\n{e}\nAnswer again with valid JSON only."
        raise AssertionError("unreachable")

    result = runs.run_once(
        con, step=step, entity=entity, key=key, prompt_version=p.id, model=model, work=work, refresh=refresh
    )
    return schema.model_validate(result.output), result


def stale_counts(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    current = current_prompt_versions()
    rows = con.execute(
        "SELECT prompt_version, count(*) FROM runs WHERE status = 'ok' AND prompt_version IS NOT NULL GROUP BY 1"
    ).fetchall()
    stale: dict[str, int] = {}
    for version, n in rows:
        name, _, number = version.rpartition("-")
        if name in current and number.isdigit() and int(number) != current[name]:
            stale[name] = stale.get(name, 0) + n
    return stale
