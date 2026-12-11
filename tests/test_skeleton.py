"""The skeleton horn's block: the parts, the laps and the checks (HORN-222, HORN-245).

Run:  python3 -m pytest tests/test_skeleton.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import config                                              # noqa: E402
from hornflow.manufacturing import skeleton                              # noqa: E402


@pytest.fixture(scope="module")
def params():
    return config.load(ROOT / "params" / "horn_jbl_1200b.yaml")


@pytest.fixture(scope="module")
def block(params):
    return skeleton.block(params)


@pytest.fixture(scope="module")
def rows(block):
    return block["parts"]


def _kinds(rows, kind):
    return [row for row in rows if row["kind"] == kind]


def _checks(block):
    return {row["key"]: row for row in block["checks"]}


def test_the_joints_are_the_cut_lists_five_laps_and_the_mouth(block):
    """The owner's final design: J1 to J5 at the cut list's stations, then the mouth."""
    assert block["printed_to_m"] == 0.29
    assert block["sections"] == 5
    assert block["joints_m"] == pytest.approx([0.29, 0.532, 0.774, 1.015, 1.257], abs=1e-3)
    assert block["joint_labels"] == ["J1", "J2", "J3", "J4", "J5"]
    assert block["mouth_m"] == pytest.approx(1.499, abs=1e-3)
    assert block["mouth"]["area_m2"] == pytest.approx(1.599, abs=2e-3)
    assert block["mouth"]["width_m"] == pytest.approx(1.599, abs=2e-3)
    assert block["mouth"]["height_m"] == pytest.approx(1.000, abs=2e-3)


def test_the_counts_are_the_owners_jbl_brief(block):
    """6 straps, 20 cauls, 20 stiff bars, 20 tiles, 4 ribs, and no frame anywhere."""
    counts = block["counts"]
    assert counts["straps"] == 6
    assert counts["cauls"] == 20
    assert counts["stiff_bars"] == 20
    assert counts["tiles"] == 20
    assert counts["ribs"] == 4
    assert counts["frames"] == 0
    assert not _kinds(block["parts"], "frame")
    assert "frame" not in {row["kind"] for row in block["parts"]}


def test_the_ribs_are_only_on_the_s4_and_s5_side_walls(block):
    ribs = _kinds(block["parts"], "rib")
    assert len(ribs) == 4
    assert {(row["section"], row["wall"]) for row in ribs} == {
        (4, "left"), (4, "right"), (5, "left"), (5, "right")}


def test_every_tile_carries_one_stiff_bar_on_its_mouth_side_end(block):
    tiles = _kinds(block["parts"], "tile")
    bars = _kinds(block["parts"], "stiff")
    assert len(tiles) == len(bars) == 20
    for tile in tiles:
        bar = next(row for row in bars
                   if row["section"] == tile["section"] and row["wall"] == tile["wall"])
        assert bar["x_m"] == pytest.approx(tile["x_to_m"], abs=1e-6)
        assert bar["size_mm"][1] == pytest.approx(40.0, abs=0.1)


def test_the_heaviest_tile_and_the_mouth_end_size_of_every_section(block):
    """The owner's table, to 0.01 kg and the millimetre, from the model's own tiles.

    The owner's table prints 447 and 613 for S1 and S2; the area law at those two
    stations is 0.4476 and 0.6137 m, which round to 448 and 614.  Both numbers are
    reported in the pull request.
    """
    sections = [row for row in block["section_rows"] if not row["group"]]
    assert [row["label"] for row in sections] == [
        "Printed throat", "Section 1", "Section 2", "Section 3", "Section 4",
        "Section 5"]
    heaviest = [0.61, 0.83, 1.14, 1.59, 2.25]
    for row, expected in zip(sections[1:], heaviest):
        assert row["heaviest_tile_kg"] == pytest.approx(expected, abs=0.01), row["label"]
    sizes = [(328, 312), (448, 397), (614, 502), (843, 632), (1161, 795), (1599, 1000)]
    for row, expected in zip(sections, sizes):
        assert row["mouth_end_mm"] == list(expected), row["label"]
    # the tiles weigh the owner's 23 kg together
    tiles = _kinds(block["parts"], "tile")
    assert sum(row["mass_kg"] for row in tiles) == pytest.approx(23.3, abs=0.2)


def test_the_throat_collar_is_a_printed_part_of_the_horn(block):
    """J1: S1 laps over a collar printed onto the throat, so every lap is alike."""
    collar = [row for row in block["parts"] if "throat collar" in row["label"]]
    assert len(collar) == 4
    assert {row["kind"] for row in collar} == {"print"}
    assert {row["ring"] for row in collar} == {1, 2, 3, 4}
    for row in collar:
        assert row["section"] == 1
        assert row["x_to_m"] == pytest.approx(0.29, abs=1e-3)
        assert row["thickness_mm"] == pytest.approx(3.0, abs=0.1)
        assert row["fits"] is True


def test_the_corner_rails_carry_their_latches_and_one_pull(block):
    """One rail per corner seam, one latch every 200 mm, and the pull is the rail's."""
    corners = block["corner_rails"]
    assert corners["rails"] == 20 and corners["latches"] == 40
    assert corners["latch_load_n"] > 0.0
    assert corners["latch_text"] == f"{corners['latch_load_n']:.0f} N"
    assert len(corners["rows"]) == 5
    for row in corners["rows"]:
        assert row["rails"] == 4
        assert row["latches_per_rail"] == 2          # 242 mm of rail, one every 200 mm
        assert row["latches"] == 8
        assert row["latch_load_n"] > 0.0
    # one value on every screen: the worst rail's pull, which the check prints too
    pulls = {row["latch_load_n"] for row in block["parts"] if "corner rail" in row["label"]}
    assert max(pulls) == corners["latch_load_n"]
    assert corners["latch_text"] in _checks(block)["corner_latches"]["value"]


