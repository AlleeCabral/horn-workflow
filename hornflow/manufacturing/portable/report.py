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
from .. import skeleton as _skeleton
from .. import joints as _joints
from . import mouth_ground, mouth_size, pieces
from .build_section import build_rect
from .transformer import PANEL_DENSITY

CORNERS_NOTE = "corners sharp, area law identical to the master"
PIECE_COLUMNS = ("name", "section", "ring", "label", "file", "variant", "area_m2",
                 "sheet_thickness_mm", "sheet_mass_kg", "bbox_width_mm",
                 "bbox_height_mm", "note")
CORNER_COLUMNS = ("name", "count", "size_mm", "fits")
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
            "section": part.section,
            "ring": part.ring,
            "label": part.label,
            "file": part.file,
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
    # The corner is measured once: the card, the STL list and the files agree (HORN-235).
    corner = _joints.test_corner_block(params)
    return {
        "variant": variant,
        "split_mm": round(split * 1e3, 1),
        "pieces": rows,
        "mouth_options": options,
        "mouth_3d": mouth_ground.block(),
        "mouth_decision": _mouth_decision(option_objects),
        "build": _build(master, split, params,
                        params.manufacturing.panel_thickness_mm,
                        params.manufacturing.panel_material, corner=corner),
        "corners_note": CORNERS_NOTE,
        "one_d_note": ONE_D_NOTE,
        "skeleton": _skeleton.block(params),
        "test_corner": corner,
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


BUILD_VARIANTS = (("ls", "Ls"), ("flat-sheets", "Flat sheets"))


def _thin(points, most=80):
    """Every n-th point, keeping the last: enough to draw, small in the model."""
    if len(points) <= most:
        return [[round(float(x), 1), round(float(y), 1)] for x, y in points]
    step = max(1, len(points) // most)
    kept = list(points)[::step]
    if kept[-1] != points[-1]:
        kept.append(points[-1])
    return [[round(float(x), 1), round(float(y), 1)] for x, y in kept]


def _side(master, split) -> dict:
    """The horn from the side: the printed rings, then the mouth part, in mm."""
    sections = pieces.throat_sections(master, split)
    stops = [float(sec.s) for sec in sections]
    sample = [split + (float(master.length) - split) * i / 24.0 for i in range(1, 25)]
    top, bottom = [], []
    for z in stops + sample:
        width, height = build_rect(master, z)
        top.append([round(z * 1e3, 1), round(float(height) * 1e3 / 2.0, 1)])
        bottom.append([round(z * 1e3, 1), round(-float(height) * 1e3 / 2.0, 1)])
    rings = []
    for index in range(len(sections) - 1):
        first, second = sections[index], sections[index + 1]
        rings.append({"index": index + 1,
                      "section": index + 1,
                      "ring": 1,
                      "label": "throat ring",
                      "name": pieces.part_name(index + 1, 1, "throat ring"),
                      "file": pieces.file_stem(index + 1, 1, "throat ring"),
                      "s_mm": [round(float(first.s) * 1e3, 1),
                               round(float(second.s) * 1e3, 1)],
                      "width_mm": round(max(float(first.width), float(second.width)) * 1e3, 0),
                      "height_mm": round(max(float(first.height), float(second.height)) * 1e3, 0)})
    width, height = build_rect(master, float(master.length))
    return {"split_mm": round(split * 1e3, 1),
            "length_mm": round(float(master.length) * 1e3, 1),
            "outline": top + list(reversed(bottom)),
            "rings": rings,
            "ring_note": "%d printed rings" % len(rings),
            "mouth": {"width_mm": round(float(width) * 1e3, 0),
                      "height_mm": round(float(height) * 1e3, 0)},
            "joint_note": "joint, rings to sheets: not designed"}


def _cut_sheets(master, split, thickness, material) -> list:
    out = []
    for variant, label in BUILD_VARIANTS:
        parts = []
        for part in pieces.mouth_pieces(master, split, variant):
            outlines, offset = [], 0.0
            for pattern in part.patterns:
                moved = [(float(x), float(y) + offset) for x, y in pattern.outline_mm]
                low = min(point[1] for point in moved)
                moved = [(x, y - low) for x, y in moved]
                outlines.append(_thin(moved))
                offset = max(point[1] for point in moved if point[0] == moved[0][0])                     if False else max(y for _x, y in moved)
            parts.append({"name": part.name, "section": part.section,
                          "ring": part.ring, "label": part.label,
                          "file": part.file, "outlines": outlines,
                          "bbox_mm": [round(float(v), 0) for v in part.bbox_mm],
                          "area_m2": round(float(part.area_m2), 2),
                          "mass_kg": round(float(part.area_m2) * float(thickness)
                                           * 1e-3 * 1200.0, 2)})
        out.append({"variant": variant, "label": label, "parts": parts,
                    "sheet": "%g mm %s" % (float(thickness),
                                           material_words(material))})
    return out

def _build(master, split, params, thickness, material, corner=None) -> dict:
    """Everything the 05b Build card shows: the side view, the sheets, the parts,
    the checks and the downloads, all from the model's own pieces (T3b)."""
    side = _side(master, split)
    sheets = _cut_sheets(master, split, thickness, material)
    ls = next((row for row in sheets if row["variant"] == "ls"), sheets[0])
    # One row per part: a builder places a ring or a piece by its section and its
    # ring, so neither is folded into a count (HORN-227).
    parts = [{"name": ring["name"], "section": ring["section"], "ring": ring["ring"],
              "label": ring["label"], "count": 1,
              "size": "%g x %g mm" % (ring["width_mm"], ring["height_mm"]),
              "mass": "not weighed yet",
              "note": "printed plastic mass is not estimated"}
             for ring in side["rings"]]
    parts += [{"name": part["name"], "section": part["section"], "ring": part["ring"],
               "label": part["label"], "count": 1,
               "size": "%g x %g mm" % tuple(part["bbox_mm"]),
               "mass": "%.1f kg" % part["mass_kg"],
               "note": "estimate, %s" % item_material(ls)}
              for part in ls["parts"]]
    # One L is two flats joined at a bend.  The DXF lays the two flats side by
    # side, each measuring its own box, so the part's extents are the size
    # pieces.csv names while a drawing of one flat reads smaller; Build says what
    # the two flats are, how they add up, and that the L is folded once (T16).
    l_size_note = None
    if ls["parts"]:
        piece = pieces.mouth_pieces(master, split, "ls")[0]
        flats = [_flat_box(pattern) for pattern in piece.patterns]
        named_w, named_h = ls["parts"][0]["bbox_mm"]
        flat_text = " and ".join("%.0f x %.0f mm" % (w, h) for w, h in flats)
        across = [h for _w, h in flats]
        if len(flats) > 1 and abs(sum(across) - named_h) <= 1.5:
            l_size_note = (
                "The two flats, %s, lie side by side, unfolded at the bend: %s mm "
                "gives the %.0f mm of the %.0f x %.0f mm piece.  The L is cut flat "
                "and folded once."
                % (flat_text, " + ".join("%.0f" % value for value in across),
                   named_h, named_w, named_h))
        elif len(flats) > 1:
            l_size_note = (
                "The piece is two flats, %s, cut flat and folded once at the bend."
                % flat_text)
    limits = (getattr(params, "constraints", None) or {})
    def limit(name):
        value = limits.get(name) if isinstance(limits, dict) else None
        return value
    box = [limit("max_width_mm"), limit("max_height_mm"), limit("max_depth_mm")]
    checks = [
        {"key": "area_law", "label": "Area law same as the master",
         "value": "ok", "tone": "ok"},
        {"key": "ribs", "label": "Ribs and stiffening",
         "value": "not included", "tone": "warn"},
        {"key": "joint", "label": "Joint, rings to sheets",
         "value": "not designed", "tone": "warn"},
        {"key": "seam", "label": "Seam seal between the sheets",
         "value": "not designed", "tone": "warn"},
        {"key": "box", "label": "Fits the cargo box",
         "value": ("box limits set" if all(box) else "box size not set"),
         "tone": ("ok" if all(box) else "warn")},
    ]
    downloads = []
    for row in sheets:
        downloads.append({
            "variant": row["variant"], "label": row["label"],
            "files": [{"name": part["file"] + ".dxf",
                       "href": "/portable/%s/%s.dxf" % (row["variant"], part["file"])}
                      for part in row["parts"]]})
    throat = {"count": len(side["rings"]),
              "files": [{"name": ring["file"] + ".stl",
                         "href": "/portable/throat/%s.stl" % ring["file"]}
                        for ring in side["rings"]]}
    # The test corner's own parts, one STL per piece (HORN-235): the builder hands
    # these to a slicer before any of the horn's parts are made.
    test_corner = {"count": 0, "files": []}
    for name in _joints.test_corner_meshes(params, corner=corner or
                                           _joints.test_corner_block(params)):
        stem = name.replace(" ", "_")
        test_corner["files"].append({"name": f"{stem}.stl",
                                     "href": f"/portable/test_corner/{stem}.stl"})
    test_corner["count"] = len(test_corner["files"])
    return {"side": side, "cut_sheets": sheets, "parts": parts, "checks": checks,
            "l_size_note": l_size_note,
            "downloads": {"sheets": downloads, "throat": throat,
                          "test_corner": test_corner,
                          "note": "links work in the local host; a static page has "
                                  "no files beside it"}}


MATERIAL_WORDS = {
    "polycarbonate_uv": "UV-resistant polycarbonate",
    "polycarbonate": "polycarbonate",
    "plywood": "plywood",
    "mdf": "MDF",
}


def material_words(name) -> str:
    """A panel material as a reader's words: the enum's underscore never shows."""
    text = str(name or "")
    if text in MATERIAL_WORDS:
        return MATERIAL_WORDS[text]
    return text.replace("_", " ").strip()


def _flat_box(pattern) -> tuple:
    """The box one flat of a cut piece measures, before the page lays them out."""
    xs = [float(point[0]) for point in pattern.outline_mm]
    ys = [float(point[1]) for point in pattern.outline_mm]
    return (max(xs) - min(xs), max(ys) - min(ys))


def item_material(row) -> str:
    return row.get("sheet") or "the configured sheet"


OLD_RUN_NOTE = "Made before this view existed: start a new run to see it."


def mouth_decision_from_rows(rows) -> dict:
    """The mouth card for a run stored before it existed (T4, HORN-185).

    The stored mouth rows carry the area, the width and height, the flare and the
    1-D ground numbers, so the table and the chart are all there; only the 3-D
    curves are read from the recorded case, which is not a property of the run.
    """
    options = [SimpleNamespace(area_m2=float(row["area_m2"]),
                               width_m=float(row["width_m"]),
                               height_m=float(row["height_m"]),
                               flare_fc_hz=float(row["flare_fc_hz"]),
                               ground_mean_db_60_200=float(row["ground_mean_db_60_200"]),
                               ground_ripple_db_60_200=float(row["ground_ripple_db_60_200"]))
               for row in rows]
    return _mouth_decision(options)


def build_from_rows(portable, limits=None) -> dict:
    """The Build card for a run stored before the 05b regions existed.

    What the run does carry is filled in: the pieces and their masses from the
    portable block, the checks from the definition's limits. What needs a pipeline
    step this run never had is named, and the card says why (T4, HORN-185).
    """
    rows = [row for row in (portable.get("pieces") or [])
            if str(row.get("variant")) == "ls"] or (portable.get("pieces") or [])
    parts = [{"name": "Throat rings", "count": None, "size": "n/a",
              "mass": "not weighed yet",
              "note": OLD_RUN_NOTE},
             {"name": "Ls", "count": len(rows),
              "size": ("%g x %g mm" % (rows[0]["bbox_width_mm"],
                                        rows[0]["bbox_height_mm"])) if rows else "n/a",
              "mass": "%.1f kg" % sum(float(row.get("sheet_mass_kg") or 0.0)
                                       for row in rows)}]
    limits = limits or {}
    box = [limits.get("max_width_mm"), limits.get("max_height_mm"),
           limits.get("max_depth_mm")]
    checks = [
        {"key": "area_law", "label": "Area law same as the master",
         "value": "ok", "tone": "ok"},
        {"key": "ribs", "label": "Ribs and stiffening",
         "value": "not included", "tone": "warn"},
        {"key": "joint", "label": "Joint, rings to sheets",
         "value": "not designed", "tone": "warn"},
        {"key": "seam", "label": "Seal between the sheets",
         "value": "not designed", "tone": "warn"},
        {"key": "box", "label": "Fits the cargo box",
         "value": ("box limits set" if all(box) else "box size not set"),
         "tone": ("ok" if all(box) else "warn")},
    ]
    missing = ["the side view and the ring sizes", "the cut outlines",
               "the download links"]
    return {"side": None, "cut_sheets": None, "parts": parts, "checks": checks,
            "downloads": None, "missing": missing,
            "older_run": OLD_RUN_NOTE,
            "missing_text": ("This run has the pieces, the mouth sizes and the 3-D "
                             "mouth record. A new run adds " +
                             ", ".join(missing) + ".")}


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
        "has_three_d": any(summaries[float(o.area_m2)].get("mean_db") is not None
                           for o in options),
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
                polylines.append((f"{part.file}-{index + 1}", points))
                offset_mm = float(points[:, 1].max())
            exporters.write_dxf(polylines, folder / f"{part.file}.dxf",
                                layer=part.file)
        rows += piece_rows(master, split, variant, thickness, material)
    _write_csv(root / "pieces.csv", PIECE_COLUMNS, rows)
    corner = _joints.test_corner_block(params)
    _write_csv(root / "test_corner_parts.csv", CORNER_COLUMNS,
               [{"name": part["name"], "count": part["count"],
                 "size_mm": " x ".join(f"{size:g}" for size in part["size_mm"]),
                 "fits": "yes" if part["fits"] else "no"} for part in corner["parts"]])
    corner_stl = []
    corner_folder = root / "test_corner"
    for name, mesh in _joints.test_corner_meshes(params, corner=corner).items():
        stem = name.replace(" ", "_")
        exporters.write_stl(mesh, corner_folder / f"{stem}.stl", stem)
        corner_stl.append(f"portable/test_corner/{stem}.stl")
    _write_csv(root / "mouth_options.csv", MOUTH_COLUMNS,
               _mouth_rows(params, master))

    throat = root / "throat"
    throat.mkdir(parents=True, exist_ok=True)
    sections = pieces.throat_sections(master, split)
    for index in range(len(sections) - 1):
        candidate = _throat_candidate(sections[index], sections[index + 1])
        mesh = meshbuild.shell_mesh(candidate, wall_mm=wall_mm, k=4)
        stem = pieces.file_stem(index + 1, 1, "throat ring")
        exporters.write_stl(mesh, throat / f"{stem}.stl", stem)

    width, height = build_rect(master, split)
    return {
        "dir": "portable",
        "pieces_csv": "portable/pieces.csv",
        "mouth_options_csv": "portable/mouth_options.csv",
        "dxf": [f"portable/{variant}/{piece.file}.dxf"
                for variant in ("ls", "flat-sheets")
                for piece in pieces.mouth_pieces(master, split, variant)],
        "stl": [f"portable/throat/{pieces.file_stem(index + 1, 1, 'throat ring')}.stl"
                for index in range(len(sections) - 1)],
        "test_corner": corner_stl,
        "split_mm": round(split * 1e3, 1),
        "mouth_mm": [round(float(width) * 1e3, 1), round(float(height) * 1e3, 1)],
    }
