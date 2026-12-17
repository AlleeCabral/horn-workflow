"""The 3.11 sound at the event: the map above, the line, the floor, the figures.

Run:  python3 -m pytest tests/test_event.py -q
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
from hornflow.app import view as V                                      # noqa: E402
from hornflow.architecture.front_loaded import build_master             # noqa: E402
from hornflow.physics import field_map                                   # noqa: E402
from hornflow.physics import oracles                                     # noqa: E402
from hornflow.physics.solvers import registry                            # noqa: E402

EXAMPLE = ROOT / "params" / "horn_jbl_1200b.yaml"
FIXED_NOW = "2026-10-03T00:00:00+00:00"
LIMITS = {"f_passband_max": 200.0, "wall_mm": 18.0, "min_bend_radius_m": 0.0}


def _candidate():
    params = config.load(EXAMPLE)
    _, master = build_master(params, "folded_horn")
    return params, master, fold.StraightFold().generate(master, LIMITS)[0]


def test_the_map_and_the_line_sit_at_ear_height():
    params, _master, candidate = _candidate()
    ear = field_map.ground_height(candidate) + field_map.EAR_HEIGHT_M
    grid = field_map.map_points(candidate)
    line = field_map.distance_points(candidate)
    assert grid.shape == (13 * 17, 3)
    assert np.allclose(grid[:, 0], ear) and np.allclose(line[:, 0], ear)
    # the line runs 1 to 40 m ahead of the mouth
    centre, axis, _w, _u = field_map._frame(candidate)
    ahead = (line - centre) @ axis
    assert float(ahead.min()) == pytest.approx(1.0, abs=1e-9)
    assert float(ahead.max()) == pytest.approx(40.0, abs=1e-9)
    assert ear > float(field_map.ground_height(candidate))


def test_the_floor_size_comes_from_the_brief_with_a_default():
    assert field_map.dance_floor(SimpleNamespace(raw={})) == (10.0, 8.0)
    brief = SimpleNamespace(raw={"brief": {"dance_floor_m": [12.0, 6.0]}})
    assert field_map.dance_floor(brief) == (12.0, 6.0)


def test_the_floor_size_is_a_strict_pair_or_the_default():
    """Strings and negatives are not a size: the model falls back, never coerces."""
    for bad in ({"dance_floor_m": ["12", "6"]}, {"dance_floor_m": [12.0, -6.0]},
                {"dance_floor_m": "10x8"}, {"dance_floor_m": [12.0]},
                {"dance_floor_m": [12.0, 6.0, 2.0]}, {"dance_floor_m": None}):
        params = SimpleNamespace(raw={"brief": dict(bad)})
        assert field_map.dance_floor(params) == field_map.DANCE_FLOOR_M, bad


class _Run:
    def __init__(self, spl_db, frequencies=None):
        self.p_obs = np.array([[field_map.P_REF * 10.0 ** (v / 20.0) for v in spl_db]])
        self.frequency_hz = np.asarray(
            frequencies if frequencies is not None else [float(field_map.EVENT_FREQUENCY_HZ)],
            dtype=float)
        self.n_elements = 2848
        self.max_edge_over_lambda = 0.35
        self.mesh_sha256 = "0" * 64
        self.solver = "bempp-cl"


def _solve(spl_by_case):
    def fake(params, *, master=None, candidate=None, frequencies=None, ground=False,
             observation_points=None, **_kw):
        values = spl_by_case["ground" if ground else "free"]
        assert len(values) == len(observation_points)
        return _Run(values, frequencies), None

    return fake


def test_the_event_derives_cells_figures_and_the_floor(monkeypatch):
    """One row of loud cells, everything else quiet: the width and cells follow."""
    params, master, candidate = _candidate()
    grid_n = len(field_map.map_points(candidate))
    line_n = len(field_map.distance_points(candidate))
    width_n = len(field_map.width_points(candidate))
    points = grid_n + line_n + width_n
    quiet, loud = 100.0, 112.0
    ground = [quiet] * points
    free = [quiet - 2.0] * points
    rows, cols = field_map.MAP_SHAPE
    centre_col = cols // 2
    for col in range(centre_col - 2, centre_col + 3):
        for row in range(rows):
            ground[row * cols + col] = loud
    for i, d in enumerate(field_map.DISTANCES_M):
        ground[grid_n + i] = 100.0 + 10.0 * np.log10(1.0 / d)
        free[grid_n + i] = 100.0 + 10.0 * np.log10(1.0 / d) - 2.0
    row_start = grid_n + line_n
    for i in range(width_n):
        ground[row_start + i] = loud if abs(i - width_n // 2) <= 4 else quiet
    monkeypatch.setattr(registry, "solve",
                        _solve({"ground": ground, "free": free}))
    out = field_map.event(params, candidate, master=master)
    assert out["available"] is True and out["badge"] == oracles.badge()
    assert len(out["legend"]) == 5
    cells = out["map"]["cells"]
    assert len(cells) == rows and len(cells[0]) == cols
    assert cells[0][centre_col] == "heat-0"            # the loud column is the top stop
    assert cells[0][0] in ("heat-3", "heat-4")           # a quiet corner is a low stop
    floor = out["floor"]
    assert floor["col0"] < floor["col1"] and floor["row0"] < floor["row1"]
    assert floor["label"] == "dance floor 10 x 8 m"
    labels = [f["label"] for f in out["figures"]]
    assert labels[0].startswith("Level, standing on the ground, 10 m ahead")
    assert out["figures"][1]["value"].startswith("+")
    width = float(out["figures"][2]["value"].split()[0])
    assert width > 0.0
    assert len(out["distance"]["ground_db"]) == len(field_map.DISTANCES_M)


def test_the_width_is_interpolated_on_a_row_at_exactly_ten_metres(monkeypatch):
    """The 3 dB-down width comes from the two crossings on a 10 m row, not cells."""
    params, master, candidate = _candidate()
    floor = field_map.ground_height(candidate)
    grid = field_map.map_points(candidate, floor=floor)
    line = field_map.distance_points(candidate, floor=floor)
    row = field_map.width_points(candidate, floor=floor)
    points = np.vstack([grid, line, row])
    centre, axis, width_axis, _up = field_map._frame(candidate)
    assert np.allclose((row - centre) @ axis, field_map.MAP_FLOOR_FROM_M, atol=1e-9)
    across = (row - centre) @ width_axis
    ground = [100.0] * len(points)
    ground[len(grid) + len(line):] = 110.0 - 10.0 * np.abs(across) / 5.0
    free = [98.0] * len(points)
    monkeypatch.setattr(registry, "solve",
                        _solve({"ground": ground, "free": free}))
    out = field_map.event(params, candidate, master=master)
    # 110 dB at 0 m, 3 dB down at 1.5 m either side: 3.0 m wide
    assert out["figures"][2]["value"] == "3 m"
    assert out["width"]["row_m"] == field_map.MAP_FLOOR_FROM_M
    assert out["width"]["drop_db"] == field_map.WIDTH_DROP_DB
    assert out["width"]["limited_by"] == []


def test_a_width_wider_than_the_map_says_so(monkeypatch):
    """No crossing inside the map: the report names the edge, not a made-up span."""
    params, master, candidate = _candidate()
    grid = field_map.map_points(candidate)
    line = field_map.distance_points(candidate)
    row = field_map.width_points(candidate)
    points = np.vstack([grid, line, row])
    monkeypatch.setattr(registry, "solve",
                        _solve({"ground": [100.0] * len(points),
                                "free": [98.0] * len(points)}))
    out = field_map.event(params, candidate, master=master)
    assert out["figures"][2]["value"].startswith(">")
    assert set(out["width"]["limited_by"]) == {"left", "right"}


def test_every_event_level_names_its_conditions(monkeypatch):
    """Drive, ear height, frequency and placement on the figures, the key and the
    distance chart's y label (Phase 3 review, blocking 2)."""
    params, master, candidate = _candidate()
    points = (len(field_map.map_points(candidate))
              + len(field_map.distance_points(candidate))
              + len(field_map.width_points(candidate)))
    monkeypatch.setattr(registry, "solve",
                        _solve({"ground": [100.0] * points,
                                "free": [98.0] * points}))
    out = field_map.event(params, candidate, master=master)
    assert out["drive_v"] == pytest.approx(float(params.simulation.voltage))
    assert out["ear_height_m"] == pytest.approx(field_map.EAR_HEIGHT_M)
    assert f"{out['drive_v']:.2f} V drive" in out["conditions"]
    assert "ear height 1.6 m" in out["conditions"]
    assert "standing on the ground" in out["conditions"]
    assert "2.83 V" in out["key"] and "80 Hz" in out["key"]
    assert "2.83 V" in out["distance"]["y_label"]
    assert "ear height 1.6 m" in out["distance"]["y_label"]
    for figure in out["figures"]:
        assert "2.83 V" in figure["label"], figure
        assert "ear height 1.6 m" in figure["label"], figure
        assert "10 m ahead" in figure["label"], figure
    assert out["pose"]["mouth_axis_horizontal"] is True


