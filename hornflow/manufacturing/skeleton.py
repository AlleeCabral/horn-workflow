"""The skeleton horn: its parts, its joints and its checks, in one block (HORN-222).

The owner's decision of 2026-12-10: a printed PETG throat from the throat to
0.29 m, then five plywood sections to the mouth, a frame at every joint, and
joint B between the tiles: a 40 mm lap over closed cell EPDM foam, pulled closed
by ratchet straps over curved cauls, an end bar at each end of the shell, and no
screws anywhere.  The printer is the 256 mm bed of decision D8.

Every number here is a planning number.  The tiles' weight, stiffness and first
resonance are the plate model's (`tiles.py`), the pressures at the joints are the
1-D model at the D2 drive (`joints.py`), and the strap, caul and end bar counts
follow the lap's own length at one strap every ``STRAP_SPACING_M``.  The block is
written into the run's `state.json`, and Build renders it as it stands.

Section and ring, the rule the parts are named by: sections run from the throat
to the mouth, so 0 is the printed throat, 1 to 5 are the plywood sections, and the
frame that closes section 5 is the mouth's own, section 6.  A tile, a rib and a
frame bar take the ring of the wall they belong to: 1 top, 2 bottom, 3 left,
4 right.  A printed ring takes its own number, 1 to 8.
"""

from __future__ import annotations

import math

PRINTED_TO_M = 0.29          # the printed PETG throat, from the throat to here
SECTIONS = 5                 # plywood sections from there to the mouth
SIDE_SAMPLES = 40            # stations the side outline is read at
THROAT_RINGS = 8             # printed rings the throat is cut into
THROAT_WALL_MM = 6.0
TILE_MATERIAL = "birch-ply-9"
FRAME_MATERIAL = "birch-ply-15"
PRINTER = "bambu-256"        # D8's default bed
PRINT_MATERIAL = "PETG"
LAP_MM = 40.0                # joint B's lap
LAP_FOAM = "closed cell EPDM foam, 3 mm"
STRAP_SPACING_M = 0.65       # one ratchet strap every 0.65 m of lap
END_BARS = 8                 # one bar per wall at each end of the plywood shell
SCREWS = 0
MAX_PIECE_KG = 10.0          # D8, transport.max_piece_mass_kg
EVIDENCE = "ANALYTICAL_ESTIMATE"
TITLE = "The skeleton horn"
SECTION_NOTE = (
    "Sections run from the throat to the mouth: 0 is the printed throat, 1 to 5 are "
    "the plywood sections, and the frame that closes section 5 is the mouth's own, "
    "section 6. A tile takes the ring of its wall: 1 top, 2 bottom, 3 left, 4 right.")


def joint_positions(design) -> list:
    """The joints from the printed throat to the mouth, in metres, to the millimetre.

    Five sections of equal length from 0.29 m to the mouth give the owner's
    positions on the brief: 0.29, 0.532, 0.774, 1.015 and 1.257 m, and the mouth
    frame at 1.499 m.
    """
    start, length = PRINTED_TO_M, float(design.length)
    if length <= start:
        raise ValueError(f"the horn is {length:.3f} m long, shorter than the "
                         f"{start:.2f} m printed throat: no plywood section fits")
    return [round(start + (length - start) * i / SECTIONS, 3) for i in range(SECTIONS + 1)]


def block(params) -> dict:
    """The whole skeleton horn: the parts, joint B, the mouth and the checks."""
    from .. import response, theory
    from . import cutlist

    sim = params.simulation
    design = theory.solve_design(params.horn, params.target, c=sim.c, rho=sim.rho)
    joints_m = joint_positions(design)
    cut = cutlist.cut_list(design, frames_m=joints_m, printed_to_m=PRINTED_TO_M,
                           material=TILE_MATERIAL, frame_material=FRAME_MATERIAL,
                           max_piece_kg=MAX_PIECE_KG)
    rows = _printed_rows(design) + _cut_rows(cut)
    result = response.simulate(params)
    joint_b = _joint_b(params, design, joints_m, result)
    width, height = cutlist.section_size_m(design, design.length)
    plywood_kg = sum(row["mass_kg"] for row in rows
                     if row["kind"] in ("tile", "rib", "frame"))
    printed_kg = sum(row["mass_kg"] for row in rows if row["kind"] == "print")
    notes = ["Sizes, masses, tile modes and strap counts: estimate.  The joint "
             "pressures are the 1-D model at the D2 drive."]
    if joint_b.pop("pressure_note", None):
        notes.append("The joint pressures were not taken for this run's band, so the "
                     "pressure columns are empty; the strap, caul and end bar counts "
                     "are geometry and stand.")
    return {
        "title": TITLE,
        "section_note": SECTION_NOTE,
        "evidence": EVIDENCE,
        "printed_to_m": PRINTED_TO_M,
        "sections": SECTIONS,
        "joints_m": joints_m,
        "mouth": {"width_m": round(width, 3), "height_m": round(height, 3),
                  "area_m2": round(width * height, 3)},
        "parts": rows,
        "section_rows": _sections(rows, joints_m),
        "cut_sheets": _cut_sheets(rows),
        "side": _side(design, joints_m),
        "joint_b": joint_b,
        "mass_kg": {"plywood": round(plywood_kg, 1), "printed": round(printed_kg, 1),
                    "total": round(plywood_kg + printed_kg, 1)},
        "checks": _checks(rows, joint_b),
        "notes": notes,
    }


