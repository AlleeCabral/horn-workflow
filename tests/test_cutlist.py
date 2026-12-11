"""Cut list for the skeleton build: tiles, bars, boards, CSV and DXF (HORN-40, HORN-245).

Run:  python3 -m pytest tests/test_cutlist.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import config, response                                          # noqa: E402
from hornflow.manufacturing import cutlist as cl                                # noqa: E402


@pytest.fixture(scope="module")
def design():
    return response.simulate(config.load(ROOT / "params" / "horn_jbl_1200b.yaml")).design


@pytest.fixture(scope="module")
def cut(design):
    return cl.cut_list(design, printed_to_m=0.3)


def test_the_section_keeps_the_horns_area(design):
    for x in (0.0, 0.7, design.length):
        for aspect in (1.0, 1.6):
            w, h = cl.section_size_m(design, x, aspect)
            assert w * h == pytest.approx(float(design.area(x)))
            assert w / h == pytest.approx(aspect)


def test_every_section_has_four_walls_of_tiles(cut):
    walls = {(p.info["section"], p.info["wall"]) for p in cut.tiles}
    assert walls == {(s, w) for s in (1, 2, 3) for w in ("top", "bottom", "left", "right")}


def test_the_tiles_cover_the_wall_without_a_gap(cut, design):
    top = sorted((p for p in cut.tiles if p.info["wall"] == "top"),
                 key=lambda p: p.info["x_from_m"])
    assert top[0].info["x_from_m"] == pytest.approx(0.3, abs=1e-3)
    assert top[-1].info["x_to_m"] == pytest.approx(design.length, abs=1e-3)
    for a, b in zip(top[:-1], top[1:]):
        assert a.info["x_to_m"] == pytest.approx(b.info["x_from_m"])


def test_top_and_bottom_lap_over_the_sides(cut, design):
    x = cut.tiles[0].info["x_from_m"]
    w, h = cl.section_size_m(design, x)
    top = next(p for p in cut.tiles if p.info["wall"] == "top")
    left = next(p for p in cut.tiles if p.info["wall"] == "left")
    narrow_top = top.outline_mm[0, 1] * -2.0
    narrow_left = left.outline_mm[0, 1] * -2.0
    assert narrow_top == pytest.approx(w * 1e3 + 18.0, abs=0.1)
    assert narrow_left == pytest.approx(h * 1e3, abs=0.1)


def test_the_tiles_clear_the_band_and_the_carry_limit(cut):
    for p in cut.tiles:
        assert p.info["verdict"] == "above band"
        assert p.mass_kg <= 10.0
        # one tile spans the whole section and bends onto its ribs, so the
        # bend radius is the limit, not the sag of a flat facet
        assert 0.0 < p.info["sag_mm"] < 25.0 and p.info["bend_radius_m"] > 1.0


def test_one_tile_per_wall_and_a_rib_where_the_plan_puts_a_brace(cut):
    tiles, ribs = cut.tiles, cut.ribs
    assert len(tiles) == 3 * 4
    assert not any(p.info["split_at_ribs"] for p in tiles)
    assert len(ribs) == sum(p.info["ribs"] for p in tiles) > 0
    for r in ribs:
        tile = next(p for p in tiles if p.info["section"] == r.info["section"]
                    and p.info["wall"] == r.info["wall"])
        assert tile.info["x_from_m"] < r.info["x_m"] < tile.info["x_to_m"]
        assert r.thickness_mm == 15.0 and not r.info["seam"]


def test_a_wall_over_the_piece_limit_is_cut_at_its_ribs(design):
    cut = cl.cut_list(design, printed_to_m=0.3, max_piece_kg=1.0)
    assert any(p.info["split_at_ribs"] for p in cut.tiles)
    assert all(r.info["seam"] for r in cut.ribs
               if any(t.info["split_at_ribs"] and t.info["section"] == r.info["section"]
                      and t.info["wall"] == r.info["wall"] for t in cut.tiles))


def test_every_tile_carries_a_stiff_bar_and_there_is_no_frame(cut):
    """The lap is the joint: one 40 mm bar on every tile's mouth-side end, no frames."""
    bars = [p for p in cut.parts if p.kind == "stiff"]
    assert len(bars) == len(cut.tiles) == 12
    assert not [p for p in cut.parts if p.kind == "frame"]
    for bar in bars:
        assert bar.thickness_mm == 15.0
        assert bar.size_mm[1] == pytest.approx(cl.STIFF_BAR_MM, abs=0.1)
        tile = next(p for p in cut.tiles if p.info["section"] == bar.info["section"]
                    and p.info["wall"] == bar.info["wall"])
        assert bar.info["x_m"] == pytest.approx(tile.info["x_to_m"])


def test_every_part_lies_on_a_board_without_overlap(cut):
    bx, by = cut.board_mm
    boxes = {}
    for pl in cut.placements:
        a, b = pl.part.size_mm
        w, h = (b, a) if pl.turned else (a, b)
        assert pl.x_mm + w <= bx + 1e-6 and pl.y_mm + h <= by + 1e-6
        boxes.setdefault(pl.board, []).append((pl.x_mm, pl.y_mm, pl.x_mm + w, pl.y_mm + h))
    for group in boxes.values():
        for i, r in enumerate(group):
            for s in group[i + 1:]:
                assert r[2] <= s[0] or s[2] <= r[0] or r[3] <= s[1] or s[3] <= r[1]
    assert cut.boards == len(boxes)


def test_a_part_too_big_for_the_board_is_named(design):
    with pytest.raises(ValueError, match="does not fit"):
        cl.cut_list(design, printed_to_m=0.3, board_mm=(600.0, 600.0))


def test_the_csv_and_the_dxf(cut, tmp_path):
    csv = cl.write_csv(cut, tmp_path / "cut.csv").read_text().splitlines()
    assert len(csv) == len(cut.parts) + 1 and csv[0].startswith("part,section,ring,kind")
    dxf = cl.write_dxf(cut, tmp_path / "cut.dxf").read_text()
    assert "AC1009" in dxf and dxf.count("\nLINE\n") == 4 * (len(cut.parts) + cut.boards)
    for b in range(1, cut.boards + 1):
        assert f"\nboard{b}\n" in dxf


def test_the_plywood_must_start_on_the_horn(design):
    with pytest.raises(ValueError):
        cl.cut_list(design, printed_to_m=design.length)
    assert np.isfinite(cl.cut_list(design, sections=1).mass_kg)


def test_the_mouth_has_the_briefs_aspect(design):
    """The brief asks for a 1599 x 999 mm mouth (aspect 1.6); the cut list cuts that, not a square."""
    w, h = cl.section_size_m(design, design.length)
    assert w / h == pytest.approx(design.mouth_aspect)
    assert (w * 1e3, h * 1e3) == (pytest.approx(1599, abs=2), pytest.approx(999, abs=2))
    w0, h0 = cl.section_size_m(design, 0.0)
    assert w0 == pytest.approx(h0)


def test_the_longest_part_is_the_mouth_end_of_the_last_section(cut):
    """The mouth's top tile is 1599 mm of duct plus the two 9 mm side walls it laps."""
    longest = max(max(p.size_mm) for p in cut.parts if p.kind == "tile")
    assert longest == pytest.approx(1599 + 2 * 9, abs=4)
