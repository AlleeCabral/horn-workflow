"""The revert proof: a new test must fail when the production change is undone.

Both cases are driven end to end in a throwaway repository, because the tool
rewrites files: the first test checks that it proves a real test and puts the tree
back, the second that it names a test which passes anyway.
"""

from __future__ import annotations

import importlib.util
import signal
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "revert_proof.py"

GIT = ["git", "-c", "user.email=proof@example.com", "-c", "user.name=proof",
       "-c", "init.defaultBranch=main", "-c", "commit.gpgsign=false"]

TEST_FILE = """import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from tiny import value


def test_it_is_one():
    assert value() == 1
"""


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(GIT + list(args), cwd=repo, capture_output=True,
                          text=True, check=True)


def _repo(tmp_path: Path) -> Path:
    """A repository on a branch whose production change a new test can prove."""
    subprocess.run(GIT + ["init", "-q", "-b", "main", "."], cwd=tmp_path,
                   capture_output=True, text=True, check=True)
    (tmp_path / "tiny.py").write_text("def value():\n    return 1\n", encoding="utf-8")
    (tmp_path / "other.py").write_text("VERSION = 1\n", encoding="utf-8")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_tiny.py").write_text(TEST_FILE, encoding="utf-8")
    _commit(tmp_path, "HORN-1 chore: seed")
    _git(tmp_path, "switch", "-q", "-c", "chore/HORN-2-proof")
    (tmp_path / "tiny.py").write_text("def value():\n    return 2\n", encoding="utf-8")
    _commit(tmp_path, "HORN-2 chore: value is two")
    return tmp_path


def _commit(repo: Path, message: str) -> None:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)


def _append(repo: Path, text: str) -> None:
    path = repo / "tests" / "test_tiny.py"
    path.write_text(path.read_text(encoding="utf-8") + text, encoding="utf-8")


def _prove(repo: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(TOOL), "--base", "main"],
                          cwd=repo, capture_output=True, text=True)


def test_a_test_that_fails_without_the_change_is_a_proof(tmp_path):
    repo = _repo(tmp_path)
    _append(repo, "\ndef test_it_is_two():\n    assert value() == 2\n")
    _commit(repo, "HORN-2 test: prove the value is two")

    result = _prove(repo)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "ok" in result.stdout
    assert (repo / "tiny.py").read_text(encoding="utf-8") == "def value():\n    return 2\n"


def test_a_test_that_passes_anyway_is_named(tmp_path):
    repo = _repo(tmp_path)
    _append(repo, "\ndef test_always():\n    assert True\n")
    _commit(repo, "HORN-2 test: a test that proves nothing")

    result = _prove(repo)

    assert result.returncode == 1
    assert "tests/test_tiny.py::test_always" in result.stdout
    assert (repo / "tiny.py").read_text(encoding="utf-8") == "def value():\n    return 2\n"


def test_a_skipped_target_test_is_not_a_proof(tmp_path):
    """A skip is not evidence: the target never ran without the change.

    The skipping test shares a file with one that does fail, which is how a skip
    used to be counted as a pass: the file landed in the failed set, so the node
    itself was never looked at (HORN-100, Phase 1 ledger ruling 4).
    """
    repo = _repo(tmp_path)
    _append(repo, "\ndef test_it_is_two():\n    assert value() == 2\n"
                  "\n\ndef test_needs_a_browser():\n"
                  "    import pytest\n"
                  "    pytest.skip('no browser on PATH')\n"
                  "    assert value() == 2\n")
    _commit(repo, "HORN-2 test: one real proof and one skip")

    result = _prove(repo)

    assert result.returncode == 1, result.stdout + result.stderr
    assert "did not run without the change" in result.stdout
    assert "tests/test_tiny.py::test_needs_a_browser" in result.stdout
    assert (repo / "tiny.py").read_text(encoding="utf-8") == "def value():\n    return 2\n"


def test_a_branch_behind_main_reverts_only_its_own_files(tmp_path):
    """main has moved on; a file only main touched is not this branch's change."""
    repo = _repo(tmp_path)
    _append(repo, "\ndef test_it_is_two():\n    assert value() == 2\n")
    _commit(repo, "HORN-2 test: prove the value is two")
    _git(repo, "switch", "-q", "main")
    (repo / "other.py").write_text("VERSION = 2\n", encoding="utf-8")
    _commit(repo, "HORN-3 chore: main moves on")
    _git(repo, "switch", "-q", "chore/HORN-2-proof")

    result = _prove(repo)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "1 production file(s)" in result.stdout
    assert (repo / "other.py").read_text(encoding="utf-8") == "VERSION = 1\n"


