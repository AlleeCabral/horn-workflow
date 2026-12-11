"""The skeleton horn's own files in the run (HORN-243).

Every run writes the build's cut files and the printed parts' files: one DXF per
board, one CSV of every part with its section and ring, and one STL per printed
piece.  Build offers exactly those.

Run:  python3 -m pytest tests/test_skeleton_files.py -q
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import config                                              # noqa: E402
from hornflow.manufacturing import cutlist, skeleton                     # noqa: E402


@pytest.fixture(scope="module")
def params():
    return config.load(ROOT / "params" / "horn_jbl_1200b.yaml")


@pytest.fixture(scope="module")
def block(params):
    return skeleton.block(params)


@pytest.fixture(scope="module")
def written(tmp_path_factory, params):
    """One run's deliverables, written once for every test here."""
    from hornflow.architecture.front_loaded import build_master
    from hornflow.manufacturing.portable import report

    out = tmp_path_factory.mktemp("deliverables")
    _design, master = build_master(params, "folded_horn")
    report.write_run_folder(out, params, master)
    return out


def _edges(text: str) -> dict:
    """Every edge of an ASCII STL, counted, so a closed box has two of each."""
    verts = [tuple(round(float(value), 6) for value in line.split()[1:4])
             for line in text.splitlines() if line.strip().startswith("vertex")]
    assert len(verts) % 3 == 0, len(verts)
    edges = {}
    for i in range(0, len(verts), 3):
        tri = verts[i:i + 3]
        for a, b in ((tri[0], tri[1]), (tri[1], tri[2]), (tri[2], tri[0])):
            key = tuple(sorted((a, b)))
            edges[key] = edges.get(key, 0) + 1
    return edges


def test_the_block_names_the_files_the_run_will_write(block):
    files = block["files"]
    printed = [row for row in block["parts"] if row["kind"] == "print"]

    assert files["folder"] == "skeleton"
    assert files["boards"] == len(files["dxf"]) == 3
    assert files["dxf"][0] == "skeleton/board1.dxf"
    assert files["csv"] == "skeleton/parts.csv"
    assert files["printed"] == len(files["stl"]) == len(printed) == 96
    assert len(set(files["stl"])) == len(files["stl"])
    assert all(path.startswith("skeleton/print/") for path in files["stl"])
    assert all(path.endswith(".stl") for path in files["stl"])


def test_a_fresh_run_writes_every_file_the_block_names(block, written):
    files = block["files"]
    written_list = list(files["dxf"]) + [files["csv"]] + list(files["stl"])

    for path in written_list:
        assert (written / path).is_file(), path
    assert sorted(p.name for p in (written / "skeleton").glob("*.dxf")) == [
        "board1.dxf", "board2.dxf", "board3.dxf"]
    assert len(list((written / "skeleton" / "print").glob("*.stl"))) == files["printed"]


def test_every_board_dxf_draws_that_board_on_its_own_layer(block, written):
    for index in range(1, block["files"]["boards"] + 1):
        text = (written / "skeleton" / f"board{index}.dxf").read_text(encoding="ascii")
        layers = set(re.findall(r"\nLINE\n8\n(\S+)", text))
        assert layers == {f"board{index}", f"board{index}_edge"}, layers
        assert text.count("\nLINE\n") > 4


def test_the_csv_is_one_row_per_part_with_its_section_and_ring(block, written):
    rows = (written / "skeleton" / "parts.csv").read_text(encoding="ascii").splitlines()

    assert rows[0] == ",".join(cutlist.CSV_COLUMNS)
    assert len(rows) == len(block["parts"]) + 1
    for line, part in zip(rows[1:], block["parts"]):
        cells = line.split(",")
        assert cells[0] == part["name"]
        assert cells[1] == str(part["section"])
        assert cells[2] == str(part["ring"])
        assert cells[3] == part["kind"]
    # the plywood parts carry the board they are cut from, and every part is on one
    plywood = [line for line in rows[1:] if ",tile," in line or ",stiff," in line
               or ",rib," in line]
    assert plywood and all(line.split(",")[4].isdigit() for line in plywood)


def test_every_written_stl_is_a_watertight_box_of_its_parts_size(block, written):
    rows = {skeleton._stem(row["name"]): row for row in block["parts"]
            if row["kind"] == "print"}

    for path in block["files"]["stl"]:
        text = (written / path).read_text(encoding="ascii")
        assert text.startswith("solid "), path
        edges = _edges(text)
        assert edges and set(edges.values()) == {2}, path     # every edge twice
        stem = path.rsplit("/", 1)[-1][:-4]
        assert len(edges) == 18, (stem, len(edges))           # a box has 18 edges
        verts = [tuple(float(value) for value in line.split()[1:4])
                 for line in text.splitlines() if line.strip().startswith("vertex")]
        size = [round(max(v[i] for v in verts) - min(v[i] for v in verts), 1)
                for i in range(3)]
        assert size == pytest.approx(rows[stem]["size_mm"], abs=0.05), stem


def test_the_view_lists_exactly_the_files_the_run_wrote(block, written):
    from hornflow.app import view as V
    from hornflow.manufacturing.portable import report

    portable = json.loads(json.dumps({"skeleton": block, "build": {},
                                      "pieces": [], "mouth_options": []}))
    view = V.build_view({"portable": portable, "validation": {}})
    downloads = view["downloads"]["skeleton"]
    files = block["files"]

    assert [row["href"] for row in downloads["dxf"]] == ["/" + path
                                                          for path in files["dxf"]]
    assert downloads["csv"]["href"] == "/" + files["csv"]
    assert [row["href"] for row in downloads["stl"]] == ["/" + path
                                                          for path in files["stl"]]
    assert downloads["boards"] == len(downloads["dxf"])
    for row in downloads["dxf"] + downloads["stl"]:
        assert (written / row["href"].lstrip("/")).is_file(), row


def test_a_run_without_the_skeleton_block_offers_no_skeleton_files():
    from hornflow.app import view as V

    view = V.build_view({"portable": {"build": {}, "pieces": []}, "validation": {}})
    downloads = (view.get("downloads") or {})

    assert "skeleton" not in downloads