def test_joint_b_is_a_40_mm_lap_with_one_strap_and_four_cauls_at_each_joint(block):
    joint = block["joint_b"]
    assert joint["lap_mm"] == 40.0
    assert "closed cell" in joint["foam"]
    assert joint["straps"] == 6 and joint["cauls"] == 20
    assert joint["screws"] == 0 and joint["frames"] == 0
    assert "no screws" in joint["note"] and "no frames" in joint["note"]
    assert [row["label"] for row in joint["rows"]] == [
        "J1", "J2", "J3", "J4", "J5", "Mouth"]
    for row in joint["rows"][:5]:
        assert row["seal"] is True
        assert row["straps"] == 1 and row["cauls"] == 4
        assert row["peak_pa"] > 0 and row["allowed_gap_mm"] > 0
        assert row["load_per_strap_n"] > 0
    mouth = joint["rows"][-1]
    assert mouth["seal"] is False and mouth["cauls"] == 0
    assert mouth["allowed_gap_mm"] is None and mouth["load_per_strap_n"] is None
    assert "strap_spacing_m" not in joint
    assert "one every 0.65" not in joint["note"]


def test_the_bore_steps_outward_at_every_lap(block):
    """Nine millimetres of tile and the squeezed foam: 11.1 mm at every joint."""
    step = block["joint_b"]["step_mm"]
    assert step == pytest.approx(11.1, abs=0.05)
    laps = [lap for lap in block["side"]["laps"] if lap["seal"]]
    assert len(laps) == 5
    assert {lap["step_mm"] for lap in laps} == {step}
    steps = block["side"]["lap_steps"]
    assert len(steps["rows"]) == 5
    assert -0.1 < steps["total_db"] < 0.0
    check = _checks(block)["lap_steps"]
    assert check["label"] == "Lap steps, level change"
    assert f"{steps['total_db']:.2f} dB" in check["value"]
    assert "1-D model" in check["value"] and check["tone"] == "ok"
    assert "Frame steps" not in {row["label"] for row in block["checks"]}


def test_every_part_is_named_by_section_and_ring_and_no_two_share_a_name(block):
    names = [row["name"] for row in block["parts"]]
    assert names
    assert len(names) == len(set(names))
    for row in block["parts"]:
        assert row["section"] is not None and row["ring"] is not None, row["name"]
        lead = f"S{int(row['section']):02d} R{int(row['ring'])} "
        assert row["name"].startswith(lead), row["name"]


def test_each_tile_carries_its_weight_stiffness_and_first_resonance(block):
    tiles = _kinds(block["parts"], "tile")
    assert len(tiles) == 20
    for row in tiles:
        assert row["mass_kg"] > 0
        assert row["stiffness_nm"] > 0
        assert row["first_mode_hz"] > 0
        assert row["verdict"] in ("above band", "in band", "below band")


