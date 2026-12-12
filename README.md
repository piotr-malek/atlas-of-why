# Atlas of Why: data branch

Written only by GitHub Actions (`atlas-data publish`). Each job commits its own paths and rebases over concurrent pushes.

- `raw/<source>/point=<id>/…parquet`: extracted rows, one folder per point.
- `marts/…parquet`: dbt outputs read by the site build.
- `state/<source>.json`: per-point content hashes, so a job re-fetches only new or moved points.

Code: `main` branch. Licence: data as published by each source (see the entry's source list); this repo's own derivations CC BY-SA 4.0.
