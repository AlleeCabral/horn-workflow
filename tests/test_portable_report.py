"""Portable exports, the piece list and the Results section (D14, Task 4).

Run:  python3 -m pytest tests/test_portable_report.py -q
"""

from __future__ import annotations

import dataclasses
import json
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
from test_workflow_ui import _dom, _render, _skip_without_browser              # noqa: E402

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

    assert sorted(row["name"] for row in flat["pieces"]) == \
        ["bottom", "left", "right", "top"]
    assert sorted(row["name"] for row in ls["pieces"]) == ["ne", "nw", "se", "sw"]
    for block in (flat, ls):
        names = [row["name"] for row in block["pieces"]]
        assert len(names) == len(set(names)) == 4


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


def test_build_tab_shows_the_portable_section(tmp_path):
    _skip_without_browser()
    block = report.portable_block(PARAMS, MASTER)
    state = json.loads(FIXTURE.read_text(encoding="utf-8"))
    state["portable"] = block
    view = V.build_view(state, now=FIXED_NOW)

    dom = _dom(_render(tmp_path, view), tab="build")

    assert 'data-portable="section"' in dom
    assert "Parts to cut and print" in dom
    assert "corners sharp, area law identical to the master" in dom
    assert "sizes and masses: estimate; mouth SPL: 1-D model" in dom
    assert "Free space" in dom and "On the ground" in dom
    assert "Ripple 60 to 200 (dB)" in dom
    assert "3-D mouth check" in dom
    assert mouth_ground.LABEL in dom
    assert 'data-mouth-3d="label"' in dom
    for row in block["pieces"]:
        assert row["name"] in dom
