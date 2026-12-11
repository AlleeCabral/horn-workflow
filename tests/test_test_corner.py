"""The test corner card on Build: the joint measured before the horn (HORN-234).

Run:  python3 -m pytest tests/test_test_corner.py -q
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
def corner(params):
    return joints.test_corner_block(params)


def test_the_corner_is_the_150_mm_printed_corner_with_one_latch(corner):
    assert corner["leg_mm"] == 150.0
    assert corner["rail_mm"] == 150.0
    assert corner["segments"] >= 1
    assert corner["latches"] >= 1
    assert corner["load_per_latch_n"] > 0.0


def test_the_load_comes_from_the_joint_pressure_of_horn_163(corner):
    """The peak pressure times the tile a latch holds, over the latches on it."""
    joint = corner["worst_joint"]
    expected = joint["peak_pa"] * corner["tile_area_m2"] / corner["latches_per_tile"]
    per_latch = round(expected / corner["latches"], 1)
    assert corner["load_per_latch_n"] == pytest.approx(per_latch, abs=0.2)
    assert joint["x_m"] >= 0.29
    assert "V rms" in corner["drive"]


def test_the_corner_names_the_gap_the_squeeze_and_the_spare_travel(corner):
    assert corner["cord_mm"] > 0
    assert 0.0 < corner["groove_depth_mm"] < corner["cord_mm"] + 1.0
    assert corner["groove_width_mm"] > corner["cord_mm"]
    assert corner["gap_mm"] > 0.0
    assert corner["squeeze_mm"] > 0.0
    assert corner["spare_mm"] >= 0.0


def test_every_part_in_the_list_carries_its_size_count_and_fits_flag(corner):
    names = [part["name"] for part in corner["parts"]]
    assert names == ["wall", "rail", "latch"]
    for part in corner["parts"]:
        assert part["count"] >= 1
        assert len(part["size_mm"]) == 3
        assert all(size > 0 for size in part["size_mm"])
        assert part["fits"] is True


def test_the_card_says_where_the_stl_files_are(corner):
    """Re-baselined by HORN-235: the files exist now, so the card says where."""
    assert corner["evidence"] == "ANALYTICAL_ESTIMATE"
    assert "STL" in corner["stl_note"] and "run" in corner["stl_note"]
    assert "HORN-" not in corner["stl_note"]
    assert len(corner["notes"]) == 2
    assert corner["title"] == "Test corner: print this first"
    assert len(corner["steps"]) == 3
    assert "150 mm corner" in corner["purpose"]
    assert corner["csv"]["href"] == "/portable/test_corner_parts.csv"


def test_the_step_counts_the_pieces_it_lists_and_the_latch_number_agrees(corner):
    """The step, the facts and the table print one number each (round 3).

    The step used to say "the three parts" above a list of four, and to round the
    latch pull to a whole newton while the facts printed one decimal.
    """
    parts = corner["parts"]
    total = sum(part["count"] for part in parts)
    assert corner["pieces"] == total == 4
    assert corner["parts_summary"].startswith("4 pieces: ")

    first = corner["steps"][0]
    assert first.startswith("Print the 4 pieces: ")
    for part in parts:
        assert f"{part['count']} " in first, part
    for word in ("2 walls", "1 rail bar", "1 latch"):
        assert word in first, first

    latch = f"{corner['load_per_latch_n']:.1f} N"
    assert corner["latch_text"] == latch
    assert latch in corner["steps"][1], corner["steps"][1]


def test_a_load_that_cannot_be_taken_keeps_the_corner(params, monkeypatch):
    """A run whose band the simulation does not cover keeps the corner's sizes."""
    from hornflow.manufacturing import joints as J

    def boom(*_args, **_kw):
        raise ValueError("the simulated range does not cover the passband")

    monkeypatch.setattr(J, "joint_report", boom)

    corner = joints.test_corner_block(params)

    assert corner["leg_mm"] == 150.0
    assert corner["load_per_latch_n"] is None
    assert corner["latch_text"] == "not taken"
    assert "was not taken" in corner["steps"][1]
    assert corner["parts"]
    assert any("not taken" in note for note in corner["notes"])


def test_the_parts_csv_is_written_into_the_deliverables(tmp_path, params):
    from hornflow.architecture.front_loaded import build_master
    from hornflow.manufacturing.portable import report

    _design, master = build_master(params, "folded_horn")
    report.write_run_folder(tmp_path, params, master)

    rows = (tmp_path / "portable" / "test_corner_parts.csv").read_text(encoding="utf-8")
    assert rows.splitlines()[0] == "name,count,size_mm,fits"
    assert "wall,2," in rows and "rail,1," in rows and "latch,1," in rows
    assert "yes" in rows and ",no" not in rows


def _corner_view():
    """The Build view of the shipped example, with the corner card in it."""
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


def test_build_shows_the_test_corner_card():
    """The Build tab draws the corner: every number with its unit, nothing clipped."""
    from dom_support import dom as _dom, render as _render, skip_unless_available

    skip_unless_available()
    view = _corner_view()

    dom = _dom(_render(view), tab="build")

    assert 'data-test-corner="card"' in dom
    assert "Test corner: print this first" in dom
    assert 'data-test-corner="purpose"' in dom
    assert 'data-test-corner="steps"' in dom
    for label in ("Cord", "Groove, depth by width", "Latch pull",
                  "Gap the cord closes", "Cord squeeze", "Travel left"):
        assert label in dom, label
    # the card is a Make card, above any heading of its own (mockup 10, round 3)
    assert dom.find(">Make<") < dom.find('data-test-corner="card"')
    assert "Test the joint" not in dom
    # the parts are drawn to one scale, each with its size on it
    assert "corner-part" in dom
    assert 'data-corner-scale="true"' in dom
    assert "150 mm" in dom and "40 mm" in dom
    for part in ("wall", "rail", "latch"):
        assert 'data-corner-part="%s"' % part in dom, part
    assert "test_corner_parts.csv" in dom
    assert "written into the run" in dom
    # The badge a person reads is the word, not the stored label (the view data
    # still carries the label; only the screen text is held to plain words).
    assert 'data-test-corner="badge"' in dom
    assert ">estimate<" in dom


_CORNER_WIDTH_PROBE = """(function () {
  var row = document.querySelector('.corner-parts');
  var svgs = row ? row.querySelectorAll('svg') : [];
  document.documentElement.setAttribute('data-corner-width',
    (row ? Math.round(row.getBoundingClientRect().width) : 0) + ';' + svgs.length);
}());"""


def test_the_corner_drawing_is_capped_so_the_labels_stay_small():
    """At 1920 the drawings keep the 900 px cap and draw one SVG per piece."""
    import re

    from dom_support import (dom as _dom, render_with as _render_with,
                             skip_unless_available)

    skip_unless_available()
    view = _corner_view()

    dom = _dom(_render_with(view, _CORNER_WIDTH_PROBE, at_end=True), tab="build",
               width=1920)

    found = re.search(r'data-corner-width="(\d+);(\d+)"', dom)
    assert found is not None, "the corner drawing was not measured"
    width, count = int(found.group(1)), int(found.group(2))
    assert count == 4, count          # two walls, one rail bar, one latch
    assert 0 < width <= 900, width