def test_the_event_view_carries_the_map_the_curves_and_the_figures():
    state = {"validation": {"event": {
        "available": True, "badge": "3-D BEM, not validated", "frequency_hz": 80.0,
        "shape": [2, 2], "extent_m": [40.0, 30.0],
        "legend": [{"db": 110.0, "label": "110+ dB", "class": "heat-0"}],
        "map": {"cells": [["heat-0", "heat-4"], ["heat-2", "heat-3"]]},
        "floor": {"row0": 0, "row1": 1, "col0": 0, "col1": 1,
                  "label": "dance floor 10 x 8 m"},
        "distance": {"distances_m": [1.0, 10.0], "ground_db": [120.0, 100.0],
                     "free_db": [118.0, 98.0], "min_db": 98.0, "max_db": 120.0,
                     "x_label": "m ahead of the mouth",
                     "y_label": "dB SPL at 2.83 V, ear height 1.6 m"},
        "drive_v": 2.83, "ear_height_m": 1.6,
        "conditions": "standing on the ground, ear height 1.6 m, 2.83 V drive",
        "key": "dB SPL at 2.83 V, ear height 1.6 m, 80 Hz",
        "figures": [{"label": "Level, standing on the ground, 10 m ahead",
                     "value": "100 dB"}],
        "n_elements": 2848, "max_edge_over_lambda": 0.35}}}
    state["validation"]["design"] = {"geometry_sha256": "geometry"}
    state["validation"]["three_d"] = {"geometry_sha256": "geometry"}
    block = V.build_view(state, now=FIXED_NOW)["event"]
    assert block["available"] is True
    assert block["label"] == ("From above, ear height 1.6 m, 80 Hz, 2.83 V, "
                              "standing on the ground")
    assert block["badge"] == "3-D BEM, not validated"
    assert block["map"]["cells"][0][0] == "heat-0"
    assert block["distance"]["x"] == [1.0, 10.0]
    assert [s["label"] for s in block["distance"]["series"]] == ["on the ground",
                                                                 "free-standing"]
    assert block["distance"]["y_label"] == "dB SPL at 2.83 V, ear height 1.6 m"
    assert block["conditions"] == ("standing on the ground, ear height 1.6 m, "
                                   "2.83 V drive")
    assert block["key"].startswith("dB SPL at 2.83 V")
    assert block["figures"][0]["value"] == "100 dB"
    assert block["polar"] is None          # no 3.10 field in this state


def test_no_event_block_without_an_event_run():
    block = V.build_view({}, now=FIXED_NOW)["event"]
    assert block["available"] is False and block["figures"] == []
