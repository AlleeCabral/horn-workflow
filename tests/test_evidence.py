"""Evidence ranking: which label wins, and how each one is badged (Phase 1 Task 1).

The rule this file pins: a number is only ever as strong as its weakest input, and
the UI never has to guess a label.  Ranking and badge text live here, in the
domain layer, so the report, the view model and the browser all read one table.

Run standalone:   python3 tests/test_evidence.py
Run under pytest: python3 -m pytest tests/test_evidence.py -q
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow.domain.evidence import (EVIDENCE_RANK, EvidenceLabel,  # noqa: E402
                                      labelled, short_label, weakest)


def test_every_label_has_a_rank_and_a_badge():
    for label in EvidenceLabel:
        assert label.value in EVIDENCE_RANK
        assert short_label(label.value).strip()


def test_weakest_picks_the_lowest_rank():
    assert weakest("MEASURED", "ONE_DIMENSIONAL_SIMULATION") == "ONE_DIMENSIONAL_SIMULATION"
    assert weakest("BEM_SIMULATION", "ANALYTICAL_ESTIMATE") == "ANALYTICAL_ESTIMATE"
    assert weakest() == "ANALYTICAL_ESTIMATE"
    assert weakest("NOT_A_LABEL", "MEASURED") == "ANALYTICAL_ESTIMATE"


def test_weakest_keeps_the_first_of_two_equal_labels():
    assert weakest("BEM_SIMULATION", "FEM_SIMULATION") == "BEM_SIMULATION"


def test_the_rank_order_is_the_one_the_spec_names():
    order = ["USER_INPUT", "ANALYTICAL_ESTIMATE", "ONE_DIMENSIONAL_SIMULATION",
             "BEM_SIMULATION", "MEASURED"]
    ranks = [EVIDENCE_RANK[label] for label in order]
    assert ranks == sorted(ranks) and len(set(ranks)) == len(ranks)
    assert EVIDENCE_RANK["STRUCTURAL_SCREENING"] == EVIDENCE_RANK["ANALYTICAL_ESTIMATE"]
    assert EVIDENCE_RANK["FEM_SIMULATION"] == EVIDENCE_RANK["BEM_SIMULATION"]


def test_short_label_is_the_badge_text():
    assert short_label("USER_INPUT") == "input"
    assert short_label("ANALYTICAL_ESTIMATE") == "estimate"
    assert short_label("ONE_DIMENSIONAL_SIMULATION") == "1-D model"
    assert short_label("BEM_SIMULATION") == "3-D BEM"
    assert short_label("FEM_SIMULATION") == "FEM"
    assert short_label("MEASURED") == "measured"
    assert short_label("STRUCTURAL_SCREENING") == "structural"
    assert short_label("NOT_A_LABEL") == "estimate"


def test_labelled_drops_non_finite_values():
    assert labelled(float("nan"), "dB", "ONE_DIMENSIONAL_SIMULATION")["value"] is None
    assert labelled(float("inf"), "dB", "ONE_DIMENSIONAL_SIMULATION")["value"] is None
    assert labelled(None, "dB", "BEM_SIMULATION")["value"] is None


def test_labelled_carries_value_unit_evidence_and_badge():
    assert labelled(104.5, "dB", "ONE_DIMENSIONAL_SIMULATION") == {
        "value": 104.5, "unit": "dB",
        "evidence": "ONE_DIMENSIONAL_SIMULATION", "badge": "1-D model"}
    big = labelled(1e12, "Pa", "MEASURED")
    assert big["value"] == pytest.approx(1e12) and math.isfinite(big["value"])


def test_labelled_does_not_invent_an_unknown_label():
    """An unknown label is badged and ranked as an estimate, never as itself."""
    out = labelled(3.0, "mm", "NOT_A_LABEL")
    assert out["evidence"] == "ANALYTICAL_ESTIMATE"
    assert out["badge"] == "estimate"
