"""The fold's own checks, measured from the geometry it generates (HORN-92).

The area law used to be compared with the sections the fold had just written it
into, so the comparison restated its own input and always passed: a bend whose
walls were squeezed 40 percent reported an rms of 0.0 (audit P2, plan Review
Focus item 1).  These tests measure the walls instead.

Run standalone:   python3 tests/test_fold_evaluate.py
Run under pytest: python3 -m pytest tests/test_fold_evaluate.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import config, fold                                          # noqa: E402
from hornflow.architecture.front_loaded import build_master                # noqa: E402

EXAMPLE = ROOT / "params" / "horn_jbl_1200b.yaml"
LIMITS = {"f_passband_max": 200.0, "wall_mm": 18.0, "min_bend_radius_m": 0.0}


def _master():
    params = config.load(EXAMPLE)
    _, master = build_master(params, "folded_horn")
    return params, master


def _u_fold_centreline(master, radius: float = 0.33):
    return fold.Centreline.from_points(fold.paths.ufold_path(master.length, radius))


def test_a_pinched_bend_fails_the_area_law(pinch_sections):
    """A bend squeezed to 60 percent is a GEOMETRY failure, and says why."""
    _, master = _master()
    centreline = _u_fold_centreline(master)
    clean = fold.build_fold_candidate("u_fold", master, centreline, LIMITS)
    assert clean.bends, "the fold has no bend to pinch"
    station = clean.bends[0].s0

    pinch_sections(station, 0.6, 0.05)
    pinched = fold.build_fold_candidate("u_fold", master, centreline, LIMITS)

    assert pinched.valid is False
    failure = pinched.metadata["area_law_failure"]
    assert failure["category"] == "GEOMETRY"
    assert failure["worst_rel"] > 0.05
    assert abs(failure["station_m"] - station) <= 0.05
    assert failure["realised_area_m2"] < failure["law_area_m2"]
    text = " ".join(pinched.warnings)
    assert "area_law_rms" in text
    assert "the realised area" in text and "the law" in text


def test_the_test_hook_is_not_in_production():
    """``build_fold_candidate`` takes no ``contraction`` keyword any more."""
    import inspect

    parameters = inspect.signature(fold.build_fold_candidate).parameters
    assert "contraction" not in parameters, sorted(parameters)


def test_the_area_law_rms_says_it_is_restated():
    """Until the mesh slices land, the rms is labelled as the restatement it is.

    The area law is measured from corners the fold built out of the target
    sections, so the check cannot disagree with the law it restates (audit P2).
    Task 3.2b replaces the measurement; until then the view and the report say
    what the number really is, and keep the label an ANALYTICAL_ESTIMATE.
    """
    _, master = _master()
    centreline = _u_fold_centreline(master)
    candidate = fold.build_fold_candidate("u_fold", master, centreline, LIMITS)
    report = fold.report_from_candidate(candidate, LIMITS)

    assert report["area_law_source"] == "measured from target sections (restated)"
    assert report["evidence"] == "ANALYTICAL_ESTIMATE"

    from hornflow.reporting import markdown

    text = markdown._render_sections({"best_folded": candidate, "master": master})
    section = text.split("## 6. Best folded-horn result", 1)[1].split("\n## ", 1)[0]
    assert "measured from target sections (restated)" in section, section


def test_a_clean_fold_reports_a_small_realised_rms():
    """The JBL U fold keeps its walls on the law to three digits."""
    _, master = _master()
    valid = [c for c in fold.UFold().generate(master, LIMITS) if c.valid]
    assert valid, "the JBL U fold has no valid candidate at all"
    for candidate in valid:
        assert candidate.area_law_max_rel <= 1e-3, candidate.warnings
        assert candidate.area_report.rms <= 1e-3, candidate.warnings


# ---------------------------------------------------------------------------
#  a fold id names the geometry that made it (HORN-93, audit U5)
# ---------------------------------------------------------------------------
def test_fold_ids_differ_when_only_the_bend_radius_changes():
    """Four U folds at four radii used to share one id (audit U5)."""
    _, master = _master()
    ids = {}
    for radius in (0.05, 0.10, 0.20, 0.33):
        centreline = _u_fold_centreline(master, radius)
        candidate = fold.build_fold_candidate("u_fold", master, centreline, LIMITS)
        ids[candidate.fold_id] = radius
    assert len(ids) == 4, sorted(ids)


def test_a_fold_id_reads_as_its_geometry():
    _, master = _master()
    candidate = fold.build_fold_candidate("u_fold", master,
                                          _u_fold_centreline(master, 0.10), LIMITS)
    family, radius, angle, digest = candidate.fold_id.split("-")
    assert family == "u_fold"
    assert float(radius[1:]) == pytest.approx(0.10, abs=0.01)
    # The angle is the bend's own measured turn, not the 180 deg the preset asked
    # for: the sampled arc loses its first and last chord, so it reads about 175.
    assert 170.0 <= float(angle) <= 180.0, angle
    assert len(digest) == 4


def test_a_fold_id_ignores_the_limits_that_made_it():
    """The same geometry under two limit sets is one fold, so it has one id."""
    _, master = _master()
    centreline = _u_fold_centreline(master, 0.33)
    strict = fold.build_fold_candidate("u_fold", master, centreline, LIMITS)
    loose = fold.build_fold_candidate(
        "u_fold", master, centreline,
        {"f_passband_max": 400.0, "wall_mm": 18.0, "min_bend_radius_m": 0.05,
         "area_rms_tol": 0.5})
    assert strict.fold_id == loose.fold_id