def test_the_printed_throat_is_the_parts_from_zero_to_the_first_joint(block):
    printed = [row for row in block["parts"]
               if row["kind"] == "print" and row["section"] == 0]
    assert printed
    assert all(row["fits"] for row in printed)
    assert all(row["ring"] >= 1 for row in printed)
    assert printed[0]["x_from_m"] == 0.0
    assert printed[-1]["x_to_m"] == pytest.approx(0.29, abs=1e-3)


def test_the_block_says_what_is_estimated(block):
    assert block["evidence"] == "ANALYTICAL_ESTIMATE"
    assert any("estimate" in note for note in block["notes"])


def test_a_joint_pressure_that_cannot_be_taken_keeps_the_parts(params, monkeypatch):
    """A run must not die because Build's joint pressures cannot be taken at its band."""
    from hornflow.manufacturing import joints as J

    def boom(*_args, **_kw):
        raise ValueError("the simulated range does not cover the passband")

    monkeypatch.setattr(J, "joint_report", boom)

    block = skeleton.block(params)

    assert block["parts"]
    assert block["joint_b"]["rows"]
    assert all(row["peak_pa"] is None for row in block["joint_b"]["rows"])
    assert all(row["straps"] == 1 for row in block["joint_b"]["rows"])
    assert block["corner_rails"]["latch_load_n"] == 0.0
    assert any("not taken" in note for note in block["notes"])


def test_the_sections_are_the_printed_throat_five_sections_and_the_stiff_bars(block):
    """One summary row per section and one for the bars, so a person reads seven."""
    sections = block["section_rows"]

    assert [row["label"] for row in sections] == [
        "Printed throat", "Section 1", "Section 2", "Section 3", "Section 4",
        "Section 5", "Stiff bars"]
    assert [row["index"] for row in sections] == [0, 1, 2, 3, 4, 5, None]
    assert sections[0]["pieces"] == 32 and sections[0]["prints"] == 32
    assert sections[0]["joint_m"] == 0.29 and sections[0]["joint_label"] == "J1"
    assert sections[5]["joint_m"] == 1.499
    bars = sections[-1]
    assert bars["group"] is True and bars["pieces"] == 20 and bars["mass_kg"] > 0
    for row in sections[:6]:
        assert row["pieces"] > 0 and row["mass_kg"] > 0
        assert row["tiles"] == (0 if row["index"] == 0 else 4)
    assert sum(row["pieces"] for row in sections if not row["group"]) == len(block["parts"])


def test_the_side_view_is_the_laps_not_frames(block):
    """The side drawing is this design: the printed throat, five sections, five laps."""
    side = block["side"]

    assert side["length_mm"] == 1499.0
    assert side["printed_to_mm"] == 290.0
    assert side["joints_mm"] == pytest.approx([290.0, 532.0, 774.0, 1015.0, 1257.0])
    assert side["mouth_mm"] == 1499.0
    assert [row["label"] for row in side["sections"]] == [
        "Throat", "S1", "S2", "S3", "S4", "S5"]
    assert [row["kind"] for row in side["sections"]] == ["printed"] + ["plywood"] * 5
    for row in side["sections"]:
        assert row["to_mm"] > row["from_mm"], row
        points = row["outline"]
        assert len(points) == 2 * (skeleton.SIDE_SAMPLES + 1), row["label"]
        assert max(point[1] for point in points) > 0 > min(point[1] for point in points)
    # the sections tile the horn from the throat to the mouth without a gap
    assert side["sections"][0]["from_mm"] == 0.0
    for before, after in zip(side["sections"], side["sections"][1:]):
        assert before["to_mm"] == after["from_mm"]
    assert side["sections"][-1]["to_mm"] == side["length_mm"]
    # each lap is 40 mm long on the mouth side of its joint, and the mouth has none
    assert side["lap_mm"] == 40.0
    for lap in side["laps"][:5]:
        assert lap["to_mm"] - lap["from_mm"] == pytest.approx(40.0, abs=0.1)
        assert lap["from_mm"] == pytest.approx(lap["joint_mm"] - 40.0, abs=0.1)
    assert side["laps"][-1]["label"] == "Mouth" and side["laps"][-1]["seal"] is False


