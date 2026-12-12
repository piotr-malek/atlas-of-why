import contextlib
import json
import os
import subprocess
from collections.abc import Callable

from atlas import notify

FAILURE_LABEL = "workflow-failure"
HEARTBEAT_LABEL = "heartbeat"
HEARTBEAT_TITLE = "Weekly heartbeat"

Gh = Callable[[list[str]], str]


def run_gh(args: list[str]) -> str:
    return subprocess.run(["gh", *args], capture_output=True, text=True, check=True).stdout


def _open_issue(gh: Gh, workflow: str) -> int | None:
    out = gh(["issue", "list", "--state", "open", "--label", FAILURE_LABEL, "--label", workflow, "--json", "number"])
    issues = json.loads(out or "[]")
    return issues[0]["number"] if issues else None


def issue_url(number: int) -> str:
    server = os.environ.get("GITHUB_SERVER_URL", "https://github.com")
    repo = os.environ.get("GITHUB_REPOSITORY", "piotr-malek/atlas-of-why")
    return f"{server}/{repo}/issues/{number}"


def _ensure_label(gh: Gh, label: str, colour: str) -> None:
    with contextlib.suppress(subprocess.CalledProcessError):
        gh(["label", "create", label, "--color", colour])


def _number_from(created: str) -> int | None:
    tail = created.strip().rsplit("/", 1)[-1]
    return int(tail) if tail.isdigit() else None


def report_failure(workflow: str, run_url: str, gh: Gh = run_gh) -> int | None:
    for label, colour in [(FAILURE_LABEL, "B60205"), (workflow, "5319E7")]:
        _ensure_label(gh, label, colour)
    number = _open_issue(gh, workflow)
    if number:
        gh(["issue", "comment", str(number), "--body", f"Failed again: {run_url}"])
    else:
        number = _create_failure_issue(gh, workflow, run_url)
    notify.send(f"{workflow} failed", f"Run: {run_url}", issue_url(number) if number else run_url)
    return number


def _create_failure_issue(gh: Gh, workflow: str, run_url: str) -> int | None:
    created = gh(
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
    return _number_from(created)


def report_success(workflow: str, run_url: str, gh: Gh = run_gh) -> int | None:
    number = _open_issue(gh, workflow)
    if number:
        gh(["issue", "close", str(number), "--comment", f"Green again: {run_url}"])
    return number


def reenable_inactive(gh: Gh = run_gh) -> list[str]:
    workflows = json.loads(gh(["workflow", "list", "--all", "--json", "id,name,state"]) or "[]")
    revived = []
    for workflow in workflows:
        if workflow["state"] == "disabled_inactivity":
            gh(["workflow", "enable", str(workflow["id"])])
            revived.append(workflow["name"])
    return revived


def open_failures(gh: Gh = run_gh) -> list[dict]:
    return json.loads(
        gh(["issue", "list", "--state", "open", "--label", FAILURE_LABEL, "--json", "number,title"]) or "[]"
    )


def heartbeat_issue(gh: Gh = run_gh) -> int:
    _ensure_label(gh, HEARTBEAT_LABEL, "0E8A16")
    found = json.loads(
        gh(["issue", "list", "--state", "open", "--label", HEARTBEAT_LABEL, "--json", "number,title"]) or "[]"
    )
    for issue in found:
        if issue["title"] == HEARTBEAT_TITLE:
            return issue["number"]
    created = gh(
        [
            "issue",
            "create",
            "--title",
            HEARTBEAT_TITLE,
            "--label",
            HEARTBEAT_LABEL,
            "--body",
            "The heartbeat workflow comments here every Monday with data freshness and workflow health. "
            "Pin this issue and keep notifications on.",
        ]
    )
    number = _number_from(created)
    if number is None:
        raise RuntimeError(f"could not read the new issue number from: {created!r}")
    return number
