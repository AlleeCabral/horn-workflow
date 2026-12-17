"""Portable exports, the piece list and the Results section (D14, Task 4).

Run:  python3 -m pytest tests/test_portable_report.py -q
"""

from __future__ import annotations

import dataclasses
import json
import re
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from hornflow import build, config                                            # noqa: E402
from hornflow.app import view as V                                            # noqa: E402
from hornflow.architecture.front_loaded import build_master                   # noqa: E402
from hornflow.manufacturing.portable import mouth_ground, report             # noqa: E402
from dom_support import (dom as _dom, render as _render,                    # noqa: E402
                         render_with as _render_with,
                         skip_unless_available as _skip_without_browser)

PARAMS = config.load(ROOT / "params" / "horn_jbl_1200b.yaml")
_, MASTER = build_master(PARAMS, "folded_horn")
FIXTURE = ROOT / "tests" / "fixtures" / "app_view" / "jbl_state_trimmed.json"
FIXED_NOW = "2026-10-03T00:00:00+00:00"


def test_dxf_parses_back_to_the_same_lines(tmp_path):
    points = np.array([[0.0, 0.0], [10.5, -2.25], [20.0, 0.0]])

    path = build.write_dxf([("cut", points)], tmp_path / "piece.dxf")

    rows = path.read_text(encoding="ascii").splitlines()
    segments = []
    for index, row in enumerate(rows):
        if row != "LINE":
            continue
        values = {}
        cursor = index + 1
        while cursor + 1 < len(rows) and rows[cursor] != "0":
            if rows[cursor] in ("10", "20", "11", "21"):
                values[rows[cursor]] = float(rows[cursor + 1])
            cursor += 2
        segments.append(((values["10"], values["20"]),
                         (values["11"], values["21"])))
    assert len(segments) == 2
    assert np.allclose([segments[0][0], segments[0][1], segments[1][1]], points)


def test_dxf_is_r12_with_lines_only(tmp_path):
    path = build.write_dxf(
        [("cut", np.array([[0.0, 0.0], [1.0, 2.0], [3.0, 0.0]]))],
        tmp_path / "piece.dxf")

    text = path.read_text(encoding="ascii")

    assert "AC1009" in text
    assert "9\n$INSUNITS\n70\n4\n" in text
    assert "LWPOLYLINE" not in text and "POLYLINE" not in text
    assert text.count("\nLINE\n") == 2


def _variant(base, name):
    return dataclasses.replace(base, portable=dataclasses.replace(
        base.portable, variant=name))


def test_piece_list_has_every_piece_once():
    flat = report.portable_block(_variant(PARAMS, "flat-sheets"), MASTER)
    ls = report.portable_block(_variant(PARAMS, "ls"), MASTER)

    assert [row["label"] for row in flat["pieces"]] == \
        ["top", "bottom", "left", "right"]
    assert [row["label"] for row in ls["pieces"]] == ["ne", "nw", "sw", "se"]
    for block in (flat, ls):
        names = [row["name"] for row in block["pieces"]]
        assert len(names) == len(set(names)) == 4


def test_every_part_carries_its_section_and_its_ring():
    """A part on the bench is placed by its section and its ring, or it is a guess.

    The cut pieces carried only a word ("ne", "top") and the printed rings only a
    count, so a builder holding one could not say where it goes (HORN-227).
    """
    block = report.portable_block(PARAMS, MASTER)
    build_block = block["build"]
    # the build's own parts: the configured mouth pieces and the printed rings.
    # cut_sheets carries both variants as alternatives, so it is not added here.
    parts = list(block["pieces"]) + list(build_block["side"]["rings"])
    assert len(parts) == 13

    names = [part["name"] for part in parts]
    assert len(names) == len(set(names)), sorted(names)
    for part in parts:
        assert isinstance(part["section"], int) and part["section"] >= 1, part
        assert isinstance(part["ring"], int) and part["ring"] >= 1, part
        assert part["name"].startswith("S%02d R%d " % (part["section"], part["ring"])), part
        assert part["label"], part
    for row in build_block["cut_sheets"]:
        for part in row["parts"]:
            assert part["name"].startswith(
                "S%02d R%d " % (part["section"], part["ring"])), part


def test_the_part_table_names_the_section_and_the_ring_of_every_row():
    """The Build tab's table gives a builder the two numbers, not only a count."""
    block = report.portable_block(PARAMS, MASTER)
    rows = block["build"]["parts"]

    assert rows, "the Build table has no part rows"
    for row in rows:
        assert row["section"] >= 1 and row["ring"] >= 1, row
        assert row["name"].startswith("S%02d R%d " % (row["section"], row["ring"])), row
    rings = [row for row in rows if row["section"] <= 9]
    mouth = [row for row in rows if row["section"] == 10]
    assert len(rings) == len(block["build"]["side"]["rings"]) == 9
    assert len(mouth) == len(block["pieces"]) == 4


