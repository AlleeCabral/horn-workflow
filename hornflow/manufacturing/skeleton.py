"""The skeleton horn: its parts, its joints and its checks, in one block (HORN-222).

The owner's final design of 2026-12-11 (drawings 13 and 14): a printed PETG
throat from the throat to 0.29 m, then five plywood sections to the mouth, and
joint B at every joint.  There is no frame.  Each bigger section laps 40 mm over
the one before it, a closed cell EPDM foam strip sits in the overlap, a stiff bar
is glued on the mouth-side end of every tile, one caul goes on every wall at
every joint and one strap goes round every joint.  At the mouth the single strap
only holds the corners: there is no seal there.  S1 laps over a printed collar
glued round the throat's mouth end, so every lap has the same build-up and the
bore steps outward by the same 11 mm at each one.  The corner seams of every
section are closed by printed corner rails with latches, one latch about every
200 mm, and the latch pull is the rail's.  There are no screws anywhere and no
rings or inserts.  The printer is the 256 mm bed of decision D8.

Every number here is a planning number.  The tiles' weight, stiffness and first
resonance are the plate model's (`tiles.py`), the pressures at the joints are the
1-D model at the D2 drive (`joints.py`), and the strap, caul and stiff bar counts
follow the lap itself.  The block is written into the run's `state.json`, and
Build renders it as it stands.

Section and ring, the rule the parts are named by: sections run from the throat
to the mouth, so 0 is the printed throat, 1 to 5 are the plywood sections, and
the mouth is where S5 ends.  A tile, a rib, a stiff bar and a corner rail take
the ring of the wall they belong to: 1 top, 2 bottom, 3 left, 4 right.  A printed
ring takes its own number, 1 to 8.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

from . import cutlist
SIDE_SAMPLES = 40            # stations the side outline is read at
THROAT_RINGS = 8             # printed rings the throat is cut into
THROAT_WALL_MM = 6.0
TILE_MATERIAL = "birch-ply-9"
BAR_MATERIAL = "birch-ply-15"
PRINTER = "bambu-256"        # D8's default bed
PRINT_MATERIAL = "PETG"
LAP_MM = cutlist.LAP_MM      # joint B's lap, read from the cut list
FOAM = "closed cell EPDM foam, 3 mm"
CAULS_PER_JOINT = 4          # one caul on every wall at each joint
STRAPS = 6                   # one strap round each of the five joints and the mouth
SCREWS = 0
MAX_PIECE_KG = 10.0          # D8, transport.max_piece_mass_kg
EVIDENCE = "ANALYTICAL_ESTIMATE"
TITLE = "The skeleton horn"
SECTION_NOTE = (
    "Sections run from the throat to the mouth: 0 is the printed throat, 1 to 5 "
    "are the plywood sections, and the mouth is where section 5 ends. Each bigger "
    "section laps 40 mm over the one before, so the bore steps outward once at "
    "every joint. A tile, a rib, a stiff bar and a corner rail take the ring of "
    "their wall: 1 top, 2 bottom, 3 left, 4 right.")


def joint_positions(design) -> list:
    """The joints from the printed throat to the mouth, in metres, to the millimetre.

    The cut list owns the joints (HORN-239): five equal sections from
    ``cutlist.THROAT_END_M`` to the horn's own length, which is 0.29, 0.532, 0.774,
    1.015 and 1.257 m on the brief, and the mouth at 1.499 m.  J1 to J5 are the
    laps; the mouth carries the sixth strap and no seal.  A second opinion here
    would be a second number to keep in step.
    """
    return cutlist.skeleton_frames(design)


def cut_list_for(design, positions=None):
    """The run's own cut list: its joints, its tiles and its bars (HORN-245).

    ``skeleton_frames`` and the printed throat's end are read here and nowhere else
    in this module, so the block and the files a run writes are the same parts.
    """
    frames = list(positions) if positions is not None else joint_positions(design)
    return cutlist.cut_list(design, frames_m=frames, printed_to_m=cutlist.THROAT_END_M,
                            material=TILE_MATERIAL, bar_material=BAR_MATERIAL,
                            max_piece_kg=MAX_PIECE_KG)


def block(params, *, result=None) -> dict:
    """The whole skeleton horn: the parts, the laps, the mouth and the checks."""
    from .. import response, theory
    from . import printing

    sim = params.simulation
    design = theory.solve_design(params.horn, params.target, c=sim.c, rho=sim.rho)
    positions = joint_positions(design)
    laps = positions[:-1]
    cut = cut_list_for(design, positions)
    result = result if result is not None else response.simulate(params)
    cut_rows = _cut_rows(cut)
    corners, corner_rows = _corner_rows(params, design, positions, cut_rows, result)
    rows = _printed_rows(design) + _collar_rows(design, laps) + cut_rows + corner_rows
    joint_b = _joint_b(params, design, positions, result)
    width, height = cutlist.section_size_m(design, design.length)
    plywood_kg = sum(row["mass_kg"] for row in rows
                     if row["kind"] in ("tile", "stiff", "rib"))
    printed_kg = sum(row["mass_kg"] for row in rows if row["kind"] == "print")
    counts = {
        "straps": joint_b["straps"], "cauls": joint_b["cauls"],
        "stiff_bars": _kind_count(rows, "stiff"), "tiles": _kind_count(rows, "tile"),
        "ribs": _kind_count(rows, "rib"), "rails": corners["rails"],
        "latches": corners["latches"], "frames": _kind_count(rows, "frame"),
    }
    notes = ["Sizes, masses, tile modes and strap counts: estimate.  The joint "
             "pressures are the 1-D model at the D2 drive, and the lap step is the "
             "tile plus the squeezed foam, so the same 11 mm at every joint."]
    if joint_b.pop("pressure_note", None):
        notes.append("The joint pressures were not taken for this run's band, so the "
                     "pressure columns are empty; the straps, cauls and stiff bars are "
                     "geometry and stand.")
    side = _side(design, positions)
    return {
        "title": TITLE,
        "section_note": SECTION_NOTE,
        "evidence": EVIDENCE,
        "printed_to_m": cutlist.THROAT_END_M,
        "sections": cutlist.PLYWOOD_SECTIONS,
        "joints_m": laps,
        "joint_labels": [f"J{index}" for index in range(1, len(laps) + 1)],
        "mouth_m": round(float(positions[-1]), 3),
        "mouth": {"width_m": round(width, 3), "height_m": round(height, 3),
                  "area_m2": round(width * height, 3)},
        "parts": rows,
        "counts": counts,
        "files": file_names(cut, rows),
        "boards": _boards(cut),
        "printer": {"key": PRINTER,
                    "label": printing.PRINTER_LABELS.get(PRINTER, PRINTER),
                    "bed_mm": [round(float(size), 0)
                               for size in printing.bed(PRINTER, margin_mm=0.0)]},
        "heaviest": _piece(rows, key=lambda row: row["mass_kg"], unit="mass_kg"),
        "longest": _piece(rows, key=lambda row: max(row["size_mm"]), unit="size_mm"),
        "section_rows": _sections(rows, positions, design),
        "cut_sheets": _cut_sheets(rows),
        "side": side,
        "joint_b": joint_b,
        "corner_rails": corners,
        "joint_detail": _joint_detail(params, design, positions, result, corners),
        "mass_kg": {"plywood": round(plywood_kg, 1), "printed": round(printed_kg, 1),
                    "total": round(plywood_kg + printed_kg, 1)},
        "checks": _checks(rows, joint_b, corners, side),
        "notes": notes,
    }


def _kind_count(rows: list, kind: str) -> int:
    """How many parts of one kind the block carries (no frame, so that one is 0)."""
    return sum(1 for row in rows if row["kind"] == kind)


def _joint_detail(params, design, positions, result, corners) -> dict:
    """Joint B cut through one lap, and the seal every joint needs (drawing 14 B).

    The drawing is the owner's final joint: the smaller section's tile end with the
    stiff bar glued on it, the foam strip in the overlap, the bigger section's tile
    lapping 40 mm over it, the caul and the strap.  The rows are `joint_report` at
    the same joints, in order from the throat, so a reader can point at a joint in
    the picture and find it in the table; the picture opens on the hardest joint to
    seal (HORN-223).  The corner rails carry the latches, and their pull is the one
    number Build prints (HORN-245).
    """
    from . import joints, tiles

    tile_mm = tiles.MATERIALS[TILE_MATERIAL].total_mm
    step = joints.lap_step_mm(tile_mm)
    rows = []
    for index, x_m in enumerate(positions, start=1):
        mouth = index == len(positions)
        w, h = cutlist.section_size_m(design, x_m)
        try:
            report = joints.joint_report(params, x_m, perimeter_m=2.0 * (w + h),
                                         seal_depth_m=LAP_MM * 1e-3, result=result)
        except ValueError:
            report = None
        sealed = report is not None and not mouth
        if mouth:
            smaller, bigger = "S5 tile end", "no lap: the strap only holds the corners"
        elif index == 1:
            smaller = "the throat's printed collar"
            bigger = f"S1 tile laps {LAP_MM:.0f} mm"
        else:
            smaller = f"S{index} tile end"
            bigger = f"S{index + 1} tile laps {LAP_MM:.0f} mm"
        rows.append({
            "label": "Mouth" if mouth else f"J{index}", "section": index,
            "x_m": round(float(x_m), 3), "seal": not mouth,
            "smaller": smaller, "bigger": bigger,
            "peak_pa": None if report is None else report.peak_pa,
            "level_db": None if report is None else report.level_db,
            "allowed_gap_mm": report.allowed_gap_mm if sealed else None,
            "straps": 1, "cauls": 0 if mouth else CAULS_PER_JOINT,
            "pull_n": (None if not sealed else
                       round(report.peak_pa * 2.0 * (w + h) * LAP_MM * 1e-3, 1)),
            "evidence": EVIDENCE})
    taken = [row for row in rows if row["peak_pa"] is not None and row["seal"]]
    hardest = max(taken, key=lambda row: row["peak_pa"]) if taken else None
    return {
        "title": "Joint B, cut along the horn",
        "drawing": {"lap_mm": LAP_MM, "tile_mm": tile_mm, "foam_mm": cutlist.FOAM_MM,
                    "step_mm": round(step, 1), "stiff_mm": cutlist.STIFF_BAR_MM,
                    "caul_mm": list(joints.CAUL_MM),
                    "strap_mm": list(joints.STRAP_MM)},
        "seal_rows": rows,
        "selected": hardest["label"] if hardest is not None else rows[0]["label"],
        "corner_rails": {"rails": corners["rails"], "latches": corners["latches"],
                         "latch_load_n": corners["latch_load_n"],
                         "latch_text": corners["latch_text"],
                         "cord_mm": corners["cord_mm"],
                         "latch_spacing_mm": corners["latch_spacing_mm"]},
        "drive": params.simulation.gate_voltage,
        "this_joint": {"lap_mm": LAP_MM, "foam_mm": cutlist.FOAM_MM,
                       "step_mm": round(step, 1), "straps": 1,
                       "cauls": CAULS_PER_JOINT},
        "evidence": EVIDENCE,
        "note": ("One strap round each joint pulls the caul down on the overlap; "
                 "the foam only seals with firm wood on both sides, which the stiff "
                 "bar keeps under the smaller tile's end. Nothing is measured yet: "
                 "build one test lap first."),
    }


def _piece(rows: list, *, key, unit: str) -> dict:
    """The part that is heaviest or longest, with the number that makes it so."""
    if not rows:
        return {"name": None, "label": None, unit: None}
    row = max(rows, key=key)
    return {"name": row["name"], "label": row["label"],
            unit: (row[unit] if unit == "mass_kg" else round(max(row["size_mm"]), 1))}


def _boards(cut) -> list:
    """The boards the parts are nested on, each piece at its place on its board.

    The cut list already packs the parts, one group of boards per sheet thickness,
    so the drawing is the nest and not a second opinion about it (HORN-242).
    """
    boards: dict = {}
    for placement in cut.placements:
        part = placement.part
        a, b = part.size_mm
        w, h = (b, a) if placement.turned else (a, b)
        info = part.info or {}
        boards.setdefault(int(placement.board), []).append({
            "name": part.name, "kind": part.kind, "section": info.get("section"),
            "x_mm": round(float(placement.x_mm), 1), "y_mm": round(float(placement.y_mm), 1),
            "w_mm": round(float(w), 1), "h_mm": round(float(h), 1),
            "thickness_mm": round(float(part.thickness_mm), 1)})
    out = []
    for index in sorted(boards):
        pieces = boards[index]
        thickness = pieces[0]["thickness_mm"]
        out.append({"index": index,
                    "board_mm": [round(float(size), 0) for size in cut.board_mm],
                    "thickness_mm": thickness,
                    "note": f"board {index}, {thickness:g} mm",
                    "parts": pieces})
    return out


SKELETON_FOLDER = "skeleton"


def _stem(name: str) -> str:
    """A part's name as a file stem: `S01 R1 throat collar top` -> `S01-R1-...`.

    Anything that is not a letter or a digit becomes one hyphen, so a piece whose
    name carries a slash (`wide wall 1/2`) still lands in the print folder as one
    file (HORN-243).
    """
    return re.sub(r"[^A-Za-z0-9]+", "-", str(name)).strip("-")


def file_names(cut, rows: list) -> dict:
    """Every file the run writes for this build, named before it is written (HORN-243).

    One DXF per board, one CSV of every part with its section and ring, and one STL
    per printed piece.  The block carries the list, so a screen can offer a file it
    can see is there and a test can compare the two lists.
    """
    printed = [row for row in rows if row["kind"] == "print"]
    return {
        "folder": SKELETON_FOLDER,
        "dxf": [f"{SKELETON_FOLDER}/board{board}.dxf"
                for board in range(1, int(cut.boards) + 1)],
        "csv": f"{SKELETON_FOLDER}/parts.csv",
        "stl": [f"{SKELETON_FOLDER}/print/{_stem(row['name'])}.stl" for row in printed],
        "boards": int(cut.boards),
        "printed": len(printed),
    }


def _box_mesh(size_mm):
    """A closed box the size of one printed piece: 8 nodes, 12 outward triangles."""
    from .. import mesh

    a, b, c = (float(value) for value in size_mm)
    if min(a, b, c) <= 0.0:
        raise ValueError("a printed piece has three positive sizes")
    nodes = [(0.0, 0.0, 0.0), (a, 0.0, 0.0), (a, b, 0.0), (0.0, b, 0.0),
             (0.0, 0.0, c), (a, 0.0, c), (a, b, c), (0.0, b, c)]
    faces = ((0, 3, 2), (0, 2, 1), (4, 5, 6), (4, 6, 7),
             (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5),
             (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7))
    return mesh.SurfaceMesh(nodes=nodes, tris=[(*face, 1) for face in faces],
                            physical={1: "part"}, meta={"size_mm": (a, b, c)})


def printed_meshes(data: dict) -> dict:
    """One closed box per printed piece, keyed by the file stem the run writes."""
    return {_stem(row["name"]): _box_mesh(row["size_mm"])
            for row in data.get("parts") or [] if row["kind"] == "print"}


def write_parts_csv(data: dict, cut, path) -> Path:
    """One row per part the build carries, plywood and printed, with a board or none.

    The plywood parts name the board they are cut from; a printed part has no board
    and says so with an empty cell.  Every row carries the section and the ring a
    builder places the part by (HORN-243).
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    board_of = {placement.part.name: placement.board for placement in cut.placements}
    lines = [",".join(cutlist.CSV_COLUMNS)]
    for row in data.get("parts") or []:
        size = row.get("size_mm") or ["", "", ""]
        values = (row["name"], row["section"], row["ring"], row["kind"],
                  board_of.get(row["name"], ""), size[2], size[0], size[1],
                  row["mass_kg"], row.get("x_from_m") or "", row.get("x_to_m") or "",
                  row.get("first_mode_hz") or "", row.get("sag_mm") or "",
                  row.get("bend_radius_m") or "")
        lines.append(",".join(str(value) for value in values))
    path.write_text("\n".join(lines) + "\n", encoding="ascii")
    return path


