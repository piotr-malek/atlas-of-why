import json
import subprocess

from atlas import alerts


class FakeGh:
    def __init__(self, open_issues: list[int]):
        self.open_issues = open_issues
        self.calls: list[list[str]] = []

    def __call__(self, args: list[str]) -> str:
        self.calls.append(args)
        if args[:2] == ["label", "create"]:
            raise subprocess.CalledProcessError(1, "gh")
        if args[:2] == ["issue", "list"]:
            return json.dumps([{"number": n} for n in self.open_issues])
        return ""


def test_first_failure_creates_one_labelled_issue():
    gh = FakeGh([])
    alerts.report_failure("weekly-refresh", "https://run/1", gh)
    created = [c for c in gh.calls if c[:2] == ["issue", "create"]]
    assert len(created) == 1
    assert created[0].count("--label") == 2 and "weekly-refresh" in created[0]


def test_repeat_failure_comments_on_the_open_issue():
    gh = FakeGh([7])
    assert alerts.report_failure("weekly-refresh", "https://run/2", gh) == 7
    assert ["issue", "comment", "7", "--body", "Failed again: https://run/2"] in gh.calls
    assert not [c for c in gh.calls if c[:2] == ["issue", "create"]]


def test_success_closes_the_open_issue():
    gh = FakeGh([7])
    assert alerts.report_success("weekly-refresh", "https://run/3", gh) == 7
    assert ["issue", "close", "7", "--comment", "Green again: https://run/3"] in gh.calls


def test_success_without_open_issue_does_nothing():
    gh = FakeGh([])
    assert alerts.report_success("weekly-refresh", "https://run/4", gh) is None
    assert all(c[:2] == ["issue", "list"] for c in gh.calls)


def test_first_failure_returns_the_new_issue_number(monkeypatch):
    sent = []
    monkeypatch.setattr(alerts.notify, "send", lambda title, body, click=None: sent.append((title, click)))
    gh = FakeGh([])
    gh_create = gh.__call__

    def with_url(args):
        out = gh_create(args)
        return "https://github.com/o/r/issues/12\n" if args[:2] == ["issue", "create"] else out

    assert alerts.report_failure("weekly-refresh", "https://run/1", with_url) == 12
    assert sent == [("weekly-refresh failed", alerts.issue_url(12))]


def test_reenable_only_touches_workflows_disabled_for_inactivity():
    calls = []

    def gh(args):
        calls.append(args)
        if args[:2] == ["workflow", "list"]:
            return json.dumps(
                [
                    {"id": 1, "name": "weekly-refresh", "state": "disabled_inactivity"},
                    {"id": 2, "name": "old", "state": "disabled_manually"},
                    {"id": 3, "name": "ci", "state": "active"},
                ]
            )
        return ""

    assert alerts.reenable_inactive(gh) == ["weekly-refresh"]
    assert ["workflow", "enable", "1"] in calls and ["workflow", "enable", "2"] not in calls


def test_heartbeat_issue_is_found_or_created():
    def existing(args):
        if args[:2] == ["issue", "list"]:
            return json.dumps([{"number": 4, "title": "Weekly heartbeat"}])
        return ""

    assert alerts.heartbeat_issue(existing) == 4

    def missing(args):
        if args[:2] == ["issue", "list"]:
            return "[]"
        if args[:2] == ["issue", "create"]:
            return "https://github.com/o/r/issues/9\n"
        return ""

    assert alerts.heartbeat_issue(missing) == 9
