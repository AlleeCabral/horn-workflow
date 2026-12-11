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


def test_every_part_fits_the_machine_it_is_made_on(block):
    """A printed part goes on the 256 mm bed, a plywood part on a 2500 x 1250 board."""
    assert all(row["fits"] for row in block["parts"])
    checks = {row["key"]: row for row in block["checks"]}
    assert checks["printer"]["value"] == "ok"
    assert checks["board"]["value"] == "ok"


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