def test_a_dirty_working_tree_is_refused_before_anything_is_reverted(tmp_path):
    repo = _repo(tmp_path)
    _append(repo, "\ndef test_it_is_two():\n    assert value() == 2\n")

    result = _prove(repo)

    assert result.returncode == 2
    assert "commit or stash" in result.stderr
    assert "def value():\n    return 2" in (repo / "tiny.py").read_text(encoding="utf-8")


def test_a_signal_restores_the_tree(tmp_path, monkeypatch):
    repo = _repo(tmp_path)
    _append(repo, "\ndef test_it_is_two():\n    assert value() == 2\n")
    _commit(repo, "HORN-2 test: prove the value is two")
    tool = _load_tool()
    monkeypatch.chdir(repo)
    root = tool.repo_root()
    base = tool.merge_base(root, tool.base_ref(root, "main"))
    files = tool.production(root, base)
    before = {name: (repo / name).read_text(encoding="utf-8") for name in files}
    backup = tool.revert(root, base, files)
    previous = signal.getsignal(signal.SIGTERM)
    try:
        tool.install_signal_handlers(root, files, backup)
        handler = signal.getsignal(signal.SIGTERM)
        with pytest.raises(SystemExit):
            handler(signal.SIGTERM, None)
    finally:
        signal.signal(signal.SIGTERM, previous)

    for name, text in before.items():
        assert (repo / name).read_text(encoding="utf-8") == text


def test_a_parametrised_test_counts_for_its_base_id(tmp_path):
    """``test_x[p]`` counts for the ``test_x`` the diff added (plan task 0.7).

    pytest reports each case as ``test_x[p]``; the diff names ``test_x``.  A
    parametrised new test that skipped never ran without the change, and the tool
    used to call it "passed without the change", which is a different sentence.
    """
    repo = _repo(tmp_path)
    _append(repo, "\nimport pytest\n\n\n"
                  "@pytest.mark.skip(reason='no browser')\n"
                  "@pytest.mark.parametrize('n', [2])\n"
                  "def test_the_value_is(n):\n    assert value() == n\n")
    _commit(repo, "HORN-2 test: a parametrised test that skips")

    result = _prove(repo)

    assert result.returncode != 0
    assert "did not run without the change" in result.stdout, result.stdout


def test_an_excluded_file_is_left_out(tmp_path):
    """The tool's own tests are exempt: undoing the tool undoes the prover."""
    repo = _repo(tmp_path)
    _append(repo, "\ndef test_it_is_two():\n    assert value() == 2\n")
    _commit(repo, "HORN-2 test: prove the value is two")

    result = subprocess.run([sys.executable, str(TOOL), "--base", "main",
                             "--exclude", "tests/test_tiny.py"],
                            cwd=repo, capture_output=True, text=True)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "left out by --exclude" in result.stdout, result.stdout


def _load_tool():
    spec = importlib.util.spec_from_file_location("revert_proof_under_test", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_tool_with_no_suffix_is_still_production(tmp_path):
    """`tools/task` is a script, not a `.py`, and its tests still have to fail."""
    repo = _repo(tmp_path)
    (repo / "tools").mkdir()
    (repo / "tools" / "task").write_text("#!/usr/bin/env python3\nprint('one')\n",
                                         encoding="utf-8")
    _commit(repo, "HORN-2 chore: the tool")

    names = _load_tool().production(repo, "main")

    assert "tools/task" in names


def test_a_hook_with_no_suffix_is_still_production(tmp_path):
    """`.clinerules/hooks/PreToolUse` has no suffix, and its tests still have to fail.

    The hook shipped with a green `test` check and a red `proof`: the four new
    tests passed with the branch undone, because the revert skipped a file whose
    name ends in no extension (HORN-205).
    """
    repo = _repo(tmp_path)
    hooks = repo / ".clinerules" / "hooks"
    hooks.mkdir(parents=True)
    (hooks / "PreToolUse").write_text("#!/usr/bin/env python3\nprint('{}')\n",
                                      encoding="utf-8")
    _commit(repo, "HORN-2 chore: the hook")

    names = _load_tool().production(repo, "main")

    assert ".clinerules/hooks/PreToolUse" in names

