"""The preflight rules, and the one that compares a document with the suite.

The integration test is the point: the repository's own live documents must pass
their own rules, so a stale count or a moved path fails the suite rather than the
next review.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import preflight  # noqa: E402

TOOLS = ("tools/preflight.py", "tools/changed_tests.py", "tools/revert_proof.py",
         "tools/task")


def test_the_repository_passes_its_own_preflight(monkeypatch):
    monkeypatch.delenv("HORNFLOW_THEORY_LINE", raising=False)

    assert preflight.main() == 0


def test_a_comment_that_retells_the_review_is_reported(tmp_path, monkeypatch):
    """A "used to" comment teaches nothing at the call site (plan task 0.6)."""
    (tmp_path / "hornflow").mkdir()
    stale = tmp_path / "hornflow" / "example.py"
    stale.write_text("# the value used to be wrong (review item 3)\n", encoding="utf-8")
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "clean.py").write_text("# a value is checked here\n",
                                                 encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(preflight, "ROOT", tmp_path)

    found = preflight.rule_history(["hornflow/example.py", "tools/clean.py"])

    assert found and "hornflow/example.py:1" in found[0]


def test_the_history_rule_is_wired_into_main():
    text = (ROOT / "tools" / "preflight.py").read_text(encoding="utf-8")
    assert '("history", rule_history)' in text


def test_a_hyphen_used_as_a_dash_in_a_string_the_app_shows_is_reported(
        tmp_path, monkeypatch):
    """The rule reads the sentences the app shows, not only the characters.

    `Nothing to save yet - no draft value has changed` passed the em and en dash
    rule because its dash is an ordinary hyphen (HORN-215).
    """
    (tmp_path / "hornflow" / "app").mkdir(parents=True)
    (tmp_path / "hornflow" / "viz").mkdir()
    (tmp_path / "hornflow" / "app" / "view.py").write_text(
        '"""A module docstring is prose - it is not on screen."""\n'
        'REASON = "Nothing to save yet - no draft value has changed."\n'
        'CLEAN = "Nothing to save yet: no draft value has changed."\n',
        encoding="utf-8")
    (tmp_path / "hornflow" / "viz" / "app.js").write_text(
        "var why = 'Disabled - 13 required answers still missing';\n"
        "// a comment is not on screen - and keeps its hyphen\n"
        "var ok = 'Disabled: 13 required answers still missing';\n",
        encoding="utf-8")
    (tmp_path / "hornflow" / "viz" / "index.html").write_text(
        "<title>hornflow - viewer</title>\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(preflight, "ROOT", tmp_path)

    found = preflight.rule_ui_strings(["hornflow/app/view.py", "hornflow/viz/app.js",
                                       "hornflow/viz/index.html", "tests/test_x.py"])

    assert len(found) == 3, found
    assert "hornflow/app/view.py:2" in found[0], found
    assert "hornflow/viz/app.js:1" in found[1], found
    assert "hornflow/viz/index.html:1" in found[2], found


def test_the_ui_string_rule_is_wired_into_main():
    text = (ROOT / "tools" / "preflight.py").read_text(encoding="utf-8")
    assert '("ui-strings", rule_ui_strings)' in text


def test_a_copied_task_lifecycle_command_is_reported(tmp_path, monkeypatch):
    """The rules name `tools/task`; a command copied beside it gets run by hand."""
    (tmp_path / ".clinerules").mkdir()
    (tmp_path / ".clinerules" / "rules.md").write_text(
        "Run `gh pr merge 12 --auto` after the review.\n"
        "Never call `gh pr merge`, `git worktree` or `jira.py` directly.\n"
        "Start every task with `tools/task start HORN-12 feat x`.\n",
        encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(preflight, "ROOT", tmp_path)

    found = preflight.rule_task_tool([".clinerules/rules.md"])

    assert len(found) == 1
    assert "gh pr merge" in found[0]


def test_the_task_tool_rule_is_wired_into_main():
    text = (ROOT / "tools" / "preflight.py").read_text(encoding="utf-8")
    assert '("task", rule_task_tool)' in text


def test_a_test_module_that_imports_another_is_reported(tmp_path, monkeypatch):
    """CI splits the suite into four groups by timing, so the pair may never meet."""
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_pair.py").write_text(
        "from test_other import helper\n"
        "import test_other\n"
        "import dom_support\n", encoding="utf-8")
    (tmp_path / "tests" / "test_alone.py").write_text(
        "from dom_support import dom\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(preflight, "ROOT", tmp_path)

    found = preflight.rule_shards(["tests/test_pair.py", "tests/test_alone.py"])

    assert len(found) == 2, found
    assert found[0].startswith("tests/test_pair.py:1")
    assert found[1].startswith("tests/test_pair.py:2")


def test_the_shard_rule_is_wired_into_main():
    text = (ROOT / "tools" / "preflight.py").read_text(encoding="utf-8")
    assert '("shards", rule_shards)' in text


def test_a_plan_around_the_context_size_is_reported(tmp_path, monkeypatch):
    """A session that stops to save context costs a whole task.

    Cline compacts the context itself, so a line that budgets for it, in the
    rules or in the Cline notes, brings the stop back into the run.
    """
    (tmp_path / ".clinerules").mkdir()
    (tmp_path / ".clinerules" / "rules.md").write_text(
        "Stop when the conversation is at 80 percent of context.\n"
        "Never stop because of context size: Cline compacts the context itself.\n",
        encoding="utf-8")
    (tmp_path / "docs" / "cline").mkdir(parents=True)
    (tmp_path / "docs" / "cline" / "HANDOFF.md").write_text(
        "The context rule stopped the last run here.\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(preflight, "ROOT", tmp_path)

    found = preflight.rule_context([".clinerules/rules.md", "docs/cline/HANDOFF.md",
                                    "HANDOFF.md", "README.md"])

    assert len(found) == 2, found
    assert found[0].startswith(".clinerules/rules.md:1")
    assert found[1].startswith("docs/cline/HANDOFF.md:1")


def test_the_context_rule_is_wired_into_main():
    text = (ROOT / "tools" / "preflight.py").read_text(encoding="utf-8")
    assert '("context", rule_context)' in text


def test_the_rules_state_it_and_do_not_budget_for_context():
    text = (ROOT / ".clinerules" / "10-hornflow-workflow.md").read_text(encoding="utf-8")
    assert "Never stop because of context size: Cline compacts the context itself." in text
    assert preflight.rule_context([".clinerules/10-hornflow-workflow.md",
                                   "docs/cline/HANDOFF.md"]) == []


def test_a_stale_theory_count_is_reported(monkeypatch):
    monkeypatch.setenv("HORNFLOW_THEORY_LINE", "theory: 999/999 checks passed")

    found = preflight.rule_counts(preflight.tracked_files())

    assert found
    assert all("999/999" in line for line in found)


@pytest.mark.parametrize("token, wanted", [
    ("docs/cline/HANDOFF.md", True),
    ("hornflow/viz/viewer/ui/app.js", True),
    ("runs/abc/state.json", False),
    (".superpowers/sdd/phase0/ledger.md", False),
    ("https://example.com/x.md", False),
    ("hornflow/viz/viewer/ui/*.js", False),
    ("deliverables/report.md", False),
])
def test_which_backticked_tokens_name_a_tracked_path(token, wanted):
    assert preflight._looks_like_a_path(token) is wanted


@pytest.mark.parametrize("name", TOOLS)
def test_a_tool_starts_with_the_interpreter_line(name):
    """The docs run these as `tools/<name>.py`, so the shell has to know how."""
    first = (ROOT / name).read_text(encoding="utf-8").splitlines()[0]

    assert first == "#!/usr/bin/env python3"


@pytest.mark.parametrize("name", TOOLS)
def test_a_tool_is_executable(name):
    assert (ROOT / name).stat().st_mode & 0o111, f"{name} is not executable"


def test_preflight_runs_the_way_the_docs_show_it():
    run = subprocess.run([str(ROOT / "tools" / "preflight.py")], cwd=ROOT,
                         capture_output=True, text=True)

    assert run.returncode == 0, run.stdout + run.stderr
    assert "preflight: ok" in run.stdout
