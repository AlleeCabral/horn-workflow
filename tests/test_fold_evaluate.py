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


def test_the_area_law_rms_says_it_is_measured_from_the_mesh():
    """The rms is the body-mesh slice, and the view and report say so.

    The label is the audit's P2 record: a reader must be able to tell that the
    number came from the mesh the fold built, not from the sections the law was
    written into.
    """
    _, master = _master()
    centreline = _u_fold_centreline(master)
    candidate = fold.build_fold_candidate("u_fold", master, centreline, LIMITS)
    report = fold.report_from_candidate(candidate, LIMITS)

    assert report["area_law_source"] == "measured from the body mesh"
    assert report["evidence"] == "ANALYTICAL_ESTIMATE"

    from hornflow.reporting import markdown

    text = markdown._render_sections({"best_folded": candidate, "master": master})
    section = text.split("## 6. Best folded-horn result", 1)[1].split("\n## ", 1)[0]
    assert "measured from the body mesh" in section, section


def test_a_clean_fold_reports_a_small_realised_rms():
    """The JBL J fold keeps its walls on the law to three digits."""
    _, master = _master()
    valid = [c for c in fold.JFold().generate(master, LIMITS) if c.valid]
    assert valid, "the JBL J fold has no valid candidate at all"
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


def _straight_design():
    """One generated design, the shape the 3-D stage fingerprints."""
    import copy

    _params, master = _master()
    return copy.deepcopy(fold.StraightFold().generate(master, LIMITS)[0])


def test_the_geometry_fingerprint_ignores_last_bit_noise():
    """HORN-259: two CI runners built one design with different last bits.

    The 32-point stage came back as 20 jobs with one geometry hash and 12 with
    another, and the collect refused the 65.388 Hz point.  Rounding to the
    micrometre before hashing makes that noise the same design; a millimetre
    change still moves the hash.
    """
    import copy
    import dataclasses

    from hornflow.fold.base import geometry_fingerprint

    candidate = _straight_design()
    clean = geometry_fingerprint(candidate)

    noisy = copy.deepcopy(candidate)
    noisy.centreline.points[10][1] += 1e-12
    noisy.sections[5] = dataclasses.replace(
        noisy.sections[5], area=noisy.sections[5].area + 1e-12)
    assert geometry_fingerprint(noisy) == clean

    moved = copy.deepcopy(candidate)
    moved.centreline.points[10][1] += 1e-3          # one millimetre
    assert geometry_fingerprint(moved) != clean


def test_negative_zero_is_the_same_point_as_zero():
    from hornflow.fold.base import geometry_fingerprint

    candidate = _straight_design()
    candidate.centreline.points[0] = [0.0, 0.0, 0.0]
    positive = geometry_fingerprint(candidate)
    candidate.centreline.points[0] = [-0.0, 0.0, 0.0]
    assert geometry_fingerprint(candidate) == positive
