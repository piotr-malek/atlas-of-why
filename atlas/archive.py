"""Archived copies of cited pages, collected before a page vanishes (raw/sources/archive.json on the data branch)."""

import json
import time
from collections import Counter
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import httpx

from atlas import config
from atlas.http import CachedResponse, Http

WAYBACK = "https://web.archive.org"
REFUSED = {403, 429, 500, 502, 503, 504, 520}


class Unavailable(Exception):
    """archive.org keeps refusing this machine or the time is up; the rest waits for the next run."""


class Archive:
    def __init__(self, make_http: Callable[[], Http] = Http, sleep=time.sleep, clock=time.monotonic):
        self.settings = config.settings()["archive"]
        self.make_http, self.sleep, self.clock = make_http, sleep, clock
        self.http = make_http()
        self.started = clock()
        self.outcomes: Counter[str] = Counter()

    def out_of_time(self) -> bool:
        return self.clock() - self.started > self.settings["budget_s"]

    def get(self, path: str) -> CachedResponse:
        if self.out_of_time():
            raise Unavailable("time budget used")
        problem = ""
        for wait in (*self.settings["waits_s"], None):
            try:
                response = self.http.get(f"{WAYBACK}/{path}", retries=0, timeout_s=self.settings["timeout_s"])
                if response.status_code not in REFUSED:
                    return response
                problem = f"HTTP {response.status_code}"
            except httpx.HTTPError as error:
                problem = type(error).__name__
                self.http = self.make_http()  # Http skips a host for good after one failed connection
            self.outcomes[problem] += 1
            if wait is None or self.out_of_time():
                break
            self.sleep(wait)
        raise Unavailable(problem)

    def find(self, url: str, holds: Callable[[CachedResponse], bool], year: int) -> str | None:
        """The newest snapshot, one tried per year, that still holds the quotes."""
        tried = set()
        for back in range(self.settings["years"]):
            response = self.get(f"web/{year - back}/{url}")  # a year redirects to its nearest snapshot
            if response.status_code == 404 and WAYBACK in response.url and not tried:
                return None
            if response.url in tried:
                continue
            tried.add(response.url)
            if holds(response):
                return response.url
        return None


def load(path: Path) -> dict[str, dict]:
    return json.loads(path.read_text()) if path.exists() else {}


def collect(
    path: Path,
    pages: dict[str, Callable[[CachedResponse], bool]],
    urgent: set[str],
    alive: set[str],
    now: datetime,
    archive: Archive,
) -> dict[str, str]:
    """Look up pages without a copy, vanished ones first, then the longest untried; save live pages that have none."""
    known = {url: row for url, row in load(path).items() if url in pages}
    todo = sorted(
        (url for url in pages if not known.get(url, {}).get("copy")),
        key=lambda url: (url not in urgent, known.get(url, {}).get("tried", ""), url),
    )
    saves = 0
    looked = 0
    try:
        for url in todo:
            if archive.out_of_time():
                break
            copy = archive.find(url, pages[url], now.year)
            looked += 1
            known[url] = {"copy": copy, "tried": now.isoformat(timespec="seconds")}
            if copy is None and url in alive and saves < archive.settings["saves_per_run"]:
                saves += 1
                archive.get(f"save/{url}")
    except Unavailable as problem:
        print(f"archive: stopped early: {problem}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(sorted(known.items())), ensure_ascii=False, indent=1) + "\n")
    copies = {url: row["copy"] for url, row in known.items() if row["copy"]}
    print(
        f"archive: {len(copies)} of {len(pages)} pages have a copy with the quotes; "
        f"{looked} looked up, {saves} saves asked, refusals {dict(archive.outcomes)}"
    )
    return copies