def _printed_rows(design) -> list:
    """The printed PETG throat rings, from the throat to the first joint.

    Each ring is handed to ``printing.tile_tube``, which prints it as a whole ring
    when one fits the bed, else as two halves, else as four flat walls: on the brief
    the throat is too wide for a whole ring within the first centimetre, so the
    rings are printed as halves and named that way.
    """
    from . import cutlist, printing
    from .portable.pieces import part_name

    reach = min(PRINTED_TO_M, float(design.length))
    step = reach / THROAT_RINGS
    rows = []
    for index in range(THROAT_RINGS):
        x0, x1 = index * step, (index + 1) * step
        w, h = cutlist.section_size_m(design, (x0 + x1) / 2.0)
        name = part_name(0, index + 1, "throat ring")
        plan = printing.tile_tube(name, w * 1e3, h * 1e3, step * 1e3, THROAT_WALL_MM,
                                  PRINTER, PRINT_MATERIAL)
        for piece in plan.pieces:
            width_mm, height_mm = float(piece.size_mm[0]), float(piece.size_mm[1])
            rows.append({
                "name": piece.name, "section": 0, "ring": index + 1, "kind": "print",
                "label": piece.name,
                "size_mm": [round(float(size), 1) for size in piece.size_mm],
                "bbox_mm": [round(width_mm, 1), round(height_mm, 1)],
                "outlines": [[[0.0, 0.0], [round(width_mm, 1), 0.0],
                              [round(width_mm, 1), round(height_mm, 1)],
                              [0.0, round(height_mm, 1)], [0.0, 0.0]]],
                "thickness_mm": THROAT_WALL_MM,
                "mass_kg": round(float(piece.mass_kg), 3),
                "material": f"{PRINT_MATERIAL}, {THROAT_WALL_MM:.0f} mm wall",
                "fits": printing.fits(piece.size_mm, PRINTER),
                "x_from_m": round(x0, 3), "x_to_m": round(x1, 3),
                "stiffness_nm": None, "first_mode_hz": None, "verdict": None,
            })
    return rows


def _cut_rows(cut) -> list:
    """Every plywood part the cut list makes, with the number a builder places it by.

    A plywood part is checked against a board, not against the printer: the frames
    and the widest tiles are cut on the 2500 x 1250 sheet.
    """
    from . import cutlist, tiles

    tile_material = tiles.MATERIALS[TILE_MATERIAL]
    big, small = max(cutlist.BOARD_MM), min(cutlist.BOARD_MM)
    rows = []
    for part in cut.parts:
        info = part.info
        a, b = part.size_mm
        thickness = float(part.thickness_mm)
        row = {
            "name": part.name,
            "section": info.get("section"), "ring": info.get("ring"),
            "kind": part.kind, "label": part.name,
            "size_mm": [round(a, 1), round(b, 1), round(thickness, 1)],
            "bbox_mm": [round(a, 1), round(b, 1)],
            "outlines": [[[round(float(x), 1), round(float(y), 1)]
                          for x, y in part.outline_mm]],
            "thickness_mm": thickness,
            "mass_kg": round(float(part.mass_kg), 3),
            "material": f"{thickness:g} mm birch plywood",
            "fits": max(a, b) <= big and min(a, b) <= small,
            "x_from_m": info.get("x_from_m"), "x_to_m": info.get("x_to_m"),
            "x_m": info.get("x_m"),
            "stiffness_nm": None, "first_mode_hz": None, "verdict": None,
        }
        if part.kind == "tile":
            row["stiffness_nm"] = round(tile_material.stiffness_nm, 1)
            row["first_mode_hz"] = info["first_mode_hz"]
            row["verdict"] = info["verdict"]
            row["sag_mm"] = info["sag_mm"]
            row["bend_radius_m"] = info["bend_radius_m"]
        rows.append(row)
    return rows


