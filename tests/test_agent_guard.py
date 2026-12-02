"""The agent guard: raw merges, worktrees, loops and foreground suites are blocked.

The rules live in one pure function so they are tested here, not in a live task. The
hook names below are the ones the Cline documentation lists for a plugin's
`hooks` object (`beforeRun`, `afterRun`, `beforeModel`, `afterModel`, `beforeTool`,
`afterTool`, `onEvent`); the adapter calls `decide` with `beforeTool` for a shell
command and `beforeRun` for the first turn, so it does not depend on any other name.

Run:  python3 -m pytest tests/test_agent_guard.py -q
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "events"))

import agent_guard                                                       # noqa: E402


def _shell(command, state=None):
    return agent_guard.decide("beforeTool", {"tool": "execute_command",
                                             "command": command}, state or {})


def test_a_raw_merge_is_blocked():
    decision = _shell("gh pr merge 42 --squash")
    assert decision["allow"] is False
    assert "tools/task land" in decision["message"]


def test_a_merge_inside_tools_task_is_allowed():
    """The tool is the only path, so the command it wraps must not be blocked."""
    assert _shell("tools/task land --batch 42")["allow"] is True


def test_a_raw_worktree_command_is_blocked():
    decision = _shell("git worktree add ../horn-HORN-1 feat/HORN-1-x")
    assert decision["allow"] is False
    assert "tools/task" in decision["message"]


def test_a_raw_jira_helper_call_is_blocked():
    decision = _shell("python3 .superpowers/sdd/phase0/jira.py move HORN-1 Done")
    assert decision["allow"] is False
    assert "workflow" in decision["message"]


def test_the_third_identical_poll_is_blocked():
    state = {}
    first = _shell("tail -3 /tmp/check.log", state)
    second = _shell("tail -3 /tmp/check.log", first["state"])
    third = _shell("tail -3 /tmp/check.log", second["state"])
    assert first["allow"] is True and second["allow"] is True
    assert third["allow"] is False
    assert "timeout 28" in third["message"]


def test_numbered_polls_are_allowed():
    state = {}
    for index in range(1, 5):
        decision = _shell(f"echo '--- poll {index} ---'; tail -3 /tmp/check.log", state)
        assert decision["allow"] is True
        state = decision["state"]


def test_a_foreground_full_suite_is_blocked():
    decision = _shell("python3 -m pytest tests -q")
    assert decision["allow"] is False
    assert "nohup" in decision["message"]
    assert _shell("tools/check.sh")["allow"] is False


def test_a_backgrounded_suite_is_allowed_and_a_foreground_fast_one_is_not():
    assert _shell("nohup tools/check.sh > /tmp/x.log 2>&1 &")["allow"] is True
    # --fast still takes minutes: the rule is about the foreground, not the scope
    assert _shell("tools/check.sh --fast")["allow"] is False
    assert _shell("nohup tools/check.sh --fast > /tmp/x.log 2>&1 &")["allow"] is True


def test_task_start_reports_doctor_and_allows():
    decision = agent_guard.decide("beforeRun", {"prompt": "continue"}, {})
    assert decision["allow"] is True
    assert "doctor" in decision["message"]


def test_an_unknown_event_and_an_empty_payload_are_allowed():
    assert agent_guard.decide("afterTool", {}, {})["allow"] is True
    assert agent_guard.decide("onEvent", {"payload": {}}, {})["allow"] is True


def test_the_plugin_adapter_speaks_the_documented_hook_names():
    adapter = (ROOT / "tools" / "events" / "cline_agent_guard.mjs").read_text(
        encoding="utf-8")
    for name in ("beforeTool", "beforeRun"):
        assert name in adapter, name
    assert "agent_guard.py" in adapter
