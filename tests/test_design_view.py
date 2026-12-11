"""The design the app shows: straight, or the fold the owner saved (HORN-212).

The owner's ruling (ADR-0019): the app shows straight rings and sections by
default, and a fold becomes the design only when the owner saves it with "Save as
fold candidate".  Every view reads the run's one record; none picks a fold for
itself.

Run:  python3 -m pytest tests/test_design_view.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow.app import bend as B                                          # noqa: E402

STAMP = "2026-12-10T14:30:00+00:00"
BEND = {"s0": 0.2, "s1": 0.9, "radius_m": 0.33, "angle_rad": 3.14, "risk": "high"}


def _candidate(fold_id, family, *, source=None, saved_utc=None, bends=None):
    metadata = {}
    if source:
        metadata["source"] = source
    if saved_utc:
        metadata["saved_utc"] = saved_utc
    return {"fold_id": fold_id, "family": family, "valid": True,
            "bends": list(bends or []), "metadata": metadata,
            "length_m": 1.499, "sections": []}


def _state(folds, *, design=None, saved=None, chosen="u1"):
    validation = {"fold_id": chosen,
                  "fold_selection": {"saved_path":
                                     saved or {"present": False, "used": False}}}
    if design is not None:
        validation["design"] = design
    return {"fold_candidates": folds, "validation": validation,
            # a 1-D result exists: the Sound tab's label speaks about the design
            "simulation_runs": [{"candidate_id": "straight"}],
            "run": {"run_id": "run_20261210T143000+0000_aaaaaa",
                    "inputs": {"limits": {}}}}


def _fold_state():
    """A run whose D3 winner is a fold and whose owner saved nothing."""
    return _state([_candidate("s1", "straight"), _candidate("u1", "u_fold",
                                                            bends=[BEND])])


def _saved_state(**kw):
    saved = {"present": True, "used": True, "check": None, "reason": "",
             "saved_utc": STAMP}
    saved.update(kw)
    return _state([_candidate("s1", "straight"),
                   _candidate("p1", "path", source="saved path", saved_utc=STAMP,
                              bends=[BEND])],
                  design={"kind": "fold", "fold_id": "p1", "family": "path",
                          "saved_utc": STAMP},
                  saved=saved, chosen="p1")


def test_the_design_is_straight_until_the_owner_saves_a_fold():
    state = _fold_state()

    design = B.design_view(state)

    assert design["kind"] == "straight", design
    assert design["label"] == "Design: straight", design
    assert B.design_fold(state)["fold_id"] == "s1"


def test_a_saved_fold_the_run_built_is_the_design_and_names_its_day():
    design = B.design_view(_saved_state())

    assert design["kind"] == "fold", design
    assert design["name"] == "your saved path", design
    assert design["saved"] == "10 Dec 2026", design
    assert design["label"] == "Design: your saved path, saved 10 Dec 2026", design


def test_a_saved_fold_that_failed_a_check_leaves_the_design_straight():
    state = _state([_candidate("s1", "straight"), _candidate("u1", "u_fold",
                                                            bends=[BEND])],
                   design={"kind": "straight", "fold_id": "s1",
                           "family": "straight", "saved_utc": None},
                   saved={"present": True, "used": False, "check": "the wall check",
                          "reason": "the inner wall closes"})

    design = B.design_view(state)

    assert design["kind"] == "straight", design
    assert design["label"] == "Design: straight", design


def test_a_stored_run_without_the_record_reads_as_straight():
    """A run made before ADR-0019 shows straight, not the fold D3 ranked first."""
    state = _fold_state()                       # no validation["design"]

    assert B.design_record(state)["kind"] == "straight"
    assert B.design_fold(state)["fold_id"] == "s1"


def test_a_design_with_no_save_stamp_prints_no_day():
    state = _saved_state(saved_utc=None)
    state["validation"]["design"]["saved_utc"] = None

    design = B.design_view(state)

    assert design["label"] == "Design: your saved path", design
    assert design["saved"] is None


def test_a_named_fold_family_is_the_design_name():
    state = _state([_candidate("s1", "straight"), _candidate("u1", "u_fold",
                                                            bends=[BEND])],
                   design={"kind": "fold", "fold_id": "u1", "family": "u_fold",
                           "saved_utc": STAMP})

    assert B.design_view(state)["name"] == "U-fold"


def test_the_build_note_names_the_design_and_this_designs_build():
    """The sentence names the design and its parts, never a ticket (HORN-222)."""
    straight = B.design_view(_fold_state())
    fold = B.design_view(_saved_state())

    assert straight["build_note"].startswith("Design: straight"), straight
    assert fold["build_note"].startswith(fold["label"]), fold
    assert "HORN-40" not in fold["build_note"], fold
    assert fold["build_note"].endswith("These parts are this design's build."), fold


def test_the_bend_editor_opens_on_the_design_path():
    state = _fold_state()
    state["fold_candidates"][0]["metadata"]["path_spec"] = {"parts": [{"leg_m": 1.499}]}

    block = B.bend_view(state)

    assert block["fold_id"] == "s1", block
    assert block["family"] == "straight", block
    assert block["path_spec"]["parts"][0] == {"leg_m": 1.499}, block["path_spec"]


def test_sound_reads_the_design_and_not_the_ranked_fold():
    straight = B.acoustics_view(_fold_state())
    saved = B.acoustics_view(_saved_state())

    assert straight["bent"] is False, straight
    assert straight["needs_3d"] is False, straight
    assert straight["label"] == "the straight horn", straight
    assert saved["bent"] is True, saved
    assert saved["label"] == "unchanged by bending (1-D model)", saved