def test_masses_say_ribs_not_included():
    block = report.portable_block(PARAMS, MASTER)

    assert block["pieces"]
    for row in block["pieces"]:
        assert row["note"] == "ribs not included"
        assert row["sheet_mass_kg"] == pytest.approx(
            row["area_m2"] * row["sheet_thickness_mm"] * 1e-3 * 1200.0,
            rel=1e-3)


def test_run_folder_writes_both_variants_and_the_csv(tmp_path):
    out = tmp_path / "deliverables"

    report.write_run_folder(out, PARAMS, MASTER)

    root = out / "portable"
    for variant in ("ls", "flat-sheets"):
        assert len(list((root / variant).glob("*.dxf"))) == 4
    assert len(list((root / "throat").glob("*.stl"))) == 9
    pieces = (root / "pieces.csv").read_text(encoding="utf-8")
    assert "ribs not included" in pieces
    assert len(pieces.splitlines()) == 9            # header + four pieces twice
    assert (root / "mouth_options.csv").is_file()


def test_build_tab_shows_the_skeleton_horn_by_section_and_ring(tmp_path):
    """The default Build is the skeleton horn, one row per part (HORN-222).

    Re-baselined from the portable section: the owner's 10 December decision made
    the printed throat plus plywood tiles the build, so the L rows leave the
    default view and the skeleton's own rows take their place.
    """
    _skip_without_browser()
    block = report.portable_block(PARAMS, MASTER)
    state = json.loads(FIXTURE.read_text(encoding="utf-8"))
    state["portable"] = block
    view = V.build_view(state, now=FIXED_NOW)

    dom = _dom(_render(view), tab="build")

    assert 'data-portable="section"' in dom
    assert 'data-skeleton="card"' in dom
    skeleton = block["skeleton"]
    for row in skeleton["parts"][:8]:
        assert 'data-part="%s"' % row["name"] in dom
    # the portable L rows left the default view
    assert 'data-parts="S10 R1 ne"' not in dom
    assert "corners sharp, area law identical to the master" not in dom
    assert "Historical 3-D mouth example" in dom
    assert mouth_ground.LABEL in dom
    assert 'data-mouth-3d="label"' in dom
    for row in skeleton["parts"]:
        assert row["section"] is not None and row["ring"] is not None


# ---------------------------------------------------------------------------
#  the Build card's mouth decision (T3a, HORN-184)
# ---------------------------------------------------------------------------
def _decision():
    _design, master = build_master(PARAMS, "folded_horn")
    return report.portable_block(PARAMS, master)["mouth_decision"]


def test_the_mouth_table_has_three_size_columns_and_a_label_on_every_value():
    decision = _decision()

    assert [c["area_m2"] for c in decision["columns"]] == [1.6, 1.2, 0.9]
    rows = {row["key"]: row for row in decision["rows"]}
    assert set(rows) == {"mouth", "flare", "loudness_1d", "ripple_1d"}
    for key in ("flare", "loudness_1d", "ripple_1d"):
        for cell in rows[key]["cells"]:
            assert cell["label"] == "1-D model", (key, cell)
def test_mouth_decision_does_not_use_historical_curves_as_current():
    decision = _decision()

    chart = decision["chart"]
    assert chart["f_hz"] == [60.0, 65.0, 80.0, 100.0, 150.0]
    assert len(chart["series"]) == 3
    assert all("1-D" in series["name"] for series in chart["series"])
    assert "five frequencies" in chart["label"]
    assert decision["has_three_d"] is False
    assert "not a result for this design" in decision["note"]


def test_mouth_chart_drops_a_sample_that_is_not_a_number():
    """A stored sample that is not a number omits its curve, never breaks the tab."""
    rows = [{"area_m2": 1.6, "width_m": 1.6, "height_m": 1.0, "flare_fc_hz": 62.0,
             "ground_mean_db_60_200": 100.0, "ground_ripple_db_60_200": 3.0,
             "ground_spl_db": {"60": "not a number", "65": 100.0, "80": 100.0,
                               "100": 100.0, "150": 100.0}}]

    decision = report.mouth_decision_from_rows(rows)

    assert decision["chart"] is None


def test_build_warns_if_ranked_manufacturing_fold_differs_from_viewer():
    state = json.loads(FIXTURE.read_text(encoding="utf-8"))
    state["portable"] = report.portable_block(PARAMS, MASTER)
    state.setdefault("validation", {}).update({
        "fold_id": "ranked", "design": {"fold_id": "displayed"}})
    view = V.build_view(state, now=FIXED_NOW)
    note = view["tables"]["portable"]["manufacturing_geometry_note"]
    assert "ranked fold" in note and "differs" in note
    state["validation"]["design"]["fold_id"] = "ranked"
    assert V.build_view(state, now=FIXED_NOW)["tables"]["portable"][
        "manufacturing_geometry_note"] is None


