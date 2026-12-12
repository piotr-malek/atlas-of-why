import duckdb

from atlas import runs
from atlas.llm import Ollama


def embed(
    con: duckdb.DuckDBPyConnection,
    texts: list[str],
    *,
    step: str,
    entity: str,
    model: str | None = None,
    client: Ollama | None = None,
) -> list[list[float]]:
    client = client or Ollama()
    model = model or client.settings["embed"]
    batch = client.settings["embed_batch"]
    vectors: list[list[float]] = []

    def work() -> tuple[object, None, None]:
        for i in range(0, len(texts), batch):
            vectors.extend(client.embed(model, texts[i : i + batch]))
        return {"count": len(vectors), "dims": len(vectors[0]) if vectors else 0}, None, None

    runs.run_once(
        con,
        step=step,
        entity=entity,
        key=runs.input_hash(texts),
        prompt_version=None,
        model=model,
        work=work,
        refresh=True,
    )
    return vectors
