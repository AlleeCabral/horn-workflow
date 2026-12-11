"""The test lap card on Build: the joint measured before the horn (HORN-245).

Run:  python3 -m pytest tests/test_test_lap.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from hornflow import config                                              # noqa: E402
from hornflow.manufacturing import joints                                # noqa: E402

PARAMS = ROOT / "params" / "horn_jbl_1200b.yaml"


@pytest.fixture(scope="module")
def params():
    return config.load(PARAMS)


@pytest.fixture(scope="module")
def lap(params):
    return joints.test_lap_block(params)


def test_the_lap_is_two_150_mm_tile_ends_and_their_parts(lap):
    assert lap["tile_mm"] == 150.0
    names = [part["name"] for part in lap["parts"]]
    assert names == ["tile end", "stiff bar", "foam strip", "caul", "strap"]
    assert lap["pieces"] == 6 and lap["lap_mm"] == 40.0


def test_the_pull_is_the_worst_joints_pressure_on_the_laps_own_seal_area(lap):
    """One strap closes 4 x 150 mm of lap: the peak pressure times that area."""
    joint = lap["worst_joint"]
    area = 4.0 * lap["tile_mm"] * 1e-3 * lap["lap_mm"] * 1e-3
    assert lap["strap_n"] == pytest.approx(joint["peak_pa"] * area, abs=0.2)
    assert joint["x_m"] >= 0.29
    assert "V rms" in lap["drive"]


def test_the_foam_closes_into_the_squeeze_range_and_the_bore_steps(lap):
    assert lap["foam_mm"] == 3.0
    assert 2.0 < lap["squeezed_min_mm"] < lap["squeezed_max_mm"] < 3.0
    assert lap["step_mm"] == pytest.approx(11.1, abs=0.05)
    assert f"{lap['squeezed_min_mm']:.2f}" in lap["steps"][4]


def test_every_part_carries_its_size_count_and_how_it_is_made(lap):
    for part in lap["parts"]:
        assert part["count"] >= 1
        assert len(part["size_mm"]) == 3
        assert all(size > 0 for size in part["size_mm"])
        assert part["made"] in ("cut", "bought")
        assert part["material"]


def test_the_card_says_the_lap_has_no_printed_part(lap):
    assert lap["evidence"] == "ANALYTICAL_ESTIMATE"
    assert "STL" in lap["stl_note"] and "printed parts" in lap["stl_note"]
    assert "HORN-" not in lap["stl_note"]
    assert len(lap["notes"]) == 2
    assert lap["title"] == "Test lap: build this first"
    assert len(lap["steps"]) == 5
    assert "150 mm lap" in lap["purpose"]
    assert lap["csv"]["href"] == "/portable/test_lap_parts.csv"


def test_the_step_counts_the_pieces_it_lists_and_the_pull_number_agrees(lap):
    parts = lap["parts"]
    total = sum(part["count"] for part in parts)
    assert lap["pieces"] == total == 6
    assert lap["parts_summary"].startswith("6 pieces: ")

    first = lap["steps"][0]
    assert first.startswith("Cut the 6 parts: ")
    for word in ("2 tile ends", "1 stiff bar", "1 foam strip", "1 caul", "1 strap"):
        assert word in first, first
    assert lap["strap_text"] in lap["steps"][3]


def test_a_pull_that_cannot_be_taken_keeps_the_laps_parts(params, monkeypatch):
    """A run whose band the simulation does not cover keeps the lap's parts."""
    from hornflow.manufacturing import joints as J

    def boom(*_args, **_kw):
        raise ValueError("the simulated range does not cover the passband")

    monkeypatch.setattr(J, "joint_report", boom)

    lap = joints.test_lap_block(params)

    assert lap["tile_mm"] == 150.0
    assert lap["strap_n"] is None
    assert lap["strap_text"] == "not taken"
    assert "was not taken" in lap["steps"][3]
    assert lap["parts"]
    assert any("not taken" in note for note in lap["notes"])


def test_the_parts_csv_is_written_into_the_deliverables(tmp_path, params):
    from hornflow.architecture.front_loaded import build_master
    from hornflow.manufacturing.portable import report

    _design, master = build_master(params, "folded_horn")
    report.write_run_folder(tmp_path, params, master)

    rows = (tmp_path / "portable" / "test_lap_parts.csv").read_text(encoding="utf-8")
    assert rows.splitlines()[0] == "name,count,size_mm,made"
    assert "tile end,2," in rows and "stiff bar,1," in rows
    assert ",cut" in rows and ",bought" in rows
    assert not (tmp_path / "portable" / "test_corner").exists()


def _lap_view():
    """The Build view of the shipped example, with the test lap card in it."""
    import json

    from hornflow.app import view as V
    from hornflow.architecture.front_loaded import build_master
    from hornflow.manufacturing.portable import report

    params = config.load(PARAMS)
    _design, master = build_master(params, "folded_horn")
    state = json.loads((ROOT / "tests" / "fixtures" / "app_view" /
                        "jbl_state_trimmed.json").read_text(encoding="utf-8"))
    state["portable"] = report.portable_block(params, master)
    return V.build_view(state)


def test_build_shows_the_test_lap_card():
    """The Build tab draws the lap: every number with its unit, nothing clipped."""
    from dom_support import dom as _dom, render as _render, skip_unless_available

    skip_unless_available()
    view = _lap_view()

    dom = _dom(_render(view), tab="build")

    assert 'data-test-lap="card"' in dom
    assert "Test lap: build this first" in dom
    assert 'data-test-lap="purpose"' in dom
    assert 'data-test-lap="steps"' in dom
    for label in ("Lap", "Bore step", "Strap pull", "Foam, from", "Foam closes to"):
        assert label in dom, label
    # the card is a Make card, above any heading of its own (mockup 10, round 3)
    assert dom.find(">Make<") < dom.find('data-test-lap="card"')
    assert "Test corner" not in dom
    # the parts are drawn to one scale, each with its size on it
    assert "corner-part" in dom
    assert 'data-corner-scale="true"' in dom
    assert "150 mm" in dom and "40 mm" in dom
    for part in ("tile end", "stiff bar", "foam strip", "caul", "strap"):
        assert 'data-corner-part="%s"' % part in dom, part
    assert "test_lap_parts.csv" in dom
    assert "written into the run" in dom or "is in this run" in dom
    assert 'data-test-lap="badge"' in dom
    assert ">estimate<" in dom


_LAP_WIDTH_PROBE = """(function () {
  var row = document.querySelector('.corner-parts');
  var svgs = row ? row.querySelectorAll('svg') : [];
  document.documentElement.setAttribute('data-lap-width',
    (row ? Math.round(row.getBoundingClientRect().width) : 0) + ';' + svgs.length);
}());"""


def test_the_lap_drawing_is_capped_so_the_labels_stay_small():
    """At 1920 the drawings keep the 900 px cap and draw one SVG per piece."""
    import re

    from dom_support import (dom as _dom, render_with as _render_with,
                             skip_unless_available)

    skip_unless_available()
    view = _lap_view()

    dom = _dom(_render_with(view, _LAP_WIDTH_PROBE, at_end=True), tab="build",
               width=1920)

    found = re.search(r'data-lap-width="(\d+);(\d+)"', dom)
    assert found is not None, "the lap drawing was not measured"
    width, count = int(found.group(1)), int(found.group(2))
    assert count == 6, count          # two tile ends and the four single parts
    assert 0 < width <= 900, width
