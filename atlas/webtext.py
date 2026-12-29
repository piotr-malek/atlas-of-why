import html
import io
import logging
import re
import warnings
from dataclasses import dataclass
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from atlas import config
from atlas.http import CachedResponse, Http

with warnings.catch_warnings():
    warnings.simplefilter("ignore")  # urllib3 warns about optional SOCKS support when trafilatura imports it
    import trafilatura

logging.getLogger("trafilatura").setLevel(logging.ERROR)
logging.getLogger("pypdf").setLevel(logging.ERROR)

ROBOTS_AGENT = "AtlasOfWhy"


@dataclass(frozen=True)
class Page:
    url: str
    title: str | None
    text: str
    kind: str


def web_limits() -> dict:
    settings = config.settings()["gather"]
    return {"retries": settings["web_retries"], "timeout_s": settings["web_timeout_s"]}


def robots_ok(http: Http, url: str) -> bool:
    parts = urlsplit(url)
    max_age = config.settings()["gather"]["robots_max_age_days"] * 86400
    try:
        response = http.get(f"{parts.scheme}://{parts.netloc}/robots.txt", max_age_s=max_age, **web_limits())
    except httpx.HTTPError:
        return True
    if response.status_code in (401, 403):
        return False
    if response.status_code >= 400 or "html" in response.headers.get("content-type", ""):
        return True
    parser = RobotFileParser()
    parser.parse(response.text.splitlines())
    return parser.can_fetch(ROBOTS_AGENT, url)


def whole(text: str) -> str:
    """Join split surrogate pairs and replace lone ones: pypdf returns both for some maths fonts."""
    return text.encode("utf-16", "surrogatepass").decode("utf-16", "replace")


def pdf_text(content: bytes) -> tuple[str | None, str]:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(content))
    pages = []
    for page in reader.pages:
        try:
            pages.append(page.extract_text() or "")
        except Exception:  # pypdf raises many types on damaged pages
            continue
    title = (reader.metadata or {}).get("/Title") if reader.metadata else None
    text = "\n\n".join(p.strip() for p in pages if p.strip())
    return (whole(str(title)) if title else None), whole(text)


def html_text(content: bytes, url: str) -> tuple[str | None, str]:
    html = content.decode("utf-8", errors="replace")
    text = trafilatura.extract(
        html, url=url, output_format="markdown", include_comments=False, include_tables=False, favor_recall=True
    )
    meta = trafilatura.extract_metadata(html, default_url=url)
    return (meta.title if meta else None), text or ""


def fetch(http: Http, url: str) -> Page | None:
    try:
        response = http.get(url, **web_limits())
    except httpx.HTTPError:
        return None
    return page(response)


def page(response: CachedResponse) -> Page | None:
    settings = config.settings()["gather"]
    url = response.url
    if response.status_code != 200:
        return None
    if len(response.content) > settings["max_download_mb"] * 1_000_000:
        return None
    content_type = response.headers.get("content-type", "").lower()
    is_plain = "text/plain" in content_type
    is_pdf = "pdf" in content_type or response.content[:5] == b"%PDF-"
    if not is_pdf and not is_plain and content_type and "html" not in content_type and "xml" not in content_type:
        return None
    try:
        if is_pdf:
            title, text = pdf_text(response.content)
        elif is_plain:
            title, text = None, response.content.decode("utf-8", errors="replace")
        else:
            title, text = html_text(response.content, url)
    except Exception:  # broken PDFs and odd encodings: the source is skipped, not the run
        return None
    text = clean(text)
    if len(text) < settings["min_text_chars"]:
        return None
    return Page(response.url, title, text, "pdf" if is_pdf else "html")


def wordpress_search(http: Http, site: str, query: str, per_page: int) -> list[tuple[str, str]]:
    url = f"https://{site}/wp-json/wp/v2/posts"
    if not robots_ok(http, url):
        return []
    params = {"search": query, "orderby": "relevance", "per_page": str(per_page), "_fields": "link,title,excerpt"}
    try:
        response = http.get(url, params=params, **web_limits())
    except httpx.HTTPError:
        return []
    if response.status_code != 200 or "json" not in response.headers.get("content-type", ""):
        return []
    posts = []
    for post in response.json():
        title = html.unescape(post["title"]["rendered"])
        excerpt = html.unescape(re.sub(r"<[^>]+>", "", post.get("excerpt", {}).get("rendered", ""))).strip()
        posts.append((post["link"], f"{title}: {excerpt[:300]}".rstrip(": ")))
    return posts


HIDDEN = re.compile(r"<(script|style|noscript)\b.*?</\1\s*>|<!--.*?-->", re.I | re.S)


def visible_text(content: bytes) -> str:
    """All text on an HTML page; trafilatura leaves out image captions and some sections."""
    bare = re.sub(r"<[^>]+>", " ", INLINE_TAGS.sub("", HIDDEN.sub(" ", content.decode("utf-8", errors="replace"))))
    return re.sub(r"\s+", " ", html.unescape(bare)).strip()


INLINE_TAGS = re.compile(r"</?(?:sup|sub|b|i|em|strong|span|small|br)\b[^>]*>", re.I)
LEGACY_FONT_MARKS = re.compile(r"[\u00a1-\u00bf]")


def garbled(paragraph: str) -> bool:
    letters = len(paragraph) - paragraph.count(" ")
    return letters >= 20 and len(LEGACY_FONT_MARKS.findall(paragraph)) / letters > 0.15  # legacy Indic font PDFs


def clean(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\u00ad", "")
    text = INLINE_TAGS.sub("", text)
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = "\n\n".join(p for p in re.split(r"\n{2,}", text) if not garbled(p))
    return re.sub(r"\n{3,}", "\n\n", text).strip()