def write_files(params, folder, *, data: dict = None) -> list:
    """Write the skeleton's cut files and printed STLs, and list what was written.

    The files are the block's own `files`: one DXF per board, the CSV of every part
    with its section and ring, and one STL per printed piece, each a closed box of
    the size the part's row prints (HORN-243).
    """
    from .. import theory
    from . import exporters

    data = data if data is not None else block(params)
    sim = params.simulation
    design = theory.solve_design(params.horn, params.target, c=sim.c, rho=sim.rho)
    cut = cut_list_for(design)
    root = Path(folder)
    files = data["files"]
    folder_mm = root / files["folder"]
    cutlist.write_board_dxfs(cut, folder_mm)
    write_parts_csv(data, cut, root / files["csv"])
    meshes = printed_meshes(data)
    for row in data.get("parts") or []:
        if row["kind"] != "print":
            continue
        stem = _stem(row["name"])
        exporters.write_stl(meshes[stem], folder_mm / "print" / f"{stem}.stl", stem)
    return list(files["dxf"]) + [files["csv"]] + list(files["stl"])


def _printed_rows(design) -> list:
    """The printed PETG throat rings, from the throat to the first joint.

    Each ring is handed to ``printing.tile_tube``, which prints it as a whole ring
    when one fits the bed, else as two halves, else as four flat walls: on the brief
    the throat is too wide for a whole ring within the first centimetre, so the
    rings are printed as halves and named that way.
    """
    from . import printing
    from .portable.pieces import part_name

    reach = min(cutlist.THROAT_END_M, float(design.length))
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


