"""The skeleton horn's block: the parts, joint B and the checks (HORN-222).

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


def test_the_skeleton_is_the_owners_five_sections_from_the_printed_throat(block):
    """The owner's 10 December numbers, derived from the brief's own length."""
    assert block["printed_to_m"] == 0.29
    assert block["sections"] == 5
    assert block["joints_m"] == pytest.approx(
        [0.29, 0.532, 0.774, 1.015, 1.257, 1.499], abs=1e-3)
    assert block["mouth"]["area_m2"] == pytest.approx(1.599, abs=2e-3)
    assert block["mouth"]["width_m"] == pytest.approx(1.599, abs=2e-3)
    assert block["mouth"]["height_m"] == pytest.approx(1.000, abs=2e-3)


def test_every_part_is_named_by_section_and_ring_and_no_two_share_a_name(block):
    names = [row["name"] for row in block["parts"]]
    assert names
    assert len(names) == len(set(names))
    for row in block["parts"]:
        assert row["section"] is not None and row["ring"] is not None, row["name"]
        lead = f"S{int(row['section']):02d} R{int(row['ring'])} "
        assert row["name"].startswith(lead), row["name"]


def test_each_tile_carries_its_weight_stiffness_and_first_resonance(block):
    tiles = [row for row in block["parts"] if row["kind"] == "tile"]
    assert len(tiles) == 20
    for row in tiles:
        assert row["mass_kg"] > 0
        assert row["stiffness_nm"] > 0
        assert row["first_mode_hz"] > 0
        assert row["verdict"] in ("above band", "in band", "below band")


def test_the_printed_throat_is_the_parts_from_zero_to_the_first_joint(block):
    printed = [row for row in block["parts"] if row["kind"] == "print"]
    assert printed
    assert all(row["section"] == 0 for row in printed)
    assert all(row["fits"] for row in printed)
    assert all(row["ring"] >= 1 for row in printed)
    assert printed[0]["x_from_m"] == 0.0
    assert printed[-1]["x_to_m"] == pytest.approx(0.29, abs=1e-3)


def test_joint_b_is_a_40_mm_lap_pulled_by_straps_over_cauls_with_no_screws(block):
    joint = block["joint_b"]
    assert joint["lap_mm"] == 40.0
    assert "closed cell" in joint["foam"]
    assert joint["straps"] >= len(block["joints_m"])
    assert joint["cauls"] == joint["straps"]
    assert joint["end_bars"] == 8
    assert joint["screws"] == 0
    assert "no screws" in joint["note"]
    assert len(joint["rows"]) == len(block["joints_m"])
    for row in joint["rows"]:
        assert row["peak_pa"] > 0 and row["allowed_gap_mm"] > 0
        assert row["straps"] >= 1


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
    assert all(row["straps"] >= 1 for row in block["joint_b"]["rows"])
    assert any("not taken" in note for note in block["notes"])


def test_the_sections_are_the_printed_throat_five_plywood_sections_and_the_mouth(
        block):
    """One summary row per section, so a person reads 7 rows and opens one."""
    sections = block["section_rows"]

    assert [row["index"] for row in sections] == [0, 1, 2, 3, 4, 5, 6]
    assert sections[0]["label"] == "Printed throat"
    assert sections[0]["pieces"] == 32 and sections[0]["mass_kg"] > 0
    assert sections[0]["joint_m"] == 0.29
    assert sections[5]["label"] == "Section 5" and sections[5]["joint_m"] == 1.499
    assert sections[6]["label"] == "Mouth frame" and sections[6]["joint_m"] is None
    assert sum(row["pieces"] for row in sections) == len(block["parts"])
    for row in sections:
        assert row["pieces"] > 0 and row["mass_kg"] > 0


def test_the_side_view_is_the_skeleton_horn_not_the_old_printed_rings(block):
    """The side drawing is this design: the printed throat, then the five sections."""
    side = block["side"]

    assert side["length_mm"] == 1499.0
    assert side["printed_to_mm"] == 290.0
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


def test_every_side_station_carries_the_width_the_3d_view_sweeps(block):
    """A station is `[station, half height, half width]`: the 3-D part needs both.

    The Viewer sweeps the same outline the side drawing uses (HORN-221), so the
    width is the run's own `cutlist.section_size_m` and not a second guess.
    """
    side = block["side"]
    mouth = side["mouth"]
    last = side["sections"][-1]["outline"]
    assert max(point[2] for point in last) == pytest.approx(
        float(mouth["width_mm"]) / 2.0, abs=0.6)
    assert all(len(point) == 3 for row in side["sections"] for point in row["outline"])
    # the top row and the bottom row of one station carry the same width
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
    assert {sheet["key"] for sheet in block["cut_sheets"]} == {"tiles", "frames",
                                                               "printed"}


def test_every_part_fits_the_machine_it_is_made_on(block):
    """A printed part goes on the 256 mm bed, a plywood part on a 2500 x 1250 board."""
    assert all(row["fits"] for row in block["parts"])
    checks = {row["key"]: row for row in block["checks"]}
    assert checks["printer"]["value"] == "ok"
    assert checks["board"]["value"] == "ok"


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

    # A second opinion inside `skeleton.py` would ignore this: one place means the
    # block follows the cut list, not that the two happen to round alike today.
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
