from pathlib import Path

PARQUET_COLUMNS = {
    "qid": "VARCHAR",
    "country": "VARCHAR",
    "label": "VARCHAR",
    "lat": "DOUBLE",
    "lon": "DOUBLE",
    "sitelinks": "INTEGER",
    "p31": "VARCHAR[]",
    "is_whs": "BOOLEAN",
    "has_wikivoyage": "BOOLEAN",
    "enwiki_title": "VARCHAR",
    "en_len": "INTEGER",
    "en_views_60d": "BIGINT",
    "local_wikis": "VARCHAR[]",
    "local_titles": "VARCHAR[]",
    "local_lens": "INTEGER[]",
    "lastrevid": "BIGINT",
    "fetched_at": "TIMESTAMP WITH TIME ZONE",
}


def country_file(root: Path, iso2: str) -> Path:
    return root / "raw" / "wikidata" / f"country={iso2}" / "hotspots.parquet"