def test_the_build_tab_draws_the_mouth_card_with_labels_and_six_series(tmp_path):
    _skip_without_browser()
    block = report.portable_block(PARAMS, MASTER)
    state = json.loads(FIXTURE.read_text(encoding="utf-8"))
    state["portable"] = block
    view = V.build_view(state, now=FIXED_NOW)

    dom = _dom(_render(view), tab="build")

    # three size columns, each cell claiming its own size
    for area in ("1.6", "1.2", "0.9"):
        assert 'data-area="%s"' % area in dom, area
    assert dom.count(">1-D model<") >= 9               # three columns x three 1-D rows
    assert 'data-mouth-note="true"' in dom
    assert "not a result for this design" in dom
    assert "Historical 3-D mouth example" in dom
    assert "Use the selected size" in dom
    assert "nothing here is ranked or suggested" in dom


def _dxf_points(path):
    """Every vertex of an R12 LINE DXF, as (x, y) in mm."""
    lines = Path(path).read_text(encoding="ascii").splitlines()
    points = []
    for code, value in zip(lines[0::2], lines[1::2]):
        if code in ("10", "11"):
            points.append([float(value), None])
        elif code in ("20", "21") and points and points[-1][1] is None:
            points[-1][1] = float(value)
    return [p for p in points if p[1] is not None]


def test_each_dxf_outline_is_the_piece_the_csv_sells(tmp_path):
    """pieces.csv said an L is 910 x 1299 mm while its DXF read 910 x 800 (T3b).

    The two flats of one L are stacked in the file, so the drawing a cutter opens
    is the size the parts list names and the flats do not overlap.
    """
    out = tmp_path / "deliverables"
    report.write_run_folder(out, PARAMS, MASTER)

    rows = [line.split(",") for line in
            (out / "portable" / "pieces.csv").read_text(encoding="utf-8").splitlines()]
    header, rows = rows[0], rows[1:]
    assert rows
    for row in (dict(zip(header, cells)) for cells in rows):
        # the file carries the part's section and ring, so a cutter opens the piece
        # the list names (HORN-227)
        assert row["file"].startswith("S%s-R%s-" % (row["section"], row["ring"])), row
        points = _dxf_points(out / "portable" / row["variant"] / f"{row['file']}.dxf")
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        assert round(max(xs) - min(xs)) == round(float(row["bbox_width_mm"])), row["name"]
        assert round(max(ys) - min(ys)) == round(float(row["bbox_height_mm"])), row["name"]


def test_build_shows_the_side_view_the_skeleton_its_joint_and_the_files(
        tmp_path):
    """The default Build after the owner's 10 December decision (HORN-222).

    Re-baselined from the portable card: the side view and the mouth decision stay,
    the skeleton horn's parts, joint B and checks take the Make column, and the L
    cut sheets card leaves the view.  The files this run wrote are still linked.
    """
    _skip_without_browser()
    block = report.portable_block(PARAMS, MASTER)
    state = json.loads(FIXTURE.read_text(encoding="utf-8"))
    state["portable"] = block
    view = V.build_view(state, now=FIXED_NOW)

    dom = _dom(_render(view), tab="build")

    # the side view 05c draws: to scale, inside the card that plays the horn
    # (re-pointed by HORN-242: the card is "Playing: on the ground").
    assert 'data-playing="card"' in dom
    assert "side view, to scale; printed throat to 0.29 m" in dom
    # the mouth is labelled on two lines in drawing 13 (HORN-245): its name above
    # its own size, both inside the card and at 15 px
    assert "mouth" in dom and "1.60 x 1.00 m" in dom
    # the old portable side drawing is not this design: nine printed rings and a
    # joint that was never designed must not appear beside the skeleton (round 3)
    assert "9 printed rings" not in dom
    assert "joint, rings to sheets: not designed" not in dom
    # the skeleton: its parts, its joint B and its own checks (HORN-242: the parts
    # list keeps its card, last, because 05c does not draw it)
    assert 'data-skeleton="card"' in dom
    for column in ("Section", "Ring", "Part", "Size (mm)", "Mass", "First mode"):
        assert ">%s<" % column in dom, column
    assert 'data-joint-b="counts"' in dom
    assert "Joint B" in dom and "no screws" in dom
    for label in ("Area law same as the master", "Every tile rings above 200 Hz",
                  "Every printed part fits the 256 mm bed",
                  "Every plywood part fits a 2500 x 1250 board",
                  "Joint B, straps over cauls, no frames"):
        assert label in dom, label
    # the portable L card and its files left the view with it: those DXFs and STLs
    # belong to the old build and must not sit inside the skeleton cards
    assert 'data-cut-sheets="head"' not in dom
    assert 'data-parts="S10 R1 ne"' not in dom
    assert "/portable/ls/S10-R1-ne.dxf" not in dom
    assert "Throat prints (9 STL)" not in dom
    assert "walls stay flat" not in dom
    # one row per section, the parts of a section only when it is opened
    assert 'data-skeleton="sections"' in dom
    assert dom.count('data-skeleton="section"') >= 7
    assert 'data-sheet-tab="tiles"' in dom and 'data-sheet-tab="bars"' in dom


