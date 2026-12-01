"""One path description for every fold (HORN-94, plan Design call 1).

A centreline is straight legs and circular arcs, and the straight, J, U and
serpentine folds are presets of it.  The legacy 2-D builder is copied into this
file verbatim (`_legacy_fold`) so the preset is proved to produce the same
stations, not a rebuilt guess at them.

Run standalone:   python3 tests/test_path_spec.py
Run under pytest: python3 -m pytest tests/test_path_spec.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow.fold import Arc, Leg, PathSpec, bounds_ok             # noqa: E402


# ---------------------------------------------------------------------------
#  the builder this task replaces, kept verbatim (was hornflow/fold/paths.py)
# ---------------------------------------------------------------------------
def _legacy_arc(p0, d, radius, theta, n, sign=1.0):
    d = np.asarray(d, float)
    d = d / np.linalg.norm(d)
    left = np.array([-d[1], d[0]]) * sign
    center = np.asarray(p0, float) + radius * left
    v0 = np.asarray(p0, float) - center
    ts = np.linspace(0.0, theta, max(2, n))
    pts = []
    c, s = np.cos(ts), np.sin(ts) * sign
    for ci, si in zip(c, s):
        rot = np.array([[ci, -si], [si, ci]])
        pts.append(center + rot @ v0)
    pts = np.array(pts)
    rot_end = np.array([[np.cos(theta), -np.sin(theta) * sign],
                        [np.sin(theta) * sign, np.cos(theta)]])
    return pts, pts[-1], rot_end @ d


def _legacy_polyline_len(pts) -> float:
    pts = np.asarray(pts, float)
    return float(np.sum(np.linalg.norm(np.diff(pts, axis=0), axis=1)))


def _legacy_fold(L: float, R: float, theta: float, leg1_frac: float = 0.5,
                 n: int = 120, n_arc: int = 40):
    d0 = np.array([0.0, 1.0])
    arc0, _, _ = _legacy_arc(np.array([0.0, 0.0]), d0, R, theta, n_arc)
    rem = L - _legacy_polyline_len(arc0)
    a1 = leg1_frac * rem
    a2 = rem - a1
    pts = [np.array([0.0, 0.0]), np.array([0.0, a1])]
    arc_pts, p, d = _legacy_arc(np.array([0.0, a1]), d0, R, theta, n_arc)
    pts.extend(arc_pts[1:])
    pts.append(p + d * a2)
    return np.array(pts)


def _legacy_to3d(pts2d) -> np.ndarray:
    pts2d = np.asarray(pts2d, float)
    return np.column_stack([pts2d[:, 0], np.zeros(len(pts2d)), pts2d[:, 1]])


# ---------------------------------------------------------------------------
#  the specification
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("radius,angle", [
    (0.10, 45.0), (0.33, 90.0), (0.20, 180.0), (0.50, -90.0), (0.05, 270.0),
])
def test_the_centreline_length_is_exact_for_any_radius_and_angle(radius, angle):
    """The last leg absorbs the sampled arc's shortfall, so the length is exact."""
    spec = PathSpec([Leg(0.0), Arc(radius, angle), Leg(0.0)])
    centreline = spec.to_centreline(1.5)
    assert centreline.length == pytest.approx(1.5, abs=1e-12)
    assert len(centreline.points) >= 3


def test_the_u_fold_preset_matches_the_generator_it_replaces():
    """Stations to 1e-9: the JBL U fold's own geometry, not a rebuilt guess."""
    legacy = _legacy_to3d(_legacy_fold(1.5, 0.33, np.pi))
    centreline = PathSpec.u_fold(1.5, 0.33).to_centreline(1.5)
    assert centreline.points.shape == legacy.shape
    assert np.allclose(centreline.points, legacy, rtol=0.0, atol=1e-9)


def test_the_j_fold_preset_matches_the_generator_it_replaces():
    legacy = _legacy_to3d(_legacy_fold(1.5, 0.40, np.pi / 2.0))
    centreline = PathSpec.j_fold(1.5, 0.40).to_centreline(1.5)
    assert np.allclose(centreline.points, legacy, rtol=0.0, atol=1e-9)


def test_the_straight_preset_keeps_the_straight_stations():
    centreline = PathSpec.straight(1.5).to_centreline(1.5, stations=80)
    assert centreline.points.shape == (80, 3)
    assert np.allclose(centreline.points[:, 0], 0.0)
    assert np.allclose(centreline.points[:, 2], np.linspace(0.0, 1.5, 80))


def test_a_depth_budget_rejects_a_path_whose_box_is_deeper():
    """D6: the budget is the outside depth of the finished horn, and both numbers
    are named."""
    spec = PathSpec.u_fold(1.5, 0.33)
    depth_mm = float(np.ptp(spec.to_centreline(1.5).points[:, 2])) * 1e3
    assert depth_mm > 100.0

    messages = bounds_ok(spec, {"max_outside_depth_mm": depth_mm * 0.5}, 1.5)

    assert len(messages) == 1, messages
    assert f"{depth_mm:.0f} mm" in messages[0]
    assert f"{depth_mm * 0.5:g} mm" in messages[0]
    assert bounds_ok(spec, {"max_outside_depth_mm": depth_mm * 2.0}, 1.5) == []


def test_a_bend_below_the_min_radius_names_both_numbers():
    spec = PathSpec.u_fold(1.5, 0.10)
    messages = bounds_ok(spec, {"min_bend_radius_m": 0.25})
    assert messages
    assert "0.1" in messages[0] and "0.25" in messages[0]


def test_a_spec_survives_a_dict_round_trip():
    """The mapping carries the path: the brief and the API read the same thing.

    1e-8 m is one ten-millionth of a millimetre: the mapping rounds its numbers to
    nine decimals, which is finer than any duct is built.
    """
    spec = PathSpec.u_fold(1.5, 0.33, plane_deg=15.0)
    again = PathSpec.from_dict(spec.to_dict())
    assert (again.to_centreline(1.5).points
            == pytest.approx(spec.to_centreline(1.5).points, abs=1e-8))


def test_an_unknown_part_or_key_is_refused():
    with pytest.raises(ValueError):
        PathSpec.from_dict({"parts": [{"radius_m": 0.1}]})
    with pytest.raises(ValueError):
        PathSpec.from_dict({"parts": [{"leg_m": 0.1, "bend_m": 0.2}]})
    with pytest.raises(ValueError):
        PathSpec.from_dict({"parts": [{"leg_m": 0.1}], "extra": 1})


def test_a_bend_that_cannot_fit_is_refused_rather_than_shortened():
    with pytest.raises(ValueError):
        PathSpec.u_fold(0.5, 0.33)
