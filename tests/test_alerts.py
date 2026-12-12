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
