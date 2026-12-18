# Atlas of Why

The geography behind the places you visit.

Atlas of Why publishes short, sourced stories that start from something a visitor can see in Asia (a lake, a canal, stilts, a street grid) and explain it through the land, the water and the people who adapted to them. Every factual sentence traces to a quote in a source, and each story carries live data panels: the year of the river, the monsoon, the latest satellite view.

Status: under construction. Season 1, "Living with Water", covers the Indian Ocean side of Asia.

## How it is built

- **Data platform (GitHub Actions):** Python extractors pull free APIs (Open-Meteo ERA5 and GloFAS, Sentinel-2 on Earth Search, JRC Global Surface Water, Wikidata and Wikimedia) into Parquet on the `data` branch; dbt-duckdb builds tested marts; scheduled workflows refresh them weekly.
- **Laptop pipeline:** Claude Code (on a subscription) plans each story and finds sources; a local LLM (Ollama) reads every page and keeps only claims whose quote code finds on the page; Claude writes the story, checks every sentence against its quotes and repairs what fails. A human edits and approves every story.
- **Site:** Astro on GitHub Pages, light enough for a phone on a weak connection.

### Architecture

```mermaid
flowchart LR
    subgraph sources[Free APIs and open data]
        om[Open-Meteo<br/>ERA5, GloFAS]
        s2[Earth Search<br/>Sentinel-2 COGs]
        jrc[JRC Global<br/>Surface Water]
        hs[HydroSHEDS +<br/>Natural Earth]
        wd[Wikidata,<br/>Wikimedia]
    end

    subgraph actions[GitHub Actions, unattended]
        extract[extractors<br/>atlas-data]
        dbt[dbt-duckdb<br/>staging, intermediate, marts<br/>tests, unit tests]
        beat[heartbeat<br/>freshness, re-enable,<br/>failure issues]
    end

    subgraph storage[Storage]
        data[(data branch<br/>raw Parquet, marts JSON,<br/>freshness.json)]
        rel[(releases<br/>hydro-v1, space-latest)]
    end

    subgraph laptop[Laptop, when Piotr runs it]
        llm[story pipeline<br/>Claude: plan, write, check<br/>Ollama: read sources]
        human[human edit, verify, approve]
    end

    site[Astro site<br/>GitHub Pages]

    sources --> extract --> data
    extract --> rel
    data --> dbt --> data
    data --> site
    rel --> site
    data -- marts --> llm --> human -- entries --> site
    beat --> data
```

- **Live site:** https://piotr-malek.github.io/atlas-of-why/
- **dbt docs:** https://piotr-malek.github.io/atlas-of-why/dbt/
- **Data freshness:** [STATUS.md on the data branch](https://github.com/piotr-malek/atlas-of-why/blob/data/STATUS.md), refreshed every Monday by `heartbeat.yml`.

| Workflow | When (UTC) | Does |
|---|---|---|
| `entry-assets` | push to `config/points.yaml` | basin and half, water seasonality, ERA5 normals for new points; starts `seen-from-space` |
| `weekly-refresh` | Wed 02:43 | ERA5 last 90 days |
| `seen-from-space` | Sat 04:37 | Sentinel-2 monthly backfill since 2019 for new points; latest clear scene weekly |
| `heartbeat` | Mon 07:21 | freshness table, re-enables workflows GitHub paused, weekly issue comment |
| `static-geo` | manual | rebuilds release `hydro-v1` and gates it on the halves check |
| `build-site` | push, or after any data job | Astro site + dbt docs to Pages |

The full plan is in [docs/plan.md](docs/plan.md); progress is in [docs/handoff.md](docs/handoff.md).

## Licences and data credits

Code: MIT ([LICENSE](LICENSE)). Story text and claim files: CC BY-NC-SA 4.0 ([LICENSE-CONTENT.md](LICENSE-CONTENT.md)).

Data: ERA5 and GloFAS via Open-Meteo (CC BY 4.0); contains modified Copernicus Sentinel data; JRC Global Surface Water (source: EC JRC/Google); HydroSHEDS (Lehner and Grill 2013); Natural Earth; maps © OpenStreetMap contributors (ODbL) via OpenFreeMap.