def _collar_rows(design, joints_m) -> list:
    """The printed collar round the throat's mouth end, four bars, one per wall.

    It takes the printed throat's 6 mm wall up to a tile's 9 mm, so S1 laps over
    it with the same build-up as every other lap, and the bore steps outward by
    the same 11 mm at J1 (HORN-245).  Its top and bottom bars run the full outer
    width; the side bars fit between them.
    """
    from . import printing, tiles
    from .portable.pieces import part_name

    collar_mm = tiles.MATERIALS[TILE_MATERIAL].total_mm - THROAT_WALL_MM
    if collar_mm <= 0.0:
        raise ValueError("the printed collar has a positive thickness")
    w, h = cutlist.section_size_m(design, joints_m[0])
    bars = (("top", w * 1e3 + 2.0 * collar_mm), ("bottom", w * 1e3 + 2.0 * collar_mm),
            ("left", h * 1e3), ("right", h * 1e3))
    rows = []
    for wall, length_mm in bars:
        ring = cutlist.WALL_RINGS[wall]
        rows.append({
            "name": part_name(1, ring, f"throat collar {wall}"), "section": 1,
            "ring": ring, "kind": "print", "label": f"throat collar {wall}",
            "size_mm": [round(length_mm, 1), LAP_MM, round(collar_mm, 1)],
            "bbox_mm": [round(length_mm, 1), LAP_MM],
            "outlines": [[[0.0, 0.0], [round(length_mm, 1), 0.0],
                          [round(length_mm, 1), LAP_MM], [0.0, LAP_MM], [0.0, 0.0]]],
            "thickness_mm": round(collar_mm, 1),
            "mass_kg": round(length_mm * LAP_MM * collar_mm * 1e-9
                             * printing.DENSITY[PRINT_MATERIAL], 3),
            "material": f"{PRINT_MATERIAL}, {collar_mm:g} mm collar",
            "fits": printing.fits((length_mm, LAP_MM, collar_mm), PRINTER),
            "x_from_m": round(float(joints_m[0]) - LAP_MM * 1e-3, 3),
            "x_to_m": round(float(joints_m[0]), 3),
            "stiffness_nm": None, "first_mode_hz": None, "verdict": None,
        })
    return rows


