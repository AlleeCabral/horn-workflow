"""The exact-oracle record behind the "3-D BEM" badge (ADR-0018, D1 as amended).

The badge is a claim about the solver, so these tests pin what has to hold before it is
printed: every oracle row names a run, a commit, a measured and an expected value, it
passes, and the commit it was measured on is behind the checkout. One broken row and
the badge is "3-D BEM, not validated" again.

Run:  python3 -m pytest tests/test_oracles.py -q
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow.physics import oracles                                           # noqa: E402

GIT_ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")


def _git(cwd, *args) -> str:
    done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                          env=GIT_ENV)
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


def _repo(tmp_path: Path) -> tuple[Path, str, str]:
    """A repository with two roots: ``main`` one, ``side`` one, main on top."""
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    (root / "a.txt").write_text("a", encoding="utf-8")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "main one")
    main_sha = _git(root, "rev-parse", "HEAD")
    _git(root, "checkout", "-q", "-b", "side")
    (root / "b.txt").write_text("b", encoding="utf-8")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "side one")
    side_sha = _git(root, "rev-parse", "HEAD")
    _git(root, "checkout", "-q", "main")
    return root, main_sha, side_sha


def _rows(commit: str, count: int = 2) -> tuple:
    return tuple({"oracle": f"oracle {index}", "run": 1000 + index, "commit": commit,
                  "measured": "1.0 percent", "expected": "analytic",
                  "verdict": "pass"} for index in range(count))


def test_validated_badge_requires_every_oracle_record(tmp_path):
    """The whole record holds, then each single break refuses the state and says which."""
    root, main_sha, side_sha = _repo(tmp_path)
    good = _rows(main_sha)

    assert oracles.state(good, root=root, rev="main") == oracles.VALIDATED_STATE
    assert oracles.badge(good, root=root, rev="main") == oracles.BADGE
    assert oracles.record(good, root=root, rev="main")["problems"] == []

    missing = (good[0], dict(good[1], run=None))
    failing = (dict(good[0], verdict="fail"), good[1])
    elsewhere = (good[0], dict(good[1], commit=side_sha))

    for broken, oracle_name in ((missing, "oracle 1"), (failing, "oracle 0"),
                                (elsewhere, "oracle 1")):
        assert oracles.state(broken, root=root, rev="main") == oracles.UNVALIDATED_STATE
        assert oracles.badge(broken, root=root, rev="main") == oracles.UNVALIDATED
        said = oracles.problems(broken, root=root, rev="main")
        assert len(said) == 1 and oracle_name in said[0], said


def test_a_row_without_a_commit_is_not_placed_and_a_half_filled_row_is_refused(tmp_path):
    root, main_sha, _side = _repo(tmp_path)
    no_commit = (dict(_rows(main_sha)[0], commit=""),)
    half = (dict(_rows(main_sha)[0], measured=""),)
    assert "no run and commit recorded" in oracles.problems(no_commit, root=root,
                                                           rev="main")[0]
    assert "no measured and expected value" in oracles.problems(half, root=root,
                                                               rev="main")[0]


def test_the_shipped_record_is_every_row_filled_or_none_of_it():
    """A row is whole: run, commit, measured, expected and a verdict, never half."""
    assert oracles.ORACLES
    for row in oracles.ORACLES:
        assert set(row) == {"oracle", "run", "commit", "measured", "expected",
                            "verdict"}, row
        for field in ("oracle", "expected", "verdict"):
            assert str(row[field]).strip(), row
        if row["run"] is not None:
            assert str(row["commit"]).strip() and row["measured"].strip(), row
        else:
            assert not str(row["commit"] or "").strip() and not row["measured"].strip()


def test_the_shipped_record_says_what_its_rows_say():
    """Every exact oracle passes, so the badge is the validated one."""
    assert oracles.state() == oracles.VALIDATED_STATE
    assert oracles.badge() == oracles.BADGE
    assert oracles.problems() == []
    assert not any("rigid piston in a baffle" in row["oracle"] for row in oracles.ORACLES)


def test_the_baffled_piston_row_stays_as_a_diagnostic():
    """The old gate oracle is not a gate any more, and the page still carries it."""
    text = (ROOT / "docs" / "adr.md").read_text(encoding="utf-8")
    start = text.index("## ADR-0018")
    end = text.index("\n## ADR-", start + 1) if "\n## ADR-" in text[start + 1:] \
        else len(text)
    section = text[start:end]
    assert "rigid piston in a baffle" in section
    assert "47108101847" in section
    assert "diagnostic" in section.lower()


def test_the_adr_table_names_every_oracle_and_its_run():
    """The document and the module are one table: no row in one and not the other."""
    text = (ROOT / "docs" / "adr.md").read_text(encoding="utf-8")
    start = text.index("## ADR-0018")
    end = text.index("\n## ADR-", start + 1) if "\n## ADR-" in text[start + 1:] \
        else len(text)
    section = text[start:end]
    for row in oracles.ORACLES:
        assert row["oracle"] in section, row["oracle"]
        if row["run"] is not None:
            assert str(row["run"]) in section, row["run"]
            assert row["commit"][:9] in section, row["commit"]


def test_the_one_d_note_is_the_owner_sentence():
    """The note is about the 1-D model, and it is the sentence the owner wrote."""
    assert oracles.ONE_D_NOTE.startswith("1-D model: within 3 dB of 3-D on the JBL")
    assert "86 to 118 Hz" in oracles.ONE_D_NOTE
    assert "5 to 7 percent" in oracles.ONE_D_NOTE
