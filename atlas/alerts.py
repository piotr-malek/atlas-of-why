import contextlib
import json
import subprocess
from collections.abc import Callable

FAILURE_LABEL = "workflow-failure"

Gh = Callable[[list[str]], str]


def run_gh(args: list[str]) -> str:
    return subprocess.run(["gh", *args], capture_output=True, text=True, check=True).stdout


def _open_issue(gh: Gh, workflow: str) -> int | None:
    out = gh(["issue", "list", "--state", "open", "--label", FAILURE_LABEL, "--label", workflow, "--json", "number"])
    issues = json.loads(out or "[]")
    return issues[0]["number"] if issues else None


def report_failure(workflow: str, run_url: str, gh: Gh = run_gh) -> int | None:
    for label, colour in [(FAILURE_LABEL, "B60205"), (workflow, "5319E7")]:
        with contextlib.suppress(subprocess.CalledProcessError):
            gh(["label", "create", label, "--color", colour])
    number = _open_issue(gh, workflow)
    if number:
        gh(["issue", "comment", str(number), "--body", f"Failed again: {run_url}"])
        return number
    gh(
        [
            "issue",
            "create",
            "--title",
            f"Workflow failing: {workflow}",
            "--label",
            FAILURE_LABEL,
            "--label",
            workflow,
            "--body",
            f"`{workflow}` failed: {run_url}\n\nThis issue closes itself on the next green run.",
        ]
    )
    return None


def report_success(workflow: str, run_url: str, gh: Gh = run_gh) -> int | None:
    number = _open_issue(gh, workflow)
    if number:
        gh(["issue", "close", str(number), "--comment", f"Green again: {run_url}"])
    return number
