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

TOOLS = ("tools/preflight.py", "tools/changed_tests.py", "tools/revert_proof.py")


def test_the_repository_passes_its_own_preflight(monkeypatch):
    monkeypatch.delenv("HORNFLOW_THEORY_LINE", raising=False)

    assert preflight.main() == 0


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