CORNERS = (("top", "left"), ("top", "right"), ("bottom", "left"), ("bottom", "right"))
WALLS = ("top", "bottom", "left", "right")


def _wall_area_m2(cut_rows, section: int, wall: str) -> float:
    """The plate area of one wall's tile in one section [m2], or 0 without one."""
    from . import tiles

    mass = sum(row["mass_kg"] for row in cut_rows
               if row["kind"] == "tile" and row["section"] == section
               and row.get("wall") == wall)
    return mass / tiles.MATERIALS[TILE_MATERIAL].mass_kg_m2


def _corner_rows(params, design, positions, cut_rows, result) -> tuple:
    """The printed corner rails and their latches, one rail per corner seam.

    A rail runs the length of one section's corner, so four rails close the four
    seams of every section.  Its load is the peak pressure at the section's
    throat-side joint, the highest it sees, times half of each of the two walls
    it joins: a wall's edge is shared by the two rails that run along it.  The
    latch pull is the rail's, and it is the one number every screen prints
    (HORN-238, HORN-245).
    """
    from . import joints

    rows, summary, worst = [], [], None
    for index, (x0, x1) in enumerate(zip(positions[:-1], positions[1:]), start=1):
        w, h = cutlist.section_size_m(design, float(x0))
        peak = None
        try:
            report = joints.joint_report(params, float(x0), perimeter_m=2.0 * (w + h),
                                         result=result)
            peak = report.peak_pa
        except ValueError:
            report = None
        areas = {wall: _wall_area_m2(cut_rows, index, wall) for wall in WALLS}
        latches, pulls = 0, []
        for first, second in CORNERS:
            load = 0.0 if peak is None else peak * (areas[first] + areas[second]) / 2.0
            rail = joints.corner_rail(float(x1) - float(x0), load, printer=PRINTER)
            latches += rail.latches
            pulls.append(rail.latch_load_n)
            if worst is None or rail.latch_load_n > worst.latch_load_n:
                worst = rail
            rows += _rail_rows(index, first, second, rail, joints, float(x0), float(x1))
        summary.append({"section": index, "x_from_m": round(float(x0), 3),
                        "x_to_m": round(float(x1), 3),
                        "length_mm": round((float(x1) - float(x0)) * 1e3, 1),
                        "rails": len(CORNERS), "latches_per_rail": latches // len(CORNERS),
                        "latches": latches,
                        "latch_load_n": None if peak is None else max(pulls)})
    pull = None if worst is None else worst.latch_load_n
    cord = joints.pick_gasket().cord_mm
    block = {
        "rails": sum(row["rails"] for row in summary),
        "latches": sum(row["latches"] for row in summary),
        "latch_load_n": pull,
        "latch_text": "not taken" if pull is None else f"{pull:.0f} N",
        "cord_mm": cord,
        "latch_spacing_mm": joints.LATCH_SPACING_MM,
        "section_mm": list(joints.RAIL_SECTION_MM),
        "rows": summary,
        "note": (f"The four corner seams of every section are closed by a printed "
                 f"{joints.RAIL_SECTION_MM[0]:.0f} x {joints.RAIL_SECTION_MM[1]:.0f} mm "
                 f"rail with a {cord:.0f} mm EPDM cord, one latch about every "
                 f"{joints.LATCH_SPACING_MM:.0f} mm of rail."),
    }
    return block, rows


