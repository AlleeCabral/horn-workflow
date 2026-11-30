"""The revert proof: a new test must fail when the production change is undone.

Both cases are driven end to end in a throwaway repository, because the tool
rewrites files: the first test checks that it proves a real test and puts the tree
back, the second that it names a test which passes anyway.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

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
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_tiny.py").write_text(TEST_FILE, encoding="utf-8")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "HORN-1 chore: seed")
    _git(tmp_path, "switch", "-q", "-c", "chore/HORN-2-proof")
    (tmp_path / "tiny.py").write_text("def value():\n    return 2\n", encoding="utf-8")
    return tmp_path


def _append(repo: Path, text: str) -> None:
    path = repo / "tests" / "test_tiny.py"
    path.write_text(path.read_text(encoding="utf-8") + text, encoding="utf-8")


def _prove(repo: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(TOOL), "--base", "main"],
                          cwd=repo, capture_output=True, text=True)


def test_a_test_that_fails_without_the_change_is_a_proof(tmp_path):
    repo = _repo(tmp_path)
    _append(repo, "\ndef test_it_is_two():\n    assert value() == 2\n")

    result = _prove(repo)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "ok" in result.stdout
    assert (repo / "tiny.py").read_text(encoding="utf-8") == "def value():\n    return 2\n"


def test_a_test_that_passes_anyway_is_named(tmp_path):
    repo = _repo(tmp_path)
    _append(repo, "\ndef test_always():\n    assert True\n")

    result = _prove(repo)

    assert result.returncode == 1
    assert "tests/test_tiny.py::test_always" in result.stdout
    assert (repo / "tiny.py").read_text(encoding="utf-8") == "def value():\n    return 2\n"