def test_every_side_station_carries_the_width_the_3d_view_sweeps(block):
    """A station is `[station, half height, half width]`: the 3-D part needs both."""
    side = block["side"]
    mouth = side["mouth"]
    last = side["sections"][-1]["outline"]
    assert max(point[2] for point in last) == pytest.approx(
        float(mouth["width_mm"]) / 2.0, abs=0.6)
    assert all(len(point) == 3 for row in side["sections"] for point in row["outline"])
    first = side["sections"][0]["outline"]
    half = len(first) // 2
    top = [(point[0], point[2]) for point in first[:half]]
    bottom = sorted((point[0], point[2]) for point in first[half:])
    assert top == bottom


def test_no_cut_sheet_tab_draws_the_same_shapes_as_another(block):
    """A tab whose drawings another tab already shows is a tab that does nothing."""
    import json

    seen = {}
    for sheet in block["cut_sheets"]:
        shapes = tuple(sorted(json.dumps(part["outlines"]) for part in sheet["parts"]))
        assert shapes, sheet["key"]
        seen.setdefault(shapes, []).append(sheet["key"])

    shared = {key: tabs for key, tabs in seen.items() if len(tabs) > 1}
    assert shared == {}, shared
    assert {sheet["key"] for sheet in block["cut_sheets"]} == {"tiles", "bars",
                                                               "printed"}


def test_every_part_fits_the_machine_it_is_made_on(block):
    """A printed part goes on the 256 mm bed, a plywood part on a 2500 x 1250 board."""
    assert all(row["fits"] for row in block["parts"])
    checks = _checks(block)
    assert checks["printer"]["value"] == "ok"
    assert checks["board"]["value"] == "ok"
    assert checks["joint_b"]["value"] == (
        "6 straps, 20 cauls, 20 stiff bars, no screws")


def test_the_top_line_is_the_skeleton_horn_and_never_horn_40(block):
    """The sentence above the parts says what the build is, in the run's own numbers."""
    from hornflow.app.bend import design_view

    note = design_view({"portable": {"skeleton": block},
                        "validation": {}})["build_note"]

    assert "Printed throat to 0.29 m" in note
    assert "5 plywood sections" in note
    assert "1.599 by 1.000 m mouth" in note
    assert "HORN-40" not in note and "straight horn" not in note


def test_no_screen_text_still_claims_the_folded_cut_list_is_not_built():
    text = (ROOT / "hornflow" / "app" / "bend.py").read_text(encoding="utf-8")
    assert "HORN-40" not in text


def test_joint_positions_are_the_cut_lists(params, monkeypatch):
    """One number, one place: the block reads the cut list's joints, and no other."""
    from hornflow import theory
    from hornflow.manufacturing import cutlist

    design = theory.solve_design(params.horn, params.target, c=params.simulation.c,
                                 rho=params.simulation.rho)

    frames = cutlist.skeleton_frames(design)
    assert frames == [0.29, 0.532, 0.774, 1.015, 1.257, 1.499]
    assert skeleton.joint_positions(design) == frames

    monkeypatch.setattr(cutlist, "skeleton_frames", lambda _design: [0.5, 1.0])
    assert skeleton.joint_positions(design) == [0.5, 1.0]


def test_one_throat_constant():
    """The printed throat's end is assigned in `cutlist.py` and nowhere beside it."""
    import re

    package = ROOT / "hornflow" / "manufacturing"
    assignment = re.compile(r"^\s*[A-Za-z_][A-Za-z0-9_]*\s*=\s*0\.29\b")
    owners = sorted(path.name for path in package.glob("*.py")
                    if any(assignment.match(line)
                           for line in path.read_text(encoding="utf-8").splitlines()))
    assert owners == ["cutlist.py"], owners


def test_build_replaces_the_portable_l_rows_with_the_skeleton_rows(block):
    """The view: the skeleton reaches Build and the portable L rows leave it."""
    from hornflow.app.views import build as build_view

    state = {"portable": {"build": {"parts": [{"name": "S10 R1 ne"}]},
                          "pieces": [{"name": "S10 R1 ne"}],
                          "skeleton": block}}

    tables = build_view._tables(state)

    assert tables["skeleton"]["parts"] == block["parts"]
    assert tables["portable"]["pieces"] == []
    assert "skeleton" in tables["portable"]["superseded_note"]