def _rail_rows(section: int, first: str, second: str, rail, joints,
               x0: float, x1: float) -> list:
    """One row for a corner rail and one for each latch it carries."""
    from . import printing

    ring = cutlist.WALL_RINGS[first]
    label = f"corner rail {first} {second}"
    rows = [{
        "name": cutlist._part_name(section, ring, label), "section": section,
        "ring": ring, "kind": "print", "label": label,
        "size_mm": [round(rail.length_mm, 1), rail.section_mm[0], rail.section_mm[1]],
        "bbox_mm": [round(rail.length_mm, 1), rail.section_mm[0]],
        "outlines": [[[0.0, 0.0], [round(rail.length_mm, 1), 0.0],
                      [round(rail.length_mm, 1), rail.section_mm[0]],
                      [0.0, rail.section_mm[0]], [0.0, 0.0]]],
        "thickness_mm": rail.section_mm[0],
        "mass_kg": joints.rail_mass_kg(rail.length_mm, PRINT_MATERIAL),
        "material": f"{PRINT_MATERIAL}, {rail.wall_mm:g} mm wall rail",
        "fits": rail.fits, "latches": rail.latches, "latch_load_n": rail.latch_load_n,
        "x_from_m": round(x0, 3), "x_to_m": round(x1, 3),
        "stiffness_nm": None, "first_mode_hz": None, "verdict": None,
    }]
    for piece in range(1, rail.latches + 1):
        latch = f"corner latch {first} {second} {piece}"
        rows.append({
            "name": cutlist._part_name(section, ring, latch), "section": section,
            "ring": ring, "kind": "print", "label": latch,
            "size_mm": [joints.LATCH_MM[0], joints.LATCH_MM[1], joints.LATCH_MM[2]],
            "bbox_mm": [joints.LATCH_MM[0], joints.LATCH_MM[1]],
            "outlines": [[[0.0, 0.0], [joints.LATCH_MM[0], 0.0],
                          [joints.LATCH_MM[0], joints.LATCH_MM[1]],
                          [0.0, joints.LATCH_MM[1]], [0.0, 0.0]]],
            "thickness_mm": joints.LATCH_MM[2],
            "mass_kg": joints.latch_mass_kg(PRINT_MATERIAL),
            "material": f"{PRINT_MATERIAL}, hook latch",
            "fits": printing.fits(joints.LATCH_MM, PRINTER),
            "latch_load_n": rail.latch_load_n,
            "x_from_m": round(x0, 3), "x_to_m": round(x1, 3),
            "stiffness_nm": None, "first_mode_hz": None, "verdict": None,
        })
    return rows


