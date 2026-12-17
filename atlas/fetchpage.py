"""Print a page's text (HTML or PDF) as the quote check sees it; with terms, only the paragraphs containing one.

Run by the research agent: python atlas/fetchpage.py <url> [term ...]
"""

import sys
from pathlib import Path

if not __package__:
    sys.path[0] = str(Path(__file__).resolve().parents[1])  # else atlas/http.py shadows the stdlib http

from atlas import db  # noqa: E402
from atlas.http import Http  # noqa: E402
from atlas.webtext import fetch  # noqa: E402

MAX_CHARS = 30000


def page_text(url: str, terms: list[str]) -> str:
    page = fetch(Http(cache_dir=db.data_dir() / "cache" / "http"), url)
    if page is None:
        return "COULD NOT FETCH"
    terms = [t.lower() for t in terms]
    paras = [p for p in page.text.split("\n\n") if not terms or any(t in p.lower() for t in terms)]
    return f"[{page.kind}] {page.title}\n\n" + "\n\n".join(paras)[:MAX_CHARS]


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    print(page_text(sys.argv[1], sys.argv[2:]))
