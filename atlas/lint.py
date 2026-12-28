import re
from dataclasses import dataclass

import yaml

from atlas import config

MARKER = re.compile(r"\[c:([^\]]+)\]")
NEED = re.compile(r"\[\[NEED:?[^\]]*\]\]")
SENTENCE = re.compile(r"(?:(?<=[.!?])(?<!\b[A-Z]\.)|(?<=\]))\s+(?=[A-Z“\"(])")
FOOTNOTE_LIKE = re.compile(r"\[\^\d+\]")
VISIT_FIELDS = {
    "see": "What you'll see",
    "getting_there": "Getting there",
    "best_time": "Best time",
    "good_to_know": "Good to know",
    "now_low": "This week: low water",
    "now_usual": "This week: usual water",
    "now_high": "This week: high water",
}


@dataclass(frozen=True)
class Problem:
    level: str
    where: str
    message: str


def split_entry(text: str) -> tuple[dict, str]:
    _, front, body = text.split("---\n", 2)
    return yaml.safe_load(front) or {}, body


def sections(body: str) -> list[tuple[str, str]]:
    parts = re.split(r"^## +(.+?)\s*$", body, flags=re.M)
    return [(parts[i].strip(), parts[i + 1].strip()) for i in range(1, len(parts), 2)]


def story_sections(body: str) -> list[str]:
    """The names of the sections that tell the story: not the reader questions, not a science note's text."""
    other = {yaml.safe_load((config.ROOT / "config" / "lint.yaml").read_text())["questions_section"], "Note"}
    return [name for name, _ in sections(body) if name not in other]


def visit_sentences(front: dict) -> list[tuple[str, str]]:
    """(section, sentence) for every sentence of the visitor block in the front matter."""
    return [
        (f"Visit: {label}", sentence)
        for key, label in VISIT_FIELDS.items()
        if (value := (front.get("visit") or {}).get(key))
        for sentence in sentences(value)
    ]


def words(text: str) -> int:
    clean = MARKER.sub("", NEED.sub("", text))
    return len(re.findall(r"\b[\w’'-]+\b", clean))


def sentences(text: str) -> list[str]:
    out = []
    for para in text.split("\n\n"):
        para = " ".join(para.split())
        if para:
            out += [s.strip() for s in SENTENCE.split(para) if s.strip()]
    return out


def markers(text: str) -> list[str]:
    return [ref.strip() for m in MARKER.findall(text) for ref in m.split(",") if ref.strip()]


def lint(text: str, place_names: list[str], known_refs: set[str]) -> list[Problem]:
    rules = config.settings()["entry"]
    style = yaml.safe_load((config.ROOT / "config" / "lint.yaml").read_text())
    front, body = split_entry(text)
    problems: list[Problem] = []

    def err(where: str, msg: str) -> None:
        problems.append(Problem("error", where, msg))

    def warn(where: str, msg: str) -> None:
        problems.append(Problem("warn", where, msg))

    title = str(front.get("title", ""))
    if not title:
        err("title", "missing")
    if len(title) > rules["title_max_chars"]:
        err("title", f"{len(title)} characters (max {rules['title_max_chars']})")
    if title and not any(name.lower() in title.lower() for name in place_names):
        err("title", f"does not name the place ({' / '.join(place_names)})")
    if (n := len(str(front.get("dek", "")).split())) > rules["dek_max_words"]:
        err("dek", f"{n} words (max {rules['dek_max_words']})")
    notice = front.get("notice") or []
    lo, hi = rules["notice_bullets"]
    if not lo <= len(notice) <= hi:
        err("notice", f"{len(notice)} bullets (want {lo}–{hi})")

    found = sections(body)
    names = [name for name, _ in found]
    story = story_sections(body)
    fixed = story == style["fixed_sections"]
    if fixed:
        body_words = rules["fixed_body_words"]
        limits = dict(zip(story, rules["fixed_words"], strict=True))
    else:
        body_words = rules["body_words"]
        limits = {}
        if story[:1] == ["Opening"]:
            limits = {name: rules["section_words"] for name in story[1:]} | {"Opening": rules["opening_words"]}
        lo, hi = rules["sections"]
        if story[:1] != ["Opening"] or not lo <= len(story) - 1 <= hi or len(set(story)) < len(story):
            err("sections", f"found {names}, want Opening and {lo}–{hi} sections with headings of their own")
        for name in story[1:]:
            if name in style["fixed_sections"]:
                err("sections", f"heading “{name}” names a category, not this story")
    if style["questions_section"] in names[:-1]:
        err("sections", f"{style['questions_section']} must come last")
    total = 0
    for name, text_ in found:
        if name == style["questions_section"]:
            asked = len([p for p in text_.split("\n\n") if p.strip()])
            lo, hi = rules["questions"]
            if not lo <= asked <= hi:
                warn(name, f"{asked} questions (want {lo}–{hi})")
        else:
            n = words(text_)
            total += n
            if name in limits and not limits[name][0] <= n <= limits[name][1]:
                warn(name, f"{n} words (want {limits[name][0]}–{limits[name][1]})")
        for sentence in sentences(text_):
            if not MARKER.search(sentence) and not sentence.rstrip("*").endswith("?"):
                warn(name, f"no citation: “{sentence[:90]}”")
    lo, hi = body_words
    if not lo <= total <= hi:
        warn("body", f"{total} words (want {lo}–{hi})")

    visit = front.get("visit") or {}
    if not visit:
        warn("visit", "no visitor block")
    elif not all((front.get("place") or {}).get(k) for k in ("name", "region", "country")):
        err("place", "needs name, region and country")
    for key, value in visit.items():
        if key not in VISIT_FIELDS:
            err("visit", f"unknown field {key}")
            continue
        lo, hi = rules["visit_words"][key]
        if not lo <= (n := words(str(value))) <= hi:
            warn(f"Visit: {VISIT_FIELDS[key]}", f"{n} words (want {lo}–{hi})")
    for where, sentence in visit_sentences(front):
        if not MARKER.search(sentence):
            warn(where, f"no citation: “{sentence[:90]}”")

    everything = " ".join(
        [
            title,
            str(front.get("dek", "")),
            body,
            *map(str, notice),
            *map(str, front.get("open_questions") or []),
            *map(str, visit.values()),
        ]
    )
    for phrase in style["banned"]:
        if re.search(rf"\b{re.escape(phrase)}\b", everything, flags=re.I):
            err("style", f"banned phrase “{phrase}”")
    for need in NEED.findall(everything):
        err("need", f"unresolved {need}")
    for ref in markers(everything):
        if ref not in known_refs:
            err("citations", f"unknown claim id {ref}")
    if FOOTNOTE_LIKE.search(body):
        warn("citations", "footnotes found in a draft; use [c:...] markers")
    return problems
