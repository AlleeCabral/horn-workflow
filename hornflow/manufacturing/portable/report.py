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
    option_objects = list(mouth_size.mouth_options(params, length_m=master.length))
    options = []
    for option in option_objects:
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
        "mouth_decision": _mouth_decision(option_objects),
        "corners_note": CORNERS_NOTE,
        "one_d_note": ONE_D_NOTE,
        "evidence": "ANALYTICAL_ESTIMATE",
        "mouth_evidence": "ONE_D_SIMULATION",
        "evidence_note": "sizes and masses: estimate; mouth SPL: 1-D model",
    }


THREE_D_LABEL = mouth_ground.LABEL
ONE_D_LABEL = "1-D model"
SERIES_TONES = ("model", "ok", "accent")


def _db(value, digits=1):
    return "n/a" if value is None else f"{value:.{digits}f} dB"


def _cell(text, label=None):
    return {"text": text, "label": label} if label else {"text": text}


def _mouth_decision(options) -> dict:
    """The Build card's mouth table and chart (T3a, HORN-184).

    One column per size, every 3-D number labelled and every 1-D number labelled,
    the low limit and the deepest dip measured from the stored curves.  The model
    ranks nothing and suggests nothing: the owner reads the columns and picks.
    """
    summaries = {float(o.area_m2): mouth_ground.curve_summary(
        mouth_ground.CURVES_HZ, mouth_ground.CURVES.get(float(o.area_m2), []))
        for o in options}
    brief_mean = (summaries[float(options[0].area_m2)]["mean_db"] if options else None)

    def mean_cell(o):
        summary = summaries[float(o.area_m2)]
        mean = summary["mean_db"]
        delta = None if brief_mean is None or mean is None else mean - brief_mean
        text = _db(mean)
        if delta is not None:
            text += " (%+.1f dB to the brief's mouth)" % delta
        return _cell(text, THREE_D_LABEL)

    def limit_cell(o):
        low = summaries[float(o.area_m2)]["low_limit_hz"]
        return _cell("n/a" if low is None else "%.0f Hz" % low, THREE_D_LABEL)

    def dip_text(o):
        s = summaries[float(o.area_m2)]
        if s["dip_hz"] is None:
            return "%.2f m2: no 3-D curve yet" % o.area_m2
        return "%.2f m2: deepest dip %.1f dB at %.0f Hz" % (
            o.area_m2, s["dip_depth_db"], s["dip_hz"])

    rows = [
        {"key": "mouth", "label": "Mouth size (width x height)",
         "cells": [_cell("%.2f x %.2f m" % (o.width_m, o.height_m)) for o in options]},
        {"key": "loudness_3d", "label": "3-D on the ground, mean 60 to 200 Hz",
         "cells": [mean_cell(o) for o in options]},
        {"key": "ripple_3d", "label": "3-D on the ground, ripple 60 to 200 Hz",
         "cells": [_cell(_db(summaries[float(o.area_m2)]["ripple_db"]),
                         THREE_D_LABEL) for o in options]},
        {"key": "low_limit", "label": "Low limit, 3-D (within 6 dB of the mean)",
         "cells": [limit_cell(o) for o in options]},
        {"key": "flare", "label": "Flare",
         "cells": [_cell("%.0f Hz" % o.flare_fc_hz, ONE_D_LABEL) for o in options]},
        {"key": "loudness_1d", "label": "1-D on the ground, mean 60 to 200 Hz",
         "cells": [_cell(_db(o.ground_mean_db_60_200), ONE_D_LABEL)
                   for o in options]},
        {"key": "ripple_1d", "label": "1-D on the ground, ripple 60 to 200 Hz",
         "cells": [_cell(_db(o.ground_ripple_db_60_200), ONE_D_LABEL)
                   for o in options]},
    ]
    series = []
    for index, o in enumerate(options):
        area = float(o.area_m2)
        tone = SERIES_TONES[index % len(SERIES_TONES)]
        series.append({"name": "%.2f m2, 3-D" % area, "kind": "three_d",
                       "area_m2": area, "style": "solid", "tone": tone,
                       "y": list(mouth_ground.CURVES.get(area, []))})
        series.append({"name": "%.2f m2, 1-D" % area, "kind": "one_d",
                       "area_m2": area, "style": "dashed", "tone": tone,
                       "y": list(mouth_ground.CURVES_1D.get(area, []))})
    note = ""
    if len(options) > 1:
        brief_area = float(options[0].area_m2)
        small = float(options[-1].area_m2)
        one_d = (float(options[-1].ground_mean_db_60_200)
                 - float(options[0].ground_mean_db_60_200))
        three_d = summaries[small]["mean_db"] - summaries[brief_area]["mean_db"]
        note = ("Against the brief's mouth: the 1-D ground model says %+.1f dB for the "
                "%.2f m2 mouth, the 3-D check says %+.1f dB. The 1-D model does not "
                "see the ground reflection, so the two disagree." % (one_d, small, three_d))
    return {
        "title": "Mouth size",
        "band_hz": list(mouth_ground.BAND_HZ),
        "columns": [{"area_m2": float(o.area_m2),
                     "label": "%.2f m2" % o.area_m2} for o in options],
        "rows": rows,
        "dips": [dip_text(o) for o in options],
        "note": note,
        "chart": {"f_hz": list(mouth_ground.CURVES_HZ),
                  "band_hz": list(mouth_ground.BAND_HZ), "series": series,
                  "x_label": "Frequency (Hz)",
                  "y_label": "On the ground, gate voltage, 1 m (dB)",
                  "label": "Three 3-D mouth curves and their 1-D ground curves"},
        "labels": {"three_d": THREE_D_LABEL, "one_d": ONE_D_LABEL},
        "select": {"action": "/api/variant",
                   "default_area_m2": float(options[0].area_m2) if options else None,
                   "why": "Saves a new run with this mouth. This run and the brief "
                          "stay as they are."},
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
            # One L is two flats joined at a corner.  The file stacks them, each
            # starting at the origin, so nothing overlaps and the drawing's own
            # extents are the size pieces.csv names (910 x 1299, not 910 x 800).
            polylines = []
            offset_mm = 0.0
            for index, pattern in enumerate(part.patterns):
                points = np.asarray(pattern.outline_mm, dtype=float)
                points = points - points.min(axis=0)
                points = points + np.array([0.0, offset_mm])
                polylines.append((f"{part.name}-{index + 1}", points))
                offset_mm = float(points[:, 1].max())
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
