"""Evidence labels and provenance.

Every numerical result that reaches a report must carry an EvidenceLabel so no
estimate can be mistaken for a simulation (a hard requirement of the spec).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum


class EvidenceLabel(str, Enum):
    USER_INPUT = "USER_INPUT"
    MEASURED = "MEASURED"
    ANALYTICAL_ESTIMATE = "ANALYTICAL_ESTIMATE"
    ONE_DIMENSIONAL_SIMULATION = "ONE_DIMENSIONAL_SIMULATION"
    BEM_SIMULATION = "BEM_SIMULATION"
    FEM_SIMULATION = "FEM_SIMULATION"
    STRUCTURAL_SCREENING = "STRUCTURAL_SCREENING"


# --------------------------------------------------------------------------- #
#  the evidence ladder (Phase 1 Task 1)
# --------------------------------------------------------------------------- #
# How strong a label is, from a value someone typed to a value someone measured.
# Two labels deliberately share a rank: a structural screening and an analytical
# estimate are both closed-form, and a BEM and an FEM solve are both a 3-D
# simulation.  An unknown label ranks exactly as an estimate, never higher: an
# unrecognised string must not make a claim look stronger.
EVIDENCE_RANK: dict[str, int] = {
    EvidenceLabel.USER_INPUT.value: 0,
    EvidenceLabel.ANALYTICAL_ESTIMATE.value: 1,
    EvidenceLabel.STRUCTURAL_SCREENING.value: 1,
    EvidenceLabel.ONE_DIMENSIONAL_SIMULATION.value: 2,
    EvidenceLabel.BEM_SIMULATION.value: 3,
    EvidenceLabel.FEM_SIMULATION.value: 3,
    EvidenceLabel.MEASURED.value: 4,
}

# The badge text the UI shows.  Short on purpose: it sits beside a number.
SHORT_LABELS: dict[str, str] = {
    EvidenceLabel.USER_INPUT.value: "input",
    EvidenceLabel.ANALYTICAL_ESTIMATE.value: "estimate",
    EvidenceLabel.STRUCTURAL_SCREENING.value: "structural",
    EvidenceLabel.ONE_DIMENSIONAL_SIMULATION.value: "1-D model",
    EvidenceLabel.BEM_SIMULATION.value: "3-D BEM",
    EvidenceLabel.FEM_SIMULATION.value: "FEM",
    EvidenceLabel.MEASURED.value: "measured",
}

FALLBACK_LABEL = EvidenceLabel.ANALYTICAL_ESTIMATE.value


def known_label(label) -> str:
    """``label`` as one of the known labels; anything else is an estimate."""
    text = str(getattr(label, "value", label) or "").strip()
    return text if text in EVIDENCE_RANK else FALLBACK_LABEL


def weakest(*labels: str) -> str:
    """The lowest-ranked label; no labels, or only unknown ones, is an estimate."""
    known = [known_label(label) for label in labels]
    if not known:
        return FALLBACK_LABEL
    return min(known, key=lambda label: EVIDENCE_RANK[label])


def short_label(label: str) -> str:
    """The badge text for ``label`` ("1-D model", "3-D BEM", ...)."""
    return SHORT_LABELS[known_label(label)]


def labelled(value, unit: str, evidence: str) -> dict:
    """One number with its unit, its evidence label and the badge the UI shows.

    A NaN, an infinity or something that is not a number becomes ``None``: a
    non-finite value is an unknown, and printing it as if it were a result is how
    "nan dB" reached the report (audit U8).
    """
    label = known_label(evidence)
    try:
        number = float(value) if value is not None else None
    except (TypeError, ValueError):
        number = None
    if number is not None and not math.isfinite(number):
        number = None
    return {"value": number, "unit": str(unit),
            "evidence": label, "badge": SHORT_LABELS[label]}


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def code_version() -> str:
    """What code produced a run: ``git describe --always --dirty`` when git is here.

    A run that cannot name its code cannot be reproduced, so the fallback is the
    package version rather than an empty string (audit S7).
    """
    import subprocess
    from pathlib import Path

    from .. import __version__

    root = Path(__file__).resolve().parents[2]
    try:
        out = subprocess.run(["git", "describe", "--always", "--dirty"],
                             cwd=root, capture_output=True, text=True,
                             timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        return __version__
    text = (out.stdout or "").strip()
    return text if out.returncode == 0 and text else __version__


@dataclass
class Provenance:
    """Where a value or artifact came from."""

    source: str
    method: str
    evidence: str = EvidenceLabel.ANALYTICAL_ESTIMATE.value
    solver: str | None = None
    solver_version: str | None = None
    created_utc: str = field(default_factory=now_utc)
    git_commit: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Provenance":
        known = {f: d.get(f) for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        return cls(**known)  # type: ignore[arg-type]


# --------------------------------------------------------------------------- #
#  the stored 3-D result against the design on screen (HORN-256)
# --------------------------------------------------------------------------- #
# The app and the report both read these, so they live in the domain layer: a
# report about a run must not depend on the app that displays it.


def three_d_matches_design(validation: dict) -> bool:
    """True when the stored 3-D result carries the displayed geometry's hash."""
    validation = validation or {}
    expected = (validation.get("design") or {}).get("geometry_sha256")
    actual = (validation.get("three_d") or {}).get("geometry_sha256")
    return bool(expected and actual and expected == actual)


def manufacturing_geometry_note(validation: dict) -> str | None:
    """The warning when the variants' ranked fold is not the displayed one."""
    validation = validation or {}
    ranked = validation.get("fold_id")
    shown = (validation.get("design") or {}).get("fold_id")
    if ranked and shown and ranked != shown:
        return ("The 3-D-print and plywood variants use the ranked fold, which differs "
                "from the design shown in Viewer. Check their geometry before building.")
    return None
