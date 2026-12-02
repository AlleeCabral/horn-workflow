"""The 3.10 field map: the mouth grid, the two arcs, the GLB colours and the key.

Run:  python3 -m pytest tests/test_field_map.py -q
"""

from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import config, fold, mesh                                     # noqa: E402
from hornflow.app import view as V                                          # noqa: E402
from hornflow.architecture.front_loaded import build_master                # noqa: E402
from hornflow.physics import field_map                                      # noqa: E402
from hornflow.viz import export as viz_export                               # noqa: E402

EXAMPLE = ROOT / "params" / "horn_jbl_1200b.yaml"
FIXED_NOW = "2026-10-03T00:00:00+00:00"
LIMITS = {"f_passband_max": 200.0, "wall_mm": 18.0, "min_bend_radius_m": 0.0}


def _candidate():
    params = config.load(EXAMPLE)
    _, master = build_master(params, "folded_horn")
    return params, master, fold.StraightFold().generate(master, LIMITS)[0]


def test_the_mouth_grid_sits_inside_the_mouth_plane():
    """Every grid point is on the mouth plane and inside the aperture."""
    _params, _master, candidate = _candidate()
    points = field_map.mouth_points(candidate, (5, 7))
    centre, axis, width, up = field_map._frame(candidate)
    assert points.shape == (35, 3)
    off_plane = np.abs((points - centre) @ axis)
    assert float(off_plane.max()) < 1e-9
    sec = candidate.sections[-1]
    u = np.abs((points - centre) @ width)
    v = np.abs((points - centre) @ up)
    assert float(u.max()) <= 0.5 * float(sec.width) + 1e-9
    assert float(v.max()) <= 0.5 * float(sec.height) + 1e-9


def test_the_two_arcs_sit_at_the_model_radius():
    _params, _master, candidate = _candidate()
    centre, _axis, _width, _up = field_map._frame(candidate)
    for plane in ("horizontal", "vertical"):
        points = field_map.arc_points(candidate, radius=3.0, n=12, plane=plane)
        radii = np.linalg.norm(points - centre, axis=1)
        assert np.allclose(radii, 3.0, atol=1e-9)
    assert len(field_map.angles_deg(37)) == 37


def test_the_legend_is_the_models_own_scale():
    """Five stops from the model's maximum down to its minimum, with labels."""
    state = {"validation": {"field": {
        "available": True, "case": "ground", "badge": "3-D BEM, not validated",
        "frequencies_hz": [63.0, 120.0, 200.0], "frequency_hz": 120.0, "radius_m": 3.0,
        "angles_deg": [0.0, 90.0, 180.0, 270.0],
        "mouth": {"shape": [2, 2], "spl_db": [[100.0, 101.0, 102.0, 103.0]] * 3,
                  "min_db": 100.0, "max_db": 110.0},
        "horizontal": [[100.0, 103.0, 101.0, 99.0]] * 3,
        "vertical": [[101.0, 104.0, 102.0, 98.0]] * 3,
        "n_elements": 2848, "max_edge_over_lambda": 0.35}}}
    block = V.build_view(state, now=FIXED_NOW)["field"]
    assert block["available"] is True
    assert block["badge"] == "3-D BEM, not validated"
    assert [s["class"] for s in block["legend"]] == ["heat-0", "heat-1", "heat-2",
                                                     "heat-3", "heat-4"]
    assert block["legend"][0]["label"] == "110+ dB"
    assert block["legend"][-1]["db"] == pytest.approx(100.0)
    assert block["polar"]["min_db"] == pytest.approx(98.0)
    assert block["polar"]["max_db"] == pytest.approx(104.0)
    assert block["polar"]["legend"] == "63 Hz to 200 Hz, 3 curves"
    assert len(block["polar"]["horizontal"]["series"]) == 3


def test_no_field_block_without_a_solved_field():
    block = V.build_view({}, now=FIXED_NOW)["field"]
    assert block["available"] is False and block["legend"] == []


def _glb_json(path: Path) -> dict:
    data = path.read_bytes()
    _magic, _version, _total = struct.unpack("<III", data[:12])
    length, _kind = struct.unpack("<II", data[12:20])
    return json.loads(data[20:20 + length].decode("utf-8"))


def test_the_mouth_plane_is_coloured_per_vertex_in_the_glb(tmp_path):
    """COLOR_0 on the field part, one RGBA per grid point, and nothing else moved."""
    _params, _master, candidate = _candidate()
    field = {"available": True, "frequencies_hz": [120.0], "frequency_hz": 120.0,
             "radius_m": 3.0,
             "mouth": {"shape": [3, 4],
                       "spl_db": [[100.0, 101.0, 102.0, 103.0,
                                   100.5, 101.5, 102.5, 103.5,
                                   100.2, 101.2, 102.2, 103.2]]}}
    parts = viz_export.build_scene_parts(candidate, field)
    names = [p["name"] for p in parts]
    assert names[-1] == "mouth_field"
    coloured = parts[-1]
    assert np.asarray(coloured["colors"]).shape == (12, 4)
    path = tmp_path / "scene.glb"
    from hornflow.viz import gltf
    gltf.write_glb(parts, path)
    doc = _glb_json(path)
    field_mesh = next(m for m in doc["meshes"] if m["name"] == "mouth_field")
    accessor = doc["accessors"][field_mesh["primitives"][0]["attributes"]["COLOR_0"]]
    assert accessor["type"] == "VEC4" and accessor["count"] == 12
    # every other part keeps its single base colour and no COLOR_0
    for m in doc["meshes"]:
        if m["name"] != "mouth_field":
            assert "COLOR_0" not in m["primitives"][0]["attributes"]


def test_the_field_part_needs_a_solved_grid():
    _params, _master, candidate = _candidate()
    assert viz_export.field_part(candidate, None) is None
    assert viz_export.field_part(candidate, {"available": False}) is None
