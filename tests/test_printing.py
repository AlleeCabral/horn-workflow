"""Printer tiling for the printed parts of the skeleton build (HORN-164).

Run:  python3 -m pytest tests/test_printing.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import config, response                                          # noqa: E402
from hornflow.manufacturing import printing as pr                               # noqa: E402


@pytest.fixture(scope="module")
def design():
    return response.simulate(config.load(ROOT / "params" / "horn_jbl_1200b.yaml")).design


def test_the_default_is_the_256_mm_class_and_common_fits_all_three():
    assert pr.DEFAULT_PRINTER == "bambu-256"
    assert pr.PRINTERS["bambu-256"] == (256.0, 256.0, 256.0)
    assert pr.PRINTERS["common"] == (220.0, 210.0, 220.0)
    for name in ("bambu-256", "prusa-250", "budget-220"):
        assert all(c <= s for c, s in zip(pr.PRINTERS["common"], pr.PRINTERS[name]))


def test_the_margin_comes_off_the_bed():
    assert pr.bed("bambu-256") == (246.0, 246.0, 251.0)
    with pytest.raises(ValueError):
        pr.bed((8.0, 8.0, 8.0))


def test_a_long_bar_lies_across_the_diagonal():
    assert pr.fits((320.0, 20.0, 10.0), "bambu-256")           # longer than a side
    assert not pr.fits((360.0, 20.0, 10.0), "bambu-256")       # longer than the diagonal


def test_a_ring_stays_upright():
    ring = (210.0, 210.0, 100.0)                # on its side it would fit the Prusa
    assert pr.fits(ring, "prusa-250")
    assert not pr.fits(ring, "prusa-250", upright=True)
    assert pr.fits(ring, "bambu-256", upright=True)


def test_every_piece_fits_its_bed_and_carries_the_seam():
    for name in pr.PRINTERS:
        plan = pr.tile_tube("throat", 200.0, 200.0, 300.0, 6.0, name)
        for piece in plan.pieces:
            assert pr.fits(piece.size_mm, name)
        assert plan.mass_kg > 0.0


def test_a_smaller_bed_needs_more_pieces():
    big = pr.tile_tube("throat", 200.0, 200.0, 300.0, 6.0, "bambu-256")
    small = pr.tile_tube("throat", 200.0, 200.0, 300.0, 6.0, "budget-220")
    assert big.part_count == 2 and small.part_count > big.part_count
    assert small.heaviest_kg < big.heaviest_kg


def test_the_tube_falls_back_to_halves_then_flat_walls():
    halves = pr.tile_tube("t", 200.0, 200.0, 200.0, 6.0, "prusa-250")
    assert any("halves" in n for n in halves.notes)
    walls = pr.tile_tube("t", 273.0, 273.0, 300.0, 6.0, "bambu-256")
    assert any("four flat walls" in n for n in walls.notes)


def test_too_wide_to_print_says_plywood():
    with pytest.raises(ValueError, match="plywood"):
        pr.tile_tube("t", 384.0, 384.0, 300.0, 6.0, "bambu-256")


def test_a_bar_cut_along_its_length():
    plan = pr.tile_bar("rail", 800.0, 30.0, 30.0, "bambu-256")
    assert plan.part_count == 3 and plan.seams == 2
    assert plan.pieces[0].size_mm[0] == pytest.approx(800.0 / 3 + pr.SEAM_MM, abs=0.1)
    asa = pr.tile_bar("rail", 800.0, 30.0, 30.0, "bambu-256", material="ASA")
    assert asa.mass_kg < plan.mass_kg


def test_the_printer_table_lists_every_class():
    rows = pr.printer_table(pr.tile_bar, "rail", 800.0, 30.0, 30.0)
    assert [r[0] for r in rows] == list(pr.PRINTERS)


def test_the_printed_reach_on_the_brief(design):
    bambu = pr.printed_reach_m(design, "bambu-256")
    common = pr.printed_reach_m(design, "common")
    large = pr.printed_reach_m(design, "large-300")
    assert bambu["ring"] is not None and common["ring"] is None
    assert common["wall"] < bambu["wall"] < large["wall"] < design.length
    w, h = pr.section_mm(design, 0.0)
    assert w == pytest.approx(h) and 200.0 < w < 260.0
