"""The playing pose: mouth axis horizontal, fold plane vertical, resting on its foot.

The Phase 3 review found the floor, the polars and the field map assuming the U
fold's drawing.  These tests pin the pose for all three folds, and they fail on
the old code: the J's mouth fired along ``-x`` (a vertical mouth) and the
straight fold's vertical polar's "up" was ``-x`` (into the floor).

The 2-monopole image oracle (`test_bempp_adapter.py`) is the physics regression
for the same change; it is not repeated here because it does not depend on a
fold's pose.

Run:  python3 -m pytest tests/test_orientation.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import config, fold                                      # noqa: E402
from hornflow.architecture.front_loaded import build_master            # noqa: E402
from hornflow.domain import orientation                                # noqa: E402
from hornflow.manufacturing.meshbuild import exterior_body_mesh        # noqa: E402
from hornflow.physics import field_map                                 # noqa: E402

EXAMPLE = ROOT / "params" / "horn_jbl_1200b.yaml"
LIMITS = {"wall_mm": 18.0, "min_bend_radius_m": 0.0}
FAMILIES = ("straight", "j_fold", "u_fold")


def _folds():
    params = config.load(EXAMPLE)
    _, master = build_master(params, "folded_horn")
    return {
        "straight": fold.StraightFold().generate(master, LIMITS)[0],
        "j_fold": fold.JFold().generate(master, LIMITS)[0],
        "u_fold": fold.UFold().generate(master, LIMITS)[0],
    }


@pytest.mark.parametrize("family", FAMILIES)
def test_the_mouth_axis_is_horizontal_and_the_fold_plane_vertical(family):
    """The floor (normal x) is parallel to the mouth axis for all three folds."""
    posed = orientation.playing_candidate(_folds()[family])
    axis = np.asarray(posed.centreline.tangents[-1], dtype=float)
    axis = axis / np.linalg.norm(axis)
    assert abs(float(axis[orientation.GROUND_AXIS])) < 1e-9, (family, axis)
    normal = orientation.fold_plane_normal(posed)
    assert abs(float(normal[orientation.GROUND_AXIS])) < 1e-9, (family, normal)
    # the fold's own vertical is the world's vertical after the pose, which is
    # what makes the plane vertical (a straight fold's path itself is level)
    up = orientation.fold_up(posed)
    assert abs(float(up[orientation.GROUND_AXIS])) == pytest.approx(1.0, abs=1e-9)
    heights = np.asarray(posed.centreline.points, dtype=float)[:, orientation.GROUND_AXIS]
    if family != "straight":
        assert float(np.ptp(heights)) > 0.0


@pytest.mark.parametrize("family", FAMILIES)
def test_the_polars_up_points_away_from_the_floor(family):
    """`_frame`'s up is the vertical polar's "up": it leaves the floor, not enters it."""
    candidate = _folds()[family]
    floor = field_map.ground_height(candidate)
    centre, _axis, _width, up = field_map._frame(candidate)
    assert float(up[orientation.GROUND_AXIS]) > 0.0, (family, up)
    assert float(centre[orientation.GROUND_AXIS]) > floor
    grid = field_map.mouth_points(candidate, (5, 5))
    vertical = (grid - centre) @ up
    top = float(grid[int(np.argmax(vertical))][orientation.GROUND_AXIS])
    bottom = float(grid[int(np.argmin(vertical))][orientation.GROUND_AXIS])
    assert top > bottom


@pytest.mark.parametrize("family", FAMILIES)
def test_the_horn_rests_on_its_lowest_point(family):
    """The floor is the horizontal plane through the body's lowest node."""
    candidate = _folds()[family]
    posed = orientation.playing_candidate(candidate)
    body = exterior_body_mesh(posed, acoustic_wall_mm=80.0, k=4, stride=2)
    lowest = float(np.asarray(body.nodes, dtype=float)[:, orientation.GROUND_AXIS].min())
    assert field_map.ground_height(candidate) == pytest.approx(lowest, abs=1e-9)
    # and the mouth is above that floor, not under it
    mouth = np.asarray(posed.centreline.points[-1], dtype=float)
    assert float(mouth[orientation.GROUND_AXIS]) > lowest


def test_the_j_fold_ends_with_its_mouth_above_the_throat():
    """The review's J fold fired downwards; the pose turns the mouth end up."""
    posed = orientation.playing_candidate(_folds()["j_fold"])
    points = np.asarray(posed.centreline.points, dtype=float)
    assert float(points[-1][orientation.GROUND_AXIS]) > float(
        points[0][orientation.GROUND_AXIS])


@pytest.mark.parametrize("family", FAMILIES)
def test_posing_is_idempotent(family):
    """Every reader may pose what it was handed, whoever posed it first."""
    posed = orientation.playing_candidate(_folds()[family])
    again = orientation.playing_candidate(posed)
    assert np.allclose(orientation.playing_rotation(posed), np.eye(3), atol=1e-9)
    assert np.allclose(np.asarray(again.centreline.points, dtype=float),
                       np.asarray(posed.centreline.points, dtype=float), atol=1e-9)


def test_the_rotation_is_a_rotation():
    for candidate in _folds().values():
        rotation = orientation.playing_rotation(candidate)
        assert np.allclose(rotation @ rotation.T, np.eye(3), atol=1e-9)
        assert float(np.linalg.det(rotation)) == pytest.approx(1.0)


def test_the_brief_may_name_the_folds_own_up_axis():
    """`placement.up_axis` overrides the derived one, and is validated."""
    candidate = _folds()["j_fold"]
    assert not np.allclose(orientation.playing_rotation(candidate),
                           orientation.playing_rotation(candidate, "y"))
    assert orientation.fold_up_axis("") is None
    assert orientation.fold_up_axis(None) is None
    assert orientation.fold_up_axis("Z") == 2
    with pytest.raises(ValueError):
        orientation.fold_up_axis("vertical")
    # an axis along the mouth cannot be the vertical one, and says so
    with pytest.raises(ValueError):
        orientation.playing_rotation(_folds()["straight"], "z")


def test_the_pose_record_names_where_it_came_from():
    candidate = _folds()["straight"]
    record = orientation.pose_record(candidate)
    assert record["up_axis"] == "x"
    assert record["mouth_axis_horizontal"] is True
    assert "D10 assumption" in record["source"]
    assert orientation.pose_record(candidate, "y")["source"].endswith("up_axis y")


def test_the_briefs_up_axis_is_read_from_the_frozen_values_or_the_limits():
    def params(brief):
        return SimpleNamespace(raw={"brief": brief})

    assert orientation.up_axis_for(params({})) is None
    assert orientation.up_axis_for(params({"values": {"placement.up_axis": "y"}})) == 1
    assert orientation.up_axis_for(params({"limits": {"up_axis": "z"}})) == 2
    with pytest.raises(ValueError):
        orientation.up_axis_for(params({"values": {"placement.up_axis": "sideways"}}))
