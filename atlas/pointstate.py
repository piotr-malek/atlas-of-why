import hashlib
import json
from collections.abc import Callable
from pathlib import Path

from atlas.config import Point

Key = Callable[[Point], object]


def fingerprint(point: Point, key: Key) -> str:
    return hashlib.sha256(json.dumps(key(point), sort_keys=True, default=str).encode()).hexdigest()[:16]


def state_path(root: Path, source: str) -> Path:
    return root / "state" / f"{source}.json"


def load(root: Path, source: str) -> dict[str, str]:
    path = state_path(root, source)
    return json.loads(path.read_text()) if path.exists() else {}


def pending(points: list[Point], state: dict[str, str], key: Key, cap: int | None = None) -> list[Point]:
    todo = [p for p in points if state.get(p.id) != fingerprint(p, key)]
    return todo[:cap] if cap is not None else todo


def current(points: list[Point], state: dict[str, str], key: Key) -> list[Point]:
    return [p for p in points if state.get(p.id) == fingerprint(p, key)]


def mark(root: Path, source: str, point: Point, key: Key) -> None:
    state = load(root, source)
    state[point.id] = fingerprint(point, key)
    path = state_path(root, source)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(sorted(state.items())), indent=1) + "\n")
