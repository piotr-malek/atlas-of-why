import re
import unicodedata
from dataclasses import dataclass

from rapidfuzz import fuzz

QUOTE_MARKS = str.maketrans({"‘": "'", "’": "'", "‚": "'", "‛": "'", "“": '"', "”": '"', "„": '"', "‟": '"', "´": "'"})
DASHES = re.compile(r"[‐-―−]")
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


@dataclass(frozen=True)
class Match:
    ok: bool
    span: str | None
    score: float
    reason: str


def normalise_with_map(text: str) -> tuple[str, list[int]]:
    """Return the normalised text and, per normalised character, its index in the original."""
    out: list[str] = []
    index: list[int] = []
    last_space = True
    for i, ch in enumerate(text):
        piece = DASHES.sub("-", unicodedata.normalize("NFKC", ch).translate(QUOTE_MARKS)).casefold()
        for c in piece:
            if c.isspace():
                if last_space:
                    continue
                c = " "
                last_space = True
            else:
                last_space = False
            out.append(c)
            index.append(i)
    while out and out[-1] == " ":
        out.pop()
        index.pop()
    return "".join(out), index


def normalise(text: str) -> str:
    return normalise_with_map(text)[0]


def numbers(text: str) -> set[str]:
    return {n.replace(",", "") for n in NUMBER.findall(text)}


def _original(text: str, index: list[int], start: int, end: int) -> str:
    return text[index[start] : index[end - 1] + 1]


def find(quote: str, source: str, fuzzy_min: float) -> Match:
    q = normalise(quote).strip(" .\"'")
    if len(q) < 12:
        return Match(False, None, 0, "quote too short")
    norm, index = normalise_with_map(source)
    pos = norm.find(q)
    if pos >= 0:
        return Match(True, _original(source, index, pos, pos + len(q)), 100.0, "exact")
    alignment = fuzz.partial_ratio_alignment(q, norm)
    if alignment is None or alignment.score < fuzzy_min:
        return Match(False, None, alignment.score if alignment else 0, "not found in the source")
    span = _original(source, index, alignment.dest_start, alignment.dest_end)
    missing = numbers(q) - numbers(normalise(span))
    if missing:
        return Match(False, None, alignment.score, f"numbers changed: {', '.join(sorted(missing))}")
    return Match(True, span, alignment.score, "fuzzy")


def present(quote: str, source: str, fuzzy_min: float) -> bool:
    return find(quote, source, fuzzy_min).ok
