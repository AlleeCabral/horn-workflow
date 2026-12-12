"""The whole 3-D stage: one point per job, one collect that assembles the rest.

One case lives here: ``jbl-stage``.  Its band is the mouth check's own 32-point
grid, so the plan job needs no dependency to name it; each solve job measures one
frequency on the design (ground and free-standing), and the collect job merges the
two runs and writes the field, the event and ``three_d.json``.
"""

from __future__ import annotations

from .common import Case, STAGE_CASE
from .mouth_ground import frequencies as mouth_frequencies


def frequencies() -> list:
    """The stage's 32 band points: the mouth check's grid, 50 to 200 Hz."""
    return mouth_frequencies()


CASES = {STAGE_CASE: Case(name=STAGE_CASE, oracle="harness", frequencies=frequencies)}
