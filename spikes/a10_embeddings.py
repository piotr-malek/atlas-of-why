# /// script
# requires-python = ">=3.13"
# dependencies = ["httpx"]
# ///
import json
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent))
from points import UA

MODELS = ["bge-m3", "qwen3-embedding:0.6b"]


def chunks() -> list[str]:
    client = httpx.Client(headers={"User-Agent": UA}, timeout=60)
    texts = []
    for title in ["East_Kolkata_Wetlands", "Kuttanad", "Vembanad", "Anuradhapura"]:
        r = client.get("https://en.wikipedia.org/w/api.php", params={"action": "query", "prop": "extracts", "explaintext": 1, "titles": title, "format": "json"}).json()
        text = next(iter(r["query"]["pages"].values()))["extract"]
        words = text.split()
        texts += [" ".join(words[i : i + 900]) for i in range(0, len(words), 750)]
    return (texts * 10)[:100]


def main() -> None:
    texts = chunks()
    ollama = httpx.Client(base_url="http://localhost:11434", timeout=600)
    out = {"chunks": len(texts), "avg_words": round(sum(len(t.split()) for t in texts) / len(texts)), "models": {}}
    for model in MODELS:
        ollama.post("/api/embed", json={"model": model, "input": ["warm up"]})
        t0 = time.time()
        vecs = []
        for i in range(0, len(texts), 10):
            vecs += ollama.post("/api/embed", json={"model": model, "input": texts[i : i + 10], "truncate": True}).json()["embeddings"]
        secs = time.time() - t0
        out["models"][model] = {"dims": len(vecs[0]), "vectors": len(vecs), "seconds": round(secs, 1), "chunks_per_second": round(len(vecs) / secs, 1)}
    print(json.dumps(out, indent=2))
    (Path(__file__).parent / "results" / "a10.json").write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
