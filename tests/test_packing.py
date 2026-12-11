"""Transport: the packed load on the cargo-bike platform (HORN-166).

Run:  python3 -m pytest tests/test_packing.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import config, theory                                         # noqa: E402
from hornflow.manufacturing import cutlist, printing, tiles                     # noqa: E402
from hornflow.manufacturing import packing as pk                                # noqa: E402


def _walls():
    items = []
    for wall in ("top", "bottom", "left", "right"):
        items += pk.items_from_tiles(tiles.plan_wall(0.8, 0.8, "birch-ply-9"), wall, 9.0)
    return items


def test_a_piece_lies_on_its_largest_face():
    assert pk.Item("t", (9.0, 800.0, 267.0), 1.3).lying == (800.0, 267.0, 9.0)


def test_tiles_and_printed_pieces_become_items():
    items = _walls()
    assert len(items) == 12 and items[0].size_mm[2] == 9.0
    rail = pk.items_from_print(printing.tile_bar("rail", 800.0, 30.0, 30.0))
    assert len(rail) == 3


def test_same_footprints_stack_up_to_the_limit():
    stacks = pk.stack(_walls(), max_stack_mm=60.0)
    assert sum(len(s.items) for s in stacks) == 12
    assert all(s.height_mm <= 60.0 for s in stacks)
    assert len(stacks) == 2


def test_the_load_is_the_smallest_footprint_found():
    items = _walls() + pk.items_from_print(printing.tile_bar("rail", 800.0, 30.0, 30.0))
    r = pk.pack(items)
    assert r.width_mm == pytest.approx(800.0 / 3 + 30.0, abs=0.2)   # the rails beside the tiles
    assert r.length_mm == pytest.approx(800.0)
    assert r.height_mm == pytest.approx(12 * 9.0)
    assert r.total_kg == pytest.approx(sum(i.mass_kg for i in items), abs=0.01)


def test_no_two_stacks_overlap_and_all_lie_on_the_platform():
    r = pk.pack(_walls(), max_stack_mm=40.0)
    boxes = [(p.x_mm, p.y_mm, p.x_mm + p.along_mm, p.y_mm + p.across_mm) for p in r.placed]
    for x0, y0, x1, y1 in boxes:
        assert x0 >= 0.0 and y0 >= 0.0
        assert x1 <= r.length_mm + 1e-6 and y1 <= r.width_mm + 1e-6
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            assert a[2] <= b[0] + 1e-6 or b[2] <= a[0] + 1e-6 or \
                a[3] <= b[1] + 1e-6 or b[3] <= a[1] + 1e-6


def test_the_centre_of_mass_of_one_stack_is_its_middle():
    r = pk.pack([pk.Item(f"p{i}", (400.0, 200.0, 10.0), 2.0) for i in range(4)])
    assert r.centre_mm == pytest.approx((200.0, 100.0, 20.0)) or \
        r.centre_mm == pytest.approx((100.0, 200.0, 20.0))


def test_a_heavy_piece_is_named():
    r = pk.pack([pk.Item("light", (300.0, 300.0, 10.0), 2.0),
                 pk.Item("heavy", (300.0, 300.0, 10.0), 12.0)])
    assert r.heaviest.name == "heavy" and r.over_limit == ["heavy"]


def test_a_platform_too_narrow_or_an_empty_load_is_refused():
    with pytest.raises(ValueError, match="does not fit"):
        pk.pack(_walls(), max_width_mm=200.0)
    with pytest.raises(ValueError, match="nothing"):
        pk.pack([])


def _cut_list_items():
    """The brief's cut list, as transport items."""
    params = config.load(ROOT / "params" / "horn_jbl_1200b.yaml")
    design = theory.solve_design(params.horn, params.target,
                                 c=params.simulation.c, rho=params.simulation.rho)
    cut = cutlist.cut_list(design, printed_to_m=0.29)
    return [pk.Item(p.name, tuple(p.size_mm) + (p.thickness_mm,), p.mass_kg)
            for p in cut.parts]


def test_a_named_platform_width_is_a_constraint_the_load_respects():
    """``max_width_mm`` is the platform's width, not a ceiling on a search (HORN-219).

    The 40 parts of the brief's cut list packed as one row 10.7 m long and 0.26 m
    wide, with or without a 1700 mm platform, because the search minimised area
    and a narrow strip has the least. The rows now wrap at the width the owner
    named, and the real length, width and height come back.
    """
    items = _cut_list_items()
    # a floor, not a value: the cut list changes on its own (a wall becomes one
    # tile, its ribs and its stiff bar; the frames left it with HORN-245), and this
    # test is about the width, not the parts.
    assert len(items) >= 36

    r = pk.pack(items, max_width_mm=1700.0)

    boxes = [(p.x_mm, p.y_mm, p.x_mm + p.along_mm, p.y_mm + p.across_mm) for p in r.placed]
    for x0, y0, x1, y1 in boxes:
        assert 0.0 <= x0 and 0.0 <= y0
        assert y1 <= 1700.0 + 1e-6, (y0, y1)
    assert r.width_mm <= 1700.0 + 1e-6, r.width_mm
    # the bug was a 261.6 mm strip, so the load has to use the platform it was given
    assert r.width_mm > 1000.0, r.width_mm
    # the real height and mass of the load, not the platform's
    assert r.height_mm == max(p.stack.height_mm for p in r.placed)
    assert r.total_kg == pytest.approx(sum(i.mass_kg for i in items), abs=0.01)
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            assert a[2] <= b[0] + 1e-6 or b[2] <= a[0] + 1e-6 or \
                a[3] <= b[1] + 1e-6 or b[3] <= a[1] + 1e-6
