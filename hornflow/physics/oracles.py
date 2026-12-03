"""The exact-oracle record a validated 3-D badge stands on (ADR-0018, D1 as amended).

The owner's decision of 2026-12-03 splits the two checks: the badge "3-D BEM" rests on
the exact oracles alone (problems whose answers are known in closed form), and the 1-D
model check is recorded as a property of the 1-D model, not of the solver.

A row passes when it names its run and its commit, states what was measured and what
was expected, carries the verdict "pass", and its commit is an ancestor of the
checkout. Every row passing is ``BEM_VALIDATED`` and the badge ``3-D BEM``; one row
missing, failing or measured on a commit this checkout does not contain and the badge
falls back to ``3-D BEM, not validated``. The badge asks git, so a number cannot be
quoted from a commit that the code on screen never had.
"""

from __future__ import annotations

import subprocess
from functools import lru_cache
from pathlib import Path

BADGE = "3-D BEM"
UNVALIDATED = "3-D BEM, not validated"
VALIDATED_STATE = "BEM_VALIDATED"
UNVALIDATED_STATE = "BEM_UNVALIDATED"
ROOT = Path(__file__).resolve().parents[2]

# The 1-D model check is not here: it compares the 1-D model with the 3-D solve, so it
# describes the 1-D model and enters no solver verdict (owner, 2026-12-03).
ONE_D_NOTE = ("1-D model: within 3 dB of 3-D on the JBL example except 86 to 118 Hz, "
              "where it places the first dip about 5 to 7 percent high.")

# oracle, run, commit, measured, expected, verdict. One row per exact problem, and the
# measured text is the summary of the run the row names (ADR-0018's table is this one).
ORACLES = (
    {"oracle": "pulsating sphere, radius 0.3 m, 60 and 200 Hz",
     "run": 47070987598, "commit": "0504beafc1ebb0272c12ffcfe51f0473f873a7f6",
     "measured": "worst 0.45 percent at 60 Hz",
     "expected": "analytic, real and imaginary parts within 2 percent",
     "verdict": "pass"},
    {"oracle": "closed-closed pipe, 1.499 m, rings 20 / 32 stations",
     "run": 47071293822, "commit": "0504beafc1ebb0272c12ffcfe51f0473f873a7f6",
     "measured": "114.94 Hz, +0.47 percent",
     "expected": "c / 2L = 114.41 Hz, within 0.5 percent",
     "verdict": "pass"},
    {"oracle": "uniform open pipe, 20 x 32",
     "run": 46964038794, "commit": "fecaef172283da0bf97dfc65717aebef9fb8f028",
     "measured": "54.69 Hz, +1.35 percent",
     "expected": "53.96 Hz (finite-lip end correction), within 3 percent",
     "verdict": "pass"},
    {"oracle": "uniform open pipe, 32 x 64",
     "run": 46964779006, "commit": "fecaef172283da0bf97dfc65717aebef9fb8f028",
     "measured": "53.55 Hz, -0.77 percent",
     "expected": "53.96 Hz (finite-lip end correction), within 3 percent",
     "verdict": "pass"},
    {"oracle": "piston on a rigid sphere, ka 0.2, 0.5, 1.0 and 2.0",
     "run": 47117864210, "commit": "14501dd17931b9ea2033bf19055f9c6d11a54149",
     "measured": "worst +0.12 dB at 36.4 Hz (ka 0.2), phase within 0.05 degrees",
     "expected": "the Morse and Ingard cap series, impedance within 2 dB and phase "
                 "within 10 degrees",
     "verdict": "pass"},
    {"oracle": "two-monopole image, 60 and 120 Hz",
     "run": 47071744993, "commit": "0504beafc1ebb0272c12ffcfe51f0473f873a7f6",
     "measured": "worst -0.38 dB at 120 Hz",
     "expected": "the analytic monopole pair, within 1 dB",
     "verdict": "pass"},
)


@lru_cache(maxsize=256)
def _is_ancestor(commit: str, rev: str, root: str) -> bool:
    """Is ``commit`` behind ``rev``? An unknown commit is not, and neither is a row
    measured before it (git says no for both, which is the answer wanted)."""
    done = subprocess.run(["git", "merge-base", "--is-ancestor", commit, rev],
                          cwd=root, capture_output=True, text=True)
    return done.returncode == 0


def problems(records=ORACLES, *, root: Path | str = ROOT, rev: str = "HEAD") -> list[str]:
    """What stops the record from being a validated one, one sentence per row."""
    found: list[str] = []
    for row in records:
        name = row.get("oracle") or "(unnamed oracle)"
        run = row.get("run")
        commit = str(row.get("commit") or "")
        verdict = str(row.get("verdict") or "")
        if not isinstance(run, int) or run <= 0 or not commit:
            found.append(f"{name}: no run and commit recorded")
        elif not row.get("measured") or not row.get("expected"):
            found.append(f"{name}: no measured and expected value recorded")
        elif verdict != "pass":
            found.append(f"{name}: verdict {verdict or '(none)'}, not pass")
        elif not _is_ancestor(commit, rev, str(root)):
            found.append(f"{name}: run {run} measured on {commit[:9]}, which is not "
                         f"an ancestor of {rev}")
    return found


def state(records=ORACLES, *, root: Path | str = ROOT, rev: str = "HEAD") -> str:
    """``BEM_VALIDATED`` when every row holds, ``BEM_UNVALIDATED`` otherwise."""
    return UNVALIDATED_STATE if problems(records, root=root, rev=rev) else VALIDATED_STATE


def badge(records=ORACLES, *, root: Path | str = ROOT, rev: str = "HEAD") -> str:
    """The badge text a 3-D number carries: the state above in four words."""
    return BADGE if state(records, root=root, rev=rev) == VALIDATED_STATE else UNVALIDATED


def record(records=ORACLES, *, root: Path | str = ROOT, rev: str = "HEAD") -> dict:
    """The block a run stores beside its 3-D numbers: the state and the reason."""
    found = problems(records, root=root, rev=rev)
    return {"state": UNVALIDATED_STATE if found else VALIDATED_STATE,
            "badge": UNVALIDATED if found else BADGE,
            "problems": found}