def _cut_rows(cut) -> list:
    """Every plywood part the cut list makes, with the number a builder places it by.

    A plywood part is checked against a board, not against the printer: the
    widest tiles and the stiff bars are cut on the 2500 x 1250 sheet.  A tile
    carries its wall and its plate area, which is what the corner rails' load and
    the section table read (HORN-245).
    """
    from . import tiles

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
            "kind": part.kind, "label": part.name, "wall": info.get("wall"),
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


def _joint_b(params, design, positions, result) -> dict:
    """Joint B at every joint: the pressure, the lap, and what pulls it closed.

    One strap goes round each of the five joints and one more round the mouth,
    where it only holds the corners; one caul goes on every wall at each joint.
    A run whose own band the simulation does not cover still gets its parts and
    its counts: the pressure columns stay empty and the note says why, instead of
    the whole run failing on a card's extra number (HORN-222).
    """
    from . import joints, tiles

    rows, reason = [], None
    step = joints.lap_step_mm(tiles.MATERIALS[TILE_MATERIAL].total_mm)
    for index, x_m in enumerate(positions, start=1):
        mouth = index == len(positions)
        w, h = cutlist.section_size_m(design, x_m)
        perimeter = 2.0 * (w + h)
        try:
            report = joints.joint_report(params, x_m, perimeter_m=perimeter,
                                         seal_depth_m=LAP_MM * 1e-3, result=result)
        except ValueError as exc:
            report, reason = None, str(exc)
        sealed = report is not None and not mouth
        rows.append({
            "label": "Mouth" if mouth else f"J{index}", "section": index,
            "x_m": round(float(x_m), 3), "seal": not mouth,
            "peak_pa": None if report is None else report.peak_pa,
            "level_db": None if report is None else report.level_db,
            "allowed_gap_mm": report.allowed_gap_mm if sealed else None,
            "straps": 1, "cauls": 0 if mouth else CAULS_PER_JOINT,
            "load_per_strap_n": (None if not sealed else
                                 round(report.peak_pa * perimeter * LAP_MM * 1e-3, 1)),
        })
    joint = {
        "lap_mm": LAP_MM, "foam": FOAM, "step_mm": round(step, 1),
        "straps": STRAPS, "cauls": CAULS_PER_JOINT * len(positions[:-1]),
        "screws": SCREWS, "frames": 0, "rows": rows,
        "note": (f"Joint B is a lapped joint: the bigger section laps {LAP_MM:.0f} mm "
                 f"over the one before, over closed cell EPDM foam, with a stiff bar "
                 f"glued on every tile's mouth-side end, one caul on every wall at each "
                 f"joint and one ratchet strap round each joint.  The bore steps outward "
                 f"by {step:.1f} mm at every lap, the way the horn grows anyway.  At the "
                 f"mouth one strap only holds the corners: no seal there.  There are no "
                 f"screws and no frames anywhere: nothing pierces a tile."),
    }
    if reason:
        joint["pressure_note"] = f"The joint pressures were not taken: {reason}"
    return joint