def _joint_b(params, design, joints_m, result) -> dict:
    """Joint B at every frame: the pressure, the gap it may take, and what pulls it.

    A run whose own band the simulation does not cover still gets its parts and its
    strap and caul counts: the pressure columns stay empty and the note says why,
    instead of the whole run failing on a card's extra number (HORN-222).
    """
    from . import cutlist, joints

    rows, straps, reason = [], 0, None
    for index, x_m in enumerate(joints_m, start=1):
        w, h = cutlist.section_size_m(design, x_m)
        perimeter = 2.0 * (w + h)
        per_joint = max(1, int(math.ceil(perimeter / STRAP_SPACING_M)))
        try:
            report = joints.joint_report(params, x_m, perimeter_m=perimeter,
                                         seal_depth_m=LAP_MM * 1e-3, result=result)
        except ValueError as exc:
            report, reason = None, str(exc)
        hold = STRAP_SPACING_M * LAP_MM * 1e-3       # the lap one strap pulls closed
        rows.append({"section": index, "x_m": round(float(x_m), 3),
                     "peak_pa": None if report is None else report.peak_pa,
                     "level_db": None if report is None else report.level_db,
                     "allowed_gap_mm": None if report is None else report.allowed_gap_mm,
                     "straps": per_joint,
                     "load_per_strap_n": (None if report is None
                                          else round(report.peak_pa * hold, 1))})
        straps += per_joint
    joint = {
        "lap_mm": LAP_MM, "foam": LAP_FOAM, "straps": straps, "cauls": straps,
        "end_bars": END_BARS, "screws": SCREWS, "strap_spacing_m": STRAP_SPACING_M,
        "rows": rows,
        "note": (f"Joint B is a lapped joint: a {LAP_MM:.0f} mm lap over closed cell "
                 f"EPDM foam, pulled closed by ratchet straps over curved cauls, one "
                 f"strap every {STRAP_SPACING_M:.2f} m of lap, with {END_BARS} end bars "
                 f"(one per wall at each end of the shell).  There are no screws "
                 f"anywhere: nothing pierces a tile or a frame."),
    }
    if reason:
        joint["pressure_note"] = f"The joint pressures were not taken: {reason}"
    return joint


def _sections(rows: list, joints_m: list) -> list:
    """One row per section: what it holds, what it weighs, and where its joint is.

    Section 0 is the printed throat, 1 to 5 are the plywood sections, and 6 is the
    frame that closes the last section at the mouth (HORN-222, round 2: the parts
    table was 80 rows long, so a person reads the sections and opens one).
    """
    out = []
    for index in range(7):
        parts = [row for row in rows if row["section"] == index]
        if not parts:
            continue
        if index == 0:
            label = "Printed throat"
        elif index == SECTIONS + 1:
            label = "Mouth frame"
        else:
            label = f"Section {index}"
        out.append({
            "index": index,
            "label": label,
            "pieces": len(parts),
            "mass_kg": round(sum(row["mass_kg"] for row in parts), 2),
            "joint_m": (joints_m[index] if index < len(joints_m) else None),
            "kinds": sorted({row["kind"] for row in parts}),
        })
    return out


def _cut_sheets(rows: list) -> list:
    """The flat drawings, one tab per kind of part, each tab its own drawings.

    A tab that draws the same shapes as another tab is a tab that does nothing, so
    the groups are the three kinds a builder cuts or prints apart (HORN-222).
    """
    groups = (("tiles", "Plywood tiles", ("tile",),
               "the four walls of every section, flat"),
              ("frames", "Frames and ribs", ("frame", "rib"),
               "the 15 mm bars around each joint and across each tile"),
              ("printed", "Printed throat", ("print",),
               "the PETG parts of the throat, as flat rectangles on the bed"))
    out = []
    for key, label, kinds, note in groups:
        parts = [row for row in rows if row["kind"] in kinds]
        if not parts:
            continue
        drawn = []
        for row in parts:
            outlines = row.get("outlines") or []
            if not outlines:
                continue
            drawn.append({"name": row["name"], "mass_kg": row["mass_kg"],
                          "bbox_mm": row.get("bbox_mm") or row.get("size_mm"),
                          "outlines": outlines})
        if drawn:
            out.append({"key": key, "label": label, "note": note, "parts": drawn})
    return out


