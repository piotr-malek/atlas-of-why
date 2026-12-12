# /// script
# requires-python = ">=3.13"
# dependencies = ["httpx"]
# ///
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent))
from points import UA

NUM_CTX = 16384
CANDIDATES = ["gemma4:26b", "gemma4:26b-a4b-it-mtp-q4_K_M", "gemma4:26b-mlx", "qwen3.6:35b"]
EXTRACT = {"n": 120, "prompt": 1600, "out": 300}  # plan section 7: up to 120 chunks of ~1,200 tokens
CONSOLIDATE = {"n": 30, "prompt": 2000, "out": 200}
DOSSIER = {"n": 2, "prompt": 12000, "out": 1500}


def dossier_text() -> str:
    client = httpx.Client(headers={"User-Agent": UA}, timeout=60)
    parts = []
    for title in ["Kuttanad", "Vembanad", "Thanneermukkom_Bund", "Kerala_backwaters", "Alappuzha", "Pamba_River"]:
        r = client.get("https://en.wikipedia.org/w/api.php", params={"action": "query", "prop": "extracts", "explaintext": 1, "titles": title, "format": "json"}).json()
        parts.append(next(iter(r["query"]["pages"].values())).get("extract", ""))
    words = " ".join(parts).split()
    return " ".join(words[:8500])


def swap_used_mb() -> float:
    out = subprocess.run(["sysctl", "-n", "vm.swapusage"], capture_output=True, text=True).stdout
    return float(out.split("used = ")[1].split("M")[0])


def watch_ps(stop: threading.Event, seen: list) -> None:
    while not stop.is_set():
        seen.append(subprocess.run(["ollama", "ps"], capture_output=True, text=True).stdout.strip().splitlines()[-1])
        time.sleep(2)


def main() -> None:
    listing = subprocess.run(["ollama", "list"], capture_output=True, text=True).stdout.splitlines()[1:]
    installed = {line.split()[0] for line in listing if line.strip()}
    models = [m for m in CANDIDATES if m in installed]
    text = dossier_text()
    prompt = f"Source notes:\n{text}\n\nUsing only the notes above, write a 900-word explainer titled 'Why do Kuttanad's rice fields lie below the lake?' in four sections: Opening, Land and water, People, Change."
    ollama = httpx.Client(base_url="http://localhost:11434", timeout=1800)
    out = {"num_ctx": NUM_CTX, "models": {}}
    for model in models:
        ollama.post("/api/generate", json={"model": model, "prompt": "hi", "stream": False, "options": {"num_ctx": NUM_CTX}})
        swap0 = swap_used_mb()
        stop, seen = threading.Event(), []
        t = threading.Thread(target=watch_ps, args=(stop, seen))
        t.start()
        r = ollama.post("/api/generate", json={"model": model, "prompt": prompt, "stream": False, "think": False, "options": {"num_ctx": NUM_CTX, "temperature": 0.3}}).json()
        stop.set()
        t.join()
        pp = r["prompt_eval_count"] / (r["prompt_eval_duration"] / 1e9)
        gen = r["eval_count"] / (r["eval_duration"] / 1e9)
        est = sum(s["n"] * (s["prompt"] / pp + s["out"] / gen) for s in (EXTRACT, CONSOLIDATE, DOSSIER))
        out["models"][model] = {
            "prompt_tokens": r["prompt_eval_count"],
            "truncated": r["prompt_eval_count"] >= NUM_CTX - 50,
            "prompt_tok_per_s": round(pp, 1),
            "output_tokens": r["eval_count"],
            "gen_tok_per_s": round(gen, 1),
            "wall_s": round(r["total_duration"] / 1e9, 1),
            "ollama_ps": seen[-1] if seen else None,
            "swap_growth_mb": round(swap_used_mb() - swap0, 1),
            "est_dossier_minutes": round(est / 60, 1),
            "draft_words": len(r["response"].split()),
        }
        (Path(__file__).parent / "results" / f"a09_{model.replace(':', '_')}.md").write_text(r["response"])
        ollama.post("/api/generate", json={"model": model, "keep_alive": 0})
    print(json.dumps(out, indent=2))
    (Path(__file__).parent / "results" / "a09.json").write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
