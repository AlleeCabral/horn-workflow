"""The portable run folder and the Results-tab block (D14, Task 4)."""

from __future__ import annotations

import csv
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from ...domain.geometry import Centreline
from ...physics.oracles import ONE_D_NOTE
from .. import exporters, meshbuild
from . import mouth_ground, mouth_size, pieces
from .build_section import build_rect
from .transformer import PANEL_DENSITY

CORNERS_NOTE = "corners sharp, area law identical to the master"
PIECE_COLUMNS = ("name", "variant", "area_m2", "sheet_thickness_mm",
                 "sheet_mass_kg", "bbox_width_mm", "bbox_height_mm", "note")
MOUTH_COLUMNS = ("area_m2", "width_m", "height_m", "flare_fc_hz",
                 "spl_60_hz", "spl_65_hz", "spl_80_hz", "spl_100_hz",
                 "spl_150_hz", "mean_db_60_200", "mean_db_60_70",
                 "ripple_db_60_200", "ground_spl_60_hz", "ground_spl_65_hz",
                 "ground_spl_80_hz", "ground_spl_100_hz", "ground_spl_150_hz",
                 "ground_mean_db_60_200", "ground_mean_db_60_70",
                 "ground_ripple_db_60_200", "delta_db_vs_brief",
                 "ground_delta_db_vs_brief", "evidence")


def split_m(params, master) -> float:
    split_mm = params.portable.split_mm
    return (float(split_mm) * 1e-3 if split_mm is not None
            else 0.5 * float(master.length))


def piece_rows(master, split: float, variant: str, thickness_mm: float,
               material: str) -> list:
    """The piece list for one variant, with the sheet-only mass."""
    density = PANEL_DENSITY.get(material, PANEL_DENSITY["polycarbonate_uv"])
    rows = []
    for part in pieces.mouth_pieces(master, split, variant):
        area = float(part.area_m2)
        rows.append({
            "name": part.name,
            "variant": variant,
            "area_m2": round(area, 4),
            "sheet_thickness_mm": float(thickness_mm),
            "sheet_mass_kg": round(area * float(thickness_mm) * 1e-3 * density, 3),
            "bbox_width_mm": round(float(part.bbox_mm[0]), 0),
            "bbox_height_mm": round(float(part.bbox_mm[1]), 0),
            "note": "ribs not included",
        })
    return rows


def portable_block(params, master) -> dict:
    """The Results-tab block: the configured pieces and the mouth-size table."""
    split = split_m(params, master)
    variant = params.portable.variant
    rows = piece_rows(master, split, variant,
                      params.manufacturing.panel_thickness_mm,
                      params.manufacturing.panel_material)
    options = []
    for option in mouth_size.mouth_options(params, length_m=master.length):
        row = asdict(option)
        row["spl_db"] = {f"{int(freq)}": value
                         for freq, value in option.spl_db.items()}
        row["ground_spl_db"] = {f"{int(freq)}": value
                                for freq, value in option.ground_spl_db.items()}
        options.append(row)
    return {
        "variant": variant,
        "split_mm": round(split * 1e3, 1),
        "pieces": rows,
        "mouth_options": options,
        "mouth_3d": mouth_ground.block(),
        "corners_note": CORNERS_NOTE,
        "one_d_note": ONE_D_NOTE,
        "evidence": "ANALYTICAL_ESTIMATE",
        "mouth_evidence": "ONE_D_SIMULATION",
        "evidence_note": "sizes and masses: estimate; mouth SPL: 1-D model",
    }


def _write_csv(path: Path, columns, rows) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(columns)
        for row in rows:
            writer.writerow([row.get(column, "") for column in columns])
    return path


def _mouth_rows(params, master) -> list:
    rows = []
    for option in mouth_size.mouth_options(params, length_m=master.length):
        row = {column: getattr(option, column, "")
               for column in MOUTH_COLUMNS if hasattr(option, column)}
        for frequency, value in option.spl_db.items():
            row[f"spl_{int(frequency)}_hz"] = value
        for frequency, value in option.ground_spl_db.items():
            row[f"ground_spl_{int(frequency)}_hz"] = value
        rows.append(row)
    return rows


def _throat_candidate(first, second):
    centreline = Centreline(np.array([[0.0, 0.0, first.s], [0.0, 0.0, second.s]]))
    return SimpleNamespace(centreline=centreline, sections=[first, second])


def write_run_folder(out_dir, params, master, wall_mm: float = 18.0) -> dict:
    """Write ``portable/`` under ``out_dir`` and return its relative paths."""
    root = Path(out_dir) / "portable"
    split = split_m(params, master)
    thickness = params.manufacturing.panel_thickness_mm
    material = params.manufacturing.panel_material
    rows = []
    for variant in ("ls", "flat-sheets"):
        folder = root / variant
        folder.mkdir(parents=True, exist_ok=True)
        for part in pieces.mouth_pieces(master, split, variant):
            polylines = [(f"{part.name}-{index + 1}",
                          np.asarray(pattern.outline_mm, dtype=float))
                         for index, pattern in enumerate(part.patterns)]
            exporters.write_dxf(polylines, folder / f"{part.name}.dxf",
                                layer=part.name)
        rows += piece_rows(master, split, variant, thickness, material)
    _write_csv(root / "pieces.csv", PIECE_COLUMNS, rows)
    _write_csv(root / "mouth_options.csv", MOUTH_COLUMNS,
               _mouth_rows(params, master))

    throat = root / "throat"
    throat.mkdir(parents=True, exist_ok=True)
    sections = pieces.throat_sections(master, split)
    for index in range(len(sections) - 1):
        candidate = _throat_candidate(sections[index], sections[index + 1])
        mesh = meshbuild.shell_mesh(candidate, wall_mm=wall_mm, k=4)
        exporters.write_stl(mesh, throat / f"throat_{index + 1}.stl",
                            f"throat_{index + 1}")

    width, height = build_rect(master, split)
    return {
        "dir": "portable",
        "pieces_csv": "portable/pieces.csv",
        "mouth_options_csv": "portable/mouth_options.csv",
        "dxf": [f"portable/{variant}/{name}.dxf"
                for variant in ("ls", "flat-sheets")
                for name in (("ne", "nw", "sw", "se") if variant == "ls"
                             else ("top", "bottom", "left", "right"))],
        "stl": [f"portable/throat/throat_{index + 1}.stl"
                for index in range(len(sections) - 1)],
        "split_mm": round(split * 1e3, 1),
        "mouth_mm": [round(float(width) * 1e3, 1), round(float(height) * 1e3, 1)],
    }
