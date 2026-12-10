"""The whole 3-D stage in one job: no frequency matrix, no point, no judge.

One case lives here: ``jbl-stage``.  It is a job of its own (the field map and the
event figures with the badge of the day), so it asks the solver nothing per frequency
and writes no verdict.
"""

from __future__ import annotations

from .common import Case, STAGE_CASE


def frequencies() -> list:
    """No matrix: the stage job runs once."""
    return []


CASES = {STAGE_CASE: Case(name=STAGE_CASE, oracle="harness", frequencies=frequencies)}