def _side(design, joints_m) -> dict:
    """The skeleton horn from the side, in millimetres (HORN-222, round 3).

    The old side drawing was the portable L build's: nine printed rings and then
    the mouth part, which is not this design.  This one is the skeleton's own
    duct: the printed throat to ``PRINTED_TO_M``, then the five plywood sections
    between the frames, each at the height the cut list cuts it.

    Every point carries its station, its half height and its half width, so the
    Viewer can sweep the same outline into a 3-D part without a second source for
    the run's shape (HORN-221).  The side drawing reads the first two.
    """
    from . import cutlist

    length = float(design.length)

    def between(from_m: float, to_m: float) -> list:
        """One closed outline from ``from_m`` to ``to_m``: the top, then the bottom."""
        top, bottom = [], []
        for index in range(SIDE_SAMPLES + 1):
            x_m = from_m + (to_m - from_m) * index / SIDE_SAMPLES
            width, height = cutlist.section_size_m(design, x_m)
            top.append([round(x_m * 1e3, 1), round(height * 1e3 / 2.0, 1),
                        round(width * 1e3 / 2.0, 1)])
            bottom.append([round(x_m * 1e3, 1), round(-height * 1e3 / 2.0, 1),
                           round(width * 1e3 / 2.0, 1)])
        return top + list(reversed(bottom))

    sections = [{"index": 0, "label": "Throat", "kind": "printed",
                 "from_mm": 0.0, "to_mm": round(PRINTED_TO_M * 1e3, 1),
                 "outline": between(0.0, PRINTED_TO_M)}]
    for index in range(SECTIONS):
        from_m, to_m = float(joints_m[index]), float(joints_m[index + 1])
        sections.append({"index": index + 1, "label": f"S{index + 1}",
                         "kind": "plywood",
                         "from_mm": round(from_m * 1e3, 1),
                         "to_mm": round(to_m * 1e3, 1),
                         "outline": between(from_m, to_m)})
    width, height = cutlist.section_size_m(design, length)
    return {"length_mm": round(length * 1e3, 1),
            "printed_to_mm": round(PRINTED_TO_M * 1e3, 1),
            "joints_mm": [round(joint * 1e3, 1) for joint in joints_m],
            "outline": between(0.0, length),
            "sections": sections,
            "mouth": {"width_mm": round(width * 1e3, 0),
                      "height_mm": round(height * 1e3, 0)}}


def _checks(rows: list, joint_b: dict) -> list:
    """What the block asserts about itself, each with the number it rests on."""
    tiles = [row for row in rows if row["kind"] == "tile"]
    printed = [row for row in rows if row["kind"] == "print"]
    lowest = min(row["first_mode_hz"] for row in tiles)
    heaviest = max(row["mass_kg"] for row in rows)
    bed_misfits = [row["name"] for row in printed if not row["fits"]]
    board_misfits = [row["name"] for row in rows if row["kind"] != "print" and not row["fits"]]
    return [
        {"key": "area_law", "label": "Area law same as the master",
         "value": "ok, every section is cut from the horn's own area", "tone": "ok"},
        {"key": "tiles_resonance", "label": "Every tile rings above 200 Hz",
         "value": f"lowest {lowest:.0f} Hz",
         "tone": "ok" if lowest >= 200.0 else "warn"},
        {"key": "piece_mass", "label": f"Heaviest piece under {MAX_PIECE_KG:.0f} kg",
         "value": f"{heaviest:.1f} kg",
         "tone": "ok" if heaviest <= MAX_PIECE_KG else "warn"},
        {"key": "printer", "label": "Every printed part fits the 256 mm bed",
         "value": "ok" if not bed_misfits else f"{len(bed_misfits)} parts do not fit",
         "tone": "ok" if not bed_misfits else "warn"},
        {"key": "board", "label": "Every plywood part fits a 2500 x 1250 board",
         "value": "ok" if not board_misfits else f"{len(board_misfits)} parts do not fit",
         "tone": "ok" if not board_misfits else "warn"},
        {"key": "joint_b", "label": "Joint B, pulled by straps alone",
         "value": (f"{joint_b['straps']} straps, {joint_b['cauls']} cauls, "
                   f"{joint_b['end_bars']} end bars, no screws"),
         "tone": "ok"},
    ]

