# Local models

Measured on the M4 Air (32 GB), 2026-12-12. Raw output: `spikes/results/a09.json`, `spikes/results/a10.json`.

## Chat

| Model | Size in memory | Prompt tok/s | Output tok/s | Swap growth | Est. min per dossier |
|---|---|---|---|---|---|
| gemma4:26b (Ollama MLX engine) | 17 GB, 100% GPU | 275 | 24.6 | 0 | 47 |

Test: 12,937-token prompt (Kuttanad Wikipedia text) asking for a 900-word four-section explainer, num_ctx 16384, temperature 0.3. To compare in step 4: `gemma4:26b-a4b-it-mtp-q4_K_M`, `gemma4:26b-mlx`, `qwen3.6:35b`.

## Embeddings

| Model | Dims | Chunks/s (~740 words) |
|---|---|---|
| bge-m3 | 1024 | 2.4 |
| qwen3-embedding:0.6b | 1024 | 1.8 |

Recall on the gold sources decides between them in step 4.