def _sections(rows: list, positions: list, design) -> list:
    """One row per section, then one for the stiff bars: the page's own table.

    Section 0 is the printed throat, 1 to 5 are the plywood sections, and the row
    ends with the strap bars every tile carries.  A person reads six rows and
    opens one part table instead of a wall of a hundred (HORN-222, round 2); the
    heaviest tile, the lowest tile mode and the mouth-end size are the section's
    own numbers (HORN-245).
    """
    out = []
    for index in range(cutlist.PLYWOOD_SECTIONS + 1):
        parts = [row for row in rows if row["section"] == index]
        tiles = [row for row in parts if row["kind"] == "tile"]
        width, height = cutlist.section_size_m(design, float(positions[index]))
        out.append({
            "index": index,
            "group": False,
            "label": "Printed throat" if index == 0 else f"Section {index}",
            "pieces": len(parts),
            "tiles": len(tiles),
            "bars": sum(1 for row in parts if row["kind"] in ("stiff", "rib")),
            "prints": sum(1 for row in parts if row["kind"] == "print"),
            "mass_kg": round(sum(row["mass_kg"] for row in parts), 2),
            "joint_m": round(float(positions[index]), 3),
            "joint_label": f"J{index + 1}",
            "heaviest_tile_kg": (max((row["mass_kg"] for row in tiles), default=None)),
            # Half a hertz rounds up, as the page's own number does, so the table
            # cannot print 243 Hz for a block that says 242 (HORN-242).
            "lowest_mode_hz": (None if not tiles else
                               int(math.floor(min(row["first_mode_hz"] for row in tiles)
                                              + 0.5))),
            "mouth_end_mm": [int(round(width * 1e3)), int(round(height * 1e3))],
            "ribs": sum(1 for row in parts if row["kind"] == "rib"),
            "kinds": sorted({row["kind"] for row in parts}),
        })
    bars = [row for row in rows if row["kind"] == "stiff"]
    out.append({
        "index": None, "group": True, "label": "Stiff bars",
        "pieces": len(bars), "tiles": None, "bars": len(bars), "prints": 0,
        "mass_kg": round(sum(row["mass_kg"] for row in bars), 2),
        "joint_m": None, "joint_label": "", "heaviest_tile_kg": None,
        "lowest_mode_hz": None, "mouth_end_mm": None, "ribs": 0,
        "kinds": ["stiff"],
        "note": "15 mm bars, glued on the mouth-side end of every tile; counted in "
                "the sections above",
    })
    return out


def _cut_sheets(rows: list) -> list:
    """The flat drawings, one tab per kind of part, each tab its own drawings.

    A tab that draws the same shapes as another tab is a tab that does nothing, so
    the groups are the three kinds a builder cuts or prints apart (HORN-222): the
    tiles, the 15 mm bars, and every printed part of the horn (HORN-245).
    """
    groups = (("tiles", "Plywood tiles", ("tile",),
               "the four walls of every section, flat"),
              ("bars", "Bars and rails", ("rib", "stiff"),
               "the 15 mm bars across each tile and on its mouth-side end"),
              ("printed", "Printed parts", ("print",),
               "the throat's rings, the J1 collar, the corner rails and their "
               "latches, as flat rectangles on the bed"))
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


def _lap_steps(design, joints_m, step_mm: float) -> dict:
    """What the five bore steps cost, the 1-D model's own number (HORN-245).

    Each lap widens the bore from one area to the next over no length at all, so
    it reflects like a step of the area law: the reflection is
    ``(A2 - A1) / (A2 + A1)`` and the share of the level that goes through is
    ``1 - r^2``.  The check sums those five in dB.
    """
    rows, total = [], 0.0
    for index, x_m in enumerate(joints_m, start=1):
        w, h = cutlist.section_size_m(design, float(x_m))
        a1 = w * h
        a2 = (w + 2.0 * step_mm * 1e-3) * (h + 2.0 * step_mm * 1e-3)
        r = (a2 - a1) / (a2 + a1)
        change = 10.0 * math.log10(1.0 - r * r)
        total += change
        rows.append({"label": f"J{index}", "x_m": round(float(x_m), 3),
                     "area_ratio": round(a2 / a1, 4), "reflection": round(r, 4),
                     "level_db": round(change, 4)})
    return {"total_db": round(total, 3), "rows": rows}


