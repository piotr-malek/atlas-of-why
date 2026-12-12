import random
import subprocess
import time
from pathlib import Path

from atlas import config

BRANCH = "data"


class PublishError(RuntimeError):
    pass


def git(root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=check)


def publish(root: Path, paths: list[str], message: str, *, retries: int | None = None, sleep=time.sleep) -> bool:
    retries = retries or config.settings()["publish"]["push_retries"]
    existing = [p for p in paths if (root / p).exists()]
    if not existing:
        return False
    git(root, "add", "-A", "--", *existing)
    if git(root, "diff", "--cached", "--quiet", check=False).returncode == 0:
        return False
    git(root, "commit", "-q", "-m", message)
    for attempt in range(1, retries + 1):
        if git(root, "push", "-q", "origin", f"HEAD:{BRANCH}", check=False).returncode == 0:
            return True
        sleep(random.uniform(1, 3) * attempt)
        git(root, "fetch", "-q", "origin", BRANCH)
        rebase = git(root, "rebase", "-q", f"origin/{BRANCH}", check=False)
        if rebase.returncode != 0:
            git(root, "rebase", "--abort", check=False)
            raise PublishError(f"rebase onto origin/{BRANCH} failed: {rebase.stderr.strip()}")
    raise PublishError(f"push to {BRANCH} failed after {retries} attempts")
