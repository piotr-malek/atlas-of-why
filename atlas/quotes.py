import re
import unicodedata
from dataclasses import dataclass

from rapidfuzz import fuzz

QUOTE_MARKS = str.maketrans({"‘": "'", "’": "'", "‚": "'", "‛": "'", "“": '"', "”": '"', "„": '"', "‟": '"', "´": "'"})
DASHES = re.compile(r"[‐-―−]")
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
KEY_WORD = re.compile(r"\d+(?:[.,]\d+)*|\w{4,}")
SENTENCE_END = re.compile(r"[.!?][\"')\]]*\s+|\n\s*\n")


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


def around(source: str, span: str, chars: int) -> str:
    """The span with up to chars of the page on each side, cut at spaces."""
    start = source.find(span)
    end = start + len(span)
    left = max(0, start - chars)
    right = min(len(source), end + chars)
    left = source.find(" ", left, start) + 1 or start if left else 0
    right = source.rfind(" ", end, right) if right < len(source) else right
    return source[left : right if right > 0 else end].strip()


def widen(source: str, span: str, claim: str, max_sentences: int) -> str:
    """Start the span at the furthest of max_sentences earlier sentences that holds a claim word it lacks."""
    start = source.find(span)
    end = start + len(span)
    have = normalise(span)
    missing = {w for w in KEY_WORD.findall(normalise(claim)) if w not in have}
    widened = cursor = start
    for _ in range(max_sentences if missing else 0):
        head = source[:cursor].rstrip()
        if not head or "\n\n" in source[len(head) : cursor].replace(" ", ""):
            break
        boundaries = [m.end() for m in SENTENCE_END.finditer(head[:-1])]
        cursor = boundaries[-1] if boundaries else 0
        if any(w in normalise(head[cursor:]) for w in missing):
            widened = cursor
    return source[widened:end]