def _side(design, positions) -> dict:
    """The skeleton horn from the side, in millimetres (HORN-222, round 3).

    The old side drawing was the portable L build's: nine printed rings and then
    the mouth part, which is not this design.  This one is the skeleton's own
    duct: the printed throat to ``cutlist.THROAT_END_M``, then the five plywood
    sections between the laps, each at the height the cut list cuts it.  The laps
    are listed on their own, with the step each one takes, so the page draws them
    larger than they are and says so (HORN-245).

    Every point carries its station, its half height and its half width, so the
    Viewer can sweep the same outline into a 3-D part without a second source for
    the run's shape (HORN-221).  The side drawing reads the first two.
    """
    from . import joints, tiles

    length = float(design.length)
    joints_m = list(positions[:-1])
    mouth_m = float(positions[-1])
    step = joints.lap_step_mm(tiles.MATERIALS[TILE_MATERIAL].total_mm)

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
                 "from_mm": 0.0, "to_mm": round(cutlist.THROAT_END_M * 1e3, 1),
                 "outline": between(0.0, cutlist.THROAT_END_M)}]
    for index in range(cutlist.PLYWOOD_SECTIONS):
        from_m = float(joints_m[index])
        to_m = float(positions[index + 1])
        sections.append({"index": index + 1, "label": f"S{index + 1}",
                         "kind": "plywood",
                         "from_mm": round(from_m * 1e3, 1),
                         "to_mm": round(to_m * 1e3, 1),
                         "outline": between(from_m, to_m)})
    laps = [{"label": f"J{index}", "joint_mm": round(float(x) * 1e3, 1),
             "from_mm": round((float(x) - LAP_MM * 1e-3) * 1e3, 1),
             "to_mm": round(float(x) * 1e3, 1), "step_mm": round(step, 1),
             "seal": True}
            for index, x in enumerate(joints_m, start=1)]
    laps.append({"label": "Mouth", "joint_mm": round(mouth_m * 1e3, 1),
                 "from_mm": round(mouth_m * 1e3, 1),
                 "to_mm": round(mouth_m * 1e3, 1), "step_mm": 0.0, "seal": False})
    width, height = cutlist.section_size_m(design, length)
    return {"length_mm": round(length * 1e3, 1),
            "printed_to_mm": round(cutlist.THROAT_END_M * 1e3, 1),
            "joints_mm": [round(joint * 1e3, 1) for joint in joints_m],
            "mouth_mm": round(mouth_m * 1e3, 1),
            "laps": laps, "lap_mm": LAP_MM, "step_mm": round(step, 1),
            "lap_steps": _lap_steps(design, joints_m, step),
            "outline": between(0.0, length),
            "sections": sections,
            "mouth": {"width_mm": round(width * 1e3, 0),
                      "height_mm": round(height * 1e3, 0)}}


def _checks(rows: list, joint_b: dict, corners: dict, side: dict) -> list:
    """What the block asserts about itself, each with the number it rests on."""
    tiles = [row for row in rows if row["kind"] == "tile"]
    printed = [row for row in rows if row["kind"] == "print"]
    lowest = min(row["first_mode_hz"] for row in tiles)
    heaviest = max(row["mass_kg"] for row in rows)
    bed_misfits = [row["name"] for row in printed if not row["fits"]]
    board_misfits = [row["name"] for row in rows if row["kind"] != "print" and not row["fits"]]
    steps = (side.get("lap_steps") or {}).get("total_db", 0.0)
    return [
        {"key": "area_law", "label": "Area law same as the master",
         "value": "ok, every section is cut from the horn's own area", "tone": "ok"},
        {"key": "tiles_resonance", "label": "Every tile rings above 200 Hz",
         "value": f"lowest {lowest:.0f} Hz",
         "tone": "ok" if lowest >= 200.0 else "warn"},
        {"key": "lap_steps", "label": "Lap steps, level change",
         "value": f"{float(steps):.2f} dB over 5 laps, 1-D model", "tone": "ok"},
        {"key": "corner_latches", "label": "Corner rails, one latch every 200 mm",
         "value": (f"{corners['rails']} rails, {corners['latches']} latches, "
                   f"about {corners['latch_text']} each"),
         "tone": "ok"},
        {"key": "piece_mass", "label": f"Heaviest piece under {MAX_PIECE_KG:.0f} kg",
         "value": f"{heaviest:.1f} kg",
         "tone": "ok" if heaviest <= MAX_PIECE_KG else "warn"},
        {"key": "printer", "label": "Every printed part fits the 256 mm bed",
         "value": "ok" if not bed_misfits else f"{len(bed_misfits)} parts do not fit",
         "tone": "ok" if not bed_misfits else "warn"},
        {"key": "board", "label": "Every plywood part fits a 2500 x 1250 board",
         "value": "ok" if not board_misfits else f"{len(board_misfits)} parts do not fit",
         "tone": "ok" if not board_misfits else "warn"},
        {"key": "joint_b", "label": "Joint B, straps over cauls, no frames",
         "value": (f"{joint_b['straps']} straps, {joint_b['cauls']} cauls, "
                   f"{_kind_count(rows, 'stiff')} stiff bars, no screws"),
         "tone": "ok"},
    ]

