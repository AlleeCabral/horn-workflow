"""Portable cut patterns: the build rectangle, the walls and the mouth pieces (D14).

Run:  python3 -m pytest tests/test_portable_pieces.py -q
"""

from __future__ import annotations

import dataclasses
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import config                                                    # noqa: E402
from hornflow.architecture.front_loaded import build_master                    # noqa: E402
from hornflow.manufacturing.portable import build_section, develop, pieces     # noqa: E402
from hornflow.manufacturing.portable.transformer import PortableTransformer    # noqa: E402

PARAMS = config.load(ROOT / "params" / "horn_jbl_1200b.yaml")
_, MASTER = build_master(PARAMS, "folded_horn")
SPLIT = 0.5 * MASTER.length


def _wall_area(master, side: str, z0: float, z1: float, n: int = 4001) -> float:
    """The exact surface integral of one wall over [z0, z1]."""
    z = np.linspace(z0, z1, n)
    w, h = build_section.build_rect(master, z)
    if side in ("top", "bottom"):
        profile, across = h / 2.0, w
    else:
        profile, across = w / 2.0, h
    slope = np.gradient(profile, z)
    integrand = across * np.sqrt(1.0 + slope ** 2)
    return float(np.sum(0.5 * (integrand[1:] + integrand[:-1]) * np.diff(z)))


def test_build_rectangle_has_the_master_area():
    for z in np.linspace(0.0, MASTER.length, 20):
        width, height = build_section.build_rect(MASTER, float(z))
        assert width * height == pytest.approx(
            float(MASTER.area_law.evaluate(z)), rel=1e-3)


def test_developed_area_equals_the_wall_area():
    for side in ("top", "bottom", "left", "right"):
        strip = build_section.wall_strip(MASTER, SPLIT, MASTER.length, side)
        pattern = develop.develop(strip)
        assert pattern.area_m2 == pytest.approx(
            _wall_area(MASTER, side, SPLIT, MASTER.length), rel=5e-3)
        assert len(pattern.outline_mm) > 10


def test_rectangular_mouth_gives_two_sheet_shapes():
    flat = pieces.mouth_pieces(MASTER, SPLIT, "flat-sheets")

    # every piece is named by its section and its ring, the mouth being one
    # section cut into rings (HORN-227)
    assert [piece.label for piece in flat] == ["top", "bottom", "left", "right"]
    assert [piece.name for piece in flat] == [
        pieces.part_name(pieces.MOUTH_SECTION, ring, side)
        for ring, side in enumerate(["top", "bottom", "left", "right"], start=1)]
    by = {piece.label: piece for piece in flat}
    assert by["top"].patterns[0].outline_mm == by["bottom"].patterns[0].outline_mm
    assert by["left"].patterns[0].outline_mm == by["right"].patterns[0].outline_mm
    assert by["top"].area_m2 != pytest.approx(by["left"].area_m2)


def test_ls_are_two_mirror_pairs_on_a_rectangle():
    ls = pieces.mouth_pieces(MASTER, SPLIT, "ls")

    assert [piece.label for piece in ls] == ["ne", "nw", "sw", "se"]
    assert [piece.ring for piece in ls] == [1, 2, 3, 4]
    assert all(piece.section == pieces.MOUTH_SECTION for piece in ls)
    assert all(len(piece.patterns) == 2 for piece in ls)
    by = {piece.label: piece for piece in ls}
    assert by["ne"].quadrant == (1, 1)
    assert by["nw"].quadrant == (-1, 1)
    assert by["sw"].quadrant == (-1, -1)
    assert by["se"].quadrant == (1, -1)
    # two mirror pairs: the top pair across x, the bottom pair across x
    assert by["ne"].patterns[0].outline_mm == by["nw"].patterns[0].outline_mm
    assert by["se"].patterns[0].outline_mm == by["sw"].patterns[0].outline_mm
    assert by["ne"].quadrant[0] == -by["nw"].quadrant[0]
    assert by["se"].quadrant[0] == -by["sw"].quadrant[0]
    assert by["ne"].quadrant[1] == -by["se"].quadrant[1]


def test_square_mouth_gives_four_identical_ls():
    square = dataclasses.replace(MASTER, aspect=1.0)

    ls = pieces.mouth_pieces(square, SPLIT, "ls")

    first = [piece.patterns[0].outline_mm for piece in ls]
    second = [piece.patterns[1].outline_mm for piece in ls]
    assert all(outline == first[0] for outline in first[1:])
    assert all(outline == second[0] for outline in second[1:])


def test_ls_seams_sit_on_the_mid_planes():
    ls = pieces.mouth_pieces(MASTER, SPLIT, "ls")

    for piece in ls:
        assert piece.seams == ["x=0", "y=0"]
        for pattern in piece.patterns:
            assert any(abs(y) < 1e-9 for _, y in pattern.outline_mm)


def test_last_throat_section_meets_the_build_rectangle():
    sections = pieces.throat_sections(MASTER, SPLIT)

    width, height = build_section.build_rect(MASTER, SPLIT)
    assert len(sections) == 10
    last = sections[-1]
    assert last.width == pytest.approx(width)
    assert last.height == pytest.approx(height)
    assert last.area == pytest.approx(width * height)


def test_split_outside_the_horn_is_refused():
    for split in (-0.01, 0.0, MASTER.length, MASTER.length + 0.1):
        with pytest.raises(ValueError) as info:
            pieces.mouth_pieces(MASTER, split, "ls")
        message = str(info.value)
        assert "outside the horn" in message
        assert "1499" in message


def test_folded_master_is_rejected():
    folded = SimpleNamespace(family="u_fold", fold_id="u", master_id=MASTER.candidate_id,
                             valid=False)

    variant = PortableTransformer().transform(
        folded, {"master": MASTER, "variant": "ls", "split_mm": 700.0})

    assert variant.valid is False
    assert any("straight" in warning for warning in variant.warnings)


def test_straight_transformer_reports_the_pieces():
    straight = SimpleNamespace(family="straight", fold_id="straight",
                               master_id=MASTER.candidate_id, valid=True)

    variant = PortableTransformer().transform(
        straight, {"master": MASTER, "variant": "flat-sheets",
                   "split_mm": 700.0, "panel_thickness_mm": 5.0})

    assert variant.method == "portable"
    assert variant.valid is True
    assert variant.metrics["piece_count"] == 4
    assert len(variant.panels) == 4
    assert variant.deviations["area_law_rms"] == 0.0
