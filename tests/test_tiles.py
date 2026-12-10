"""Wall tiles: stiffness, first resonance and weight (HORN-162).

Run:  python3 -m pytest tests/test_tiles.py -q
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow.manufacturing import tiles                                       # noqa: E402

PLY9 = tiles.MATERIALS["birch-ply-9"]
PLY15 = tiles.MATERIALS["birch-ply-15"]
SANDWICH = tiles.MATERIALS["sandwich-ply3-xps15"]
PC5 = tiles.MATERIALS["polycarbonate-5"]


def test_the_first_mode_is_the_navier_plate_formula():
    a, b = 0.8, 0.5
    d = PLY15.modulus_pa * 0.015 ** 3 / (12.0 * (1.0 - 0.3 ** 2))
    m = 0.015 * PLY15.density_kg_m3
    expected = math.pi / 2.0 * (1 / a ** 2 + 1 / b ** 2) * math.sqrt(d / m)
    assert tiles.first_mode_hz(a, b, PLY15) == pytest.approx(expected, rel=1e-12)
    assert PLY15.stiffness_nm == pytest.approx(d, rel=1e-12)


def test_the_planning_numbers_the_owner_decided_on():
    # 2026-12-10 estimates: 15 mm 0.8 x 0.8 about 78 Hz, 5 mm polycarbonate about 10 Hz,
    # 9 mm tile 0.8 x 0.27 about 230 Hz at 1.3 kg, sandwich 0.8 x 0.4 about 360 Hz.
    assert tiles.first_mode_hz(0.8, 0.8, PLY15) == pytest.approx(78, rel=0.08)
    assert tiles.first_mode_hz(0.8, 0.8, PC5) == pytest.approx(10, rel=0.1)
    assert tiles.first_mode_hz(0.8, 0.27, PLY9) == pytest.approx(230, rel=0.08)
    assert 0.8 * 0.27 * PLY9.mass_kg_m2 == pytest.approx(1.3, rel=0.08)
    assert tiles.first_mode_hz(0.8, 0.4, SANDWICH) == pytest.approx(360, rel=0.08)


def test_a_shorter_tile_rings_higher_and_a_thicker_sheet_too():
    assert tiles.first_mode_hz(0.8, 0.4, PLY9) > tiles.first_mode_hz(0.8, 0.8, PLY9)
    assert tiles.first_mode_hz(0.8, 0.8, PLY15) > tiles.first_mode_hz(0.8, 0.8, PLY9)


def test_the_sandwich_is_stiffer_and_lighter_than_solid_plywood_of_its_thickness():
    solid = tiles.WallMaterial("21 mm", SANDWICH.total_mm, tiles.BIRCH_PLY_E,
                               tiles.BIRCH_PLY_RHO)
    assert SANDWICH.total_mm == pytest.approx(21.0)
    assert SANDWICH.mass_kg_m2 < 0.4 * solid.mass_kg_m2
    assert SANDWICH.stiffness_nm / SANDWICH.mass_kg_m2 > solid.stiffness_nm / solid.mass_kg_m2


@pytest.mark.parametrize("f1, verdict", [(250.0, "above band"), (200.0, "in band"),
                                         (60.0, "in band"), (40.0, "below band")])
def test_the_band_verdict(f1, verdict):
    assert tiles.band_verdict(f1) == verdict


def test_a_9mm_wall_of_0_8_m_needs_three_tiles():
    plan = tiles.plan_wall(0.8, 0.8, "birch-ply-9")
    assert plan.tiles == 3
    assert plan.verdict == "above band" and plan.ok
    assert plan.first_mode_hz > 200.0
    assert plan.tile_mass_kg == pytest.approx(0.8 * 0.8 / 3 * PLY9.mass_kg_m2)
    assert plan.brace_positions_m == pytest.approx([0.8 / 3, 1.6 / 3], abs=1e-4)
    assert plan.gasket_length_m == pytest.approx(3 * 2 * (0.8 + 0.8 / 3))
    assert plan.latches == 3 * math.ceil(2 * (0.8 + 0.8 / 3) / 0.2)


def test_the_throat_gets_twice_the_latches():
    open_wall = tiles.plan_wall(0.4, 0.6, "birch-ply-9")
    throat = tiles.plan_wall(0.4, 0.6, "birch-ply-9", near_throat=True)
    assert throat.tiles == open_wall.tiles
    assert throat.latches >= 2 * open_wall.latches - open_wall.tiles


def test_a_wall_that_cannot_clear_the_band_says_why():
    plan = tiles.plan_wall(1.2, 1.2, "polycarbonate-5", max_tiles=3)
    assert plan.tiles == 3
    assert not plan.ok
    assert plan.verdict != "above band"
    assert "stiffer wall" in plan.reasons[0]


def test_a_tile_over_the_piece_limit_is_flagged():
    plan = tiles.plan_wall(1.0, 1.0, "birch-ply-15", max_tiles=1, max_piece_kg=5.0)
    assert any("piece limit" in reason for reason in plan.reasons)


def test_bad_sizes_are_refused():
    with pytest.raises(ValueError):
        tiles.first_mode_hz(0.0, 0.5, PLY9)
    with pytest.raises(ValueError):
        tiles.plan_wall(0.5, -1.0, PLY9)
