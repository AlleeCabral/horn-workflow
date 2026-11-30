"""The commit-msg hook: the HORN key in the subject names the branch's task.

One task = one Jira issue = one branch = one pull request.  When that slips, the
mistake is invisible until somebody reads the board: Task 15 was implemented on
`feat/HORN-29-...` while its issue was HORN-48, which cost four Jira transitions
and a comment trail (Phase 0 ledger, ruling 83).

The hook is exercised through git itself: a throwaway repository per test, the
real `.githooks/commit-msg`, and the message git would hand it.

Run standalone:   python3 tests/test_process_hooks.py
Run under pytest: python3 -m pytest tests/test_process_hooks.py -q
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / ".githooks" / "commit-msg"

GIT = ["git", "-c", "user.email=hook@example.com", "-c", "user.name=hook",
       "-c", "init.defaultBranch=main", "-c", "commit.gpgsign=false"]


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(GIT + list(args), cwd=repo, capture_output=True,
                          text=True, check=True)


def _repo(tmp_path: Path, branch: str) -> Path:
    """A repository on `branch`, with one commit already on it."""
    subprocess.run(GIT + ["init", "-q", "-b", branch, "."], cwd=tmp_path,
                   capture_output=True, text=True, check=True)
    _git(tmp_path, "commit", "-q", "--allow-empty", "-m", "HORN-1 chore: seed")
    return tmp_path


def _run(repo: Path, subject: str, **env: str) -> subprocess.CompletedProcess:
    """Run the hook on a message the way git would, on `repo`'s current branch."""
    message = repo / ".git" / "COMMIT_EDITMSG"
    message.write_text(subject + "\n", encoding="utf-8")
    environment = dict(os.environ)
    environment.pop("HORNFLOW_ALLOW_KEY_MISMATCH", None)
    environment.update(env)
    return subprocess.run(["sh", str(HOOK), str(message)], cwd=repo,
                          capture_output=True, text=True, env=environment)


def test_the_branch_key_and_the_subject_key_must_agree(tmp_path):
    repo = _repo(tmp_path, "chore/HORN-81-lean-process")

    ok = _run(repo, "HORN-81 chore(hooks): refuse a subject for another task")
    assert ok.returncode == 0, ok.stderr

    wrong = _run(repo, "HORN-77 chore(hooks): refuse a subject for another task")
    assert wrong.returncode != 0
    assert "HORN-77" in wrong.stderr and "HORN-81" in wrong.stderr


def test_a_subject_without_a_key_is_refused(tmp_path):
    repo = _repo(tmp_path, "chore/HORN-81-lean-process")

    result = _run(repo, "chore(hooks): the key is missing")

    assert result.returncode != 0
    assert "HORN-81" in result.stderr


def test_a_branch_without_a_key_is_left_alone(tmp_path):
    """The hook has nothing to compare, and a docs branch may predate the rule."""
    repo = _repo(tmp_path, "docs/audit-and-roadmap")

    assert _run(repo, "docs: a change with no task").returncode == 0


def test_the_override_is_explicit_and_says_so(tmp_path):
    repo = _repo(tmp_path, "chore/HORN-81-lean-process")

    result = _run(repo, "HORN-2 chore: a deliberate exception",
                  HORNFLOW_ALLOW_KEY_MISMATCH="1")

    assert result.returncode == 0
    assert "override" in result.stderr.lower()


if __name__ == "__main__":  # pragma: no cover - manual run helper
    sys.exit(subprocess.call([sys.executable, "-m", "pytest", __file__, "-q"]))
