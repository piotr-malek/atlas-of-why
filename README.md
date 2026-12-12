# Atlas of Why

The geography behind the places you visit.

Atlas of Why publishes short, sourced stories that start from something a visitor can see in Asia (a lake, a canal, stilts, a street grid) and explain it through the land, the water and the people who adapted to them. Every factual sentence traces to a quote in a source, and each story carries live data panels: the year of the river, the monsoon, the latest satellite view.

Status: under construction. Season 1, "Living with Water", covers the Indian Ocean side of Asia.

## How it is built

- **Data platform (GitHub Actions):** Python extractors pull free APIs (Open-Meteo ERA5 and GloFAS, Sentinel-2 on Earth Search, JRC Global Surface Water, Wikidata and Wikimedia) into Parquet on the `data` branch; dbt-duckdb builds tested marts; scheduled workflows refresh them weekly.
- **Laptop pipeline:** local LLMs (Ollama) turn candidate places into research dossiers with claims tied to exact source quotes. A human edits, verifies and approves every story.
- **Site:** Astro on GitHub Pages, light enough for a phone on a weak connection.

The full plan is in [docs/plan.md](docs/plan.md); progress is in [docs/handoff.md](docs/handoff.md).

## Licences

Code: MIT ([LICENSE](LICENSE)). Story text and claim files: CC BY-SA 4.0 ([LICENSE-CONTENT.md](LICENSE-CONTENT.md)).
