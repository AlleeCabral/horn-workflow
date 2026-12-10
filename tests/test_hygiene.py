"""Weekly hygiene: what drifted, what may be fixed, and what never is.

The report and the fix plan are pure functions of what `gh` and Jira returned; the
side effects are an injected object, so a test never deletes a branch. The limits are
the contract: a merged branch and its issue may be fixed, a pull request never.

Run:  python3 -m pytest tests/test_hygiene.py -q
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "events"))

import hygiene                                                           # noqa: E402

NOW = datetime(2026, 12, 2, 12, 0, 0, tzinfo=timezone.utc)


def _pr(number, branch, *, state="OPEN", merged=False, days=0, title=None):
    return {"number": number, "state": state, "merged": merged,
            "headRefName": branch, "title": title or f"HORN-{number} feat: x",
            "createdAt": (NOW - timedelta(days=days)).isoformat()}


class _Actions:
    def __init__(self):
        self.calls = []

    def delete_branch(self, name):
        self.calls.append(("delete", name))

    def move_issue(self, key, status):
        self.calls.append(("move", key, status))

    def update_issue(self, title, body, *, close):
        self.calls.append(("issue", title, close))


def test_a_clean_report_says_so_and_closes_the_issue(capsys):
    data = {"prs": [_pr(1, "feat/HORN-1-x")], "branches": [], "issues": {}}
    actions = _Actions()
    text = hygiene.main(data, fix=True, actions=actions, now=NOW)
    assert "Nothing drifted" in text
    assert actions.calls == [("issue", hygiene.ISSUE_TITLE, True)]


def test_a_merged_pr_with_an_open_issue_is_listed_and_moved(capsys):
    data = {"prs": [_pr(7, "feat/HORN-7-x", state="MERGED", merged=True)],
            "branches": [], "issues": {"HORN-7": "In Review"}}
    text = hygiene.main(data, fix=True, actions=_Actions(), now=NOW)
    assert "HORN-7" in text
    actions = _Actions()
    hygiene.main(data, fix=True, actions=actions, now=NOW)
    assert ("move", "HORN-7", "Done") in actions.calls


def test_an_absent_jira_status_moves_nothing():
    """No Jira data (a missing secret) must not read as "not Done"."""
    data = {"prs": [_pr(7, "feat/HORN-7-x", state="MERGED", merged=True)],
            "branches": [], "issues": {}}
    actions = _Actions()
    hygiene.main(data, fix=True, actions=actions, now=NOW)
    assert [call for call in actions.calls if call[0] == "move"] == []


def test_the_weekly_run_deletes_only_merged_branches():
    data = {"prs": [_pr(1, "feat/HORN-1-a", state="MERGED", merged=True),
                    _pr(2, "feat/HORN-2-b")],
            "branches": [{"name": "feat/HORN-1-a"}, {"name": "feat/HORN-2-b"}],
            "issues": {}}
    actions = _Actions()
    hygiene.main(data, fix=True, actions=actions, now=NOW)
    deleted = [call[1] for call in actions.calls if call[0] == "delete"]
    assert deleted == ["feat/HORN-1-a"]


def test_fix_never_touches_an_open_pr():
    data = {"prs": [_pr(1, "feat/HORN-1-a", days=30),
                    _pr(2, "feat/HORN-2-b", state="MERGED", merged=True)],
            "branches": [{"name": "feat/HORN-2-b"}], "issues": {}}
    actions = _Actions()
    hygiene.main(data, fix=True, actions=actions, now=NOW)
    kinds = {call[0] for call in actions.calls}
    assert kinds <= {"delete", "move", "issue"}
    assert hygiene.exit_code(data, now=NOW) == 1    # an old PR remains, for the owner


def test_main_ages_a_pull_request_against_the_clock_it_is_given():
    """Eight days before NOW drifts, one day before it does not, whenever the test runs.

    The clock is a parameter all the way down (HORN-211): while ``main`` read the wall
    clock a frozen ``NOW`` went stale a week after it was written and a pull request
    the test had just created was reported as older than seven days.
    """
    old = {"prs": [_pr(1, "feat/HORN-1-a", days=8)], "branches": [], "issues": {}}
    fresh = {"prs": [_pr(1, "feat/HORN-1-a", days=1)], "branches": [], "issues": {}}

    assert "open longer than 7 days: #1." in hygiene.main(old, out=lambda _t: None, now=NOW)
    assert "Nothing drifted" in hygiene.main(fresh, out=lambda _t: None, now=NOW)


def test_fix_is_idempotent():
    fixed = {"prs": [_pr(2, "feat/HORN-2-b", state="MERGED", merged=True)],
             "branches": [], "issues": {"HORN-2": "Done"}}
    actions = _Actions()
    hygiene.main(fixed, fix=True, actions=actions, now=NOW)
    assert [call for call in actions.calls if call[0] in ("delete", "move")] == []


def test_doctor_and_start_never_run_hygiene():
    tool = (ROOT / "tools" / "task").read_text(encoding="utf-8")
    for name in ("def cmd_doctor", "def cmd_start", "def cmd_ship", "def cmd_land"):
        start = tool.index(name)
        end = tool.index("\ndef ", start + 1)
        assert "hygiene" not in tool[start:end], name


def test_the_workflows_run_weekly_and_build_the_image():
    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "hygiene.yml")
                        .read_text(encoding="utf-8"))
    triggers = wf.get("on") or wf.get(True)
    assert triggers["schedule"][0]["cron"] == "23 6 * * 1"
    assert "workflow_dispatch" in triggers
    assert wf["permissions"] == {"contents": "write", "issues": "write",
                                "pull-requests": "read"}
    assert "tools/events/hygiene.py" in json.dumps(wf["jobs"])

    image = yaml.safe_load((ROOT / ".github" / "workflows" / "image.yml")
                           .read_text(encoding="utf-8"))
    triggers = image.get("on") or image.get(True)
    assert triggers["push"]["branches"] == ["main"]
    text = json.dumps(image["jobs"])
    assert "ghcr.io/alleecabral/horn-workflow:main" in text
    assert "ghcr.io/alleecabral/horn-workflow:${{ github.sha }}" in text
    assert image["permissions"] == {"contents": "read", "packages": "write"}