def _older_block():
    """The 3 Dec shape: pieces, mouth sizes and the 3-D record, no 05b regions.

    It has no skeleton block either: the skeleton horn is HORN-222's, and a run
    written before it kept the portable L pieces on Build.
    """
    block = report.portable_block(PARAMS, MASTER)
    block.pop("build", None)
    block.pop("mouth_decision", None)
    block.pop("skeleton", None)
    return block


def test_a_run_made_before_the_build_view_still_shows_what_it_has(tmp_path):
    """T4 addition: the view model fills the Build fields an older run has.

    A run written before the mouth card and the 05b regions carried the pieces, the
    mouth sizes and the mouth-ground record, so the card shows those and names only
    what a new run would add.
    """
    state = json.loads(FIXTURE.read_text(encoding="utf-8"))
    state["portable"] = _older_block()
    view = V.build_view(state, now=FIXED_NOW)

    portable = view["tables"]["portable"]
    assert portable["build"]["side"] is None
    assert [part["name"] for part in portable["build"]["parts"]] == ["Throat rings", "Ls"]
    assert [column["area_m2"] for column in portable["mouth_decision"]["columns"]] == \
        [1.6, 1.2, 0.9]
    assert "start a new run" in portable["build"]["older_run"]
    assert "the cut outlines" in portable["build"]["missing_text"]

    _skip_without_browser()
    dom = _dom(_render(view), tab="build")
    assert "Not built yet" not in dom
    assert 'data-older-run="note"' in dom
    assert "start a new run to see it" in dom
    assert 'data-parts="Ls"' in dom
    assert 'data-area="1.6"' in dom          # the mouth card's three columns
    assert "Use the selected size" in dom


# ---------------------------------------------------------------------------
#  the L note and the side view's height (T16 follow-up, HORN-204)
# ---------------------------------------------------------------------------
def test_the_l_note_says_the_two_flats_lie_side_by_side():
    """The L is two flats unfolded at the bend, and the numbers add up.

    The DXF lays the two flats side by side, so the piece's own height is their
    sum; the note says that and stops claiming the walls stay flat.
    """
    note = report.portable_block(PARAMS, MASTER)["build"]["l_size_note"]

    assert "793 x 800 mm" in note and "910 x 500 mm" in note
    assert "lie side by side" in note and "unfolded at the bend" in note
    assert "800 + 500 mm" in note and "1299 mm" in note
    assert "cut flat and folded once" in note
    assert "stacks" not in note and "stay flat" not in note


_SIDE_PROBE = """(function () {
  var svg = document.querySelector('.build-side .build-svg');
  var box = svg ? svg.getBoundingClientRect() : null;
  document.documentElement.setAttribute('data-side-view', box
    ? Math.round(box.height) + 'x' + Math.round(box.width)
    : 'none');
}());"""


def test_the_build_side_view_keeps_its_own_height_at_every_width():
    """About 420 px tall at 1440 and at 1920: it does not scale with width.

    The portable side drawing is what a run without a skeleton block still shows;
    a skeleton design draws its own view inside the skeleton card (round 3).
    """
    _skip_without_browser()
    block = report.portable_block(PARAMS, MASTER)
    block.pop("skeleton", None)
    state = json.loads(FIXTURE.read_text(encoding="utf-8"))
    state["portable"] = block
    view = V.build_view(state, now=FIXED_NOW)

    measured = {}
    for width in (1440, 1920):
        dom = _dom(_render_with(view, _SIDE_PROBE, at_end=True), tab="build",
                   budget=6000, width=width)
        found = re.search(r'data-side-view="(\d+)x(\d+)"', dom)
        assert found is not None, "no side view at %d px" % width
        measured[width] = (int(found.group(1)), int(found.group(2)))

    for width, (height, _w) in measured.items():
        assert abs(height - 420) <= 2, (width, measured[width])
    # The drawing is the card's width, not the window's: since HORN-242 the tab keeps
    # the mockup's 1440 px working width, so the same drawing is the same size at
    # every window, and a wider window adds space beside it, not a wider card.
    assert measured[1920][1] == measured[1440][1], measured
