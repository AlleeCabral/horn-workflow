"""Cut list for the skeleton build: every plywood tile and bar, and the boards.

The horn is a run of rectangular sections that lap over one another at every
joint (owner's final design, 2026-12-11: joint B, no frames); inside a section,
braces split each wall into tiles (`hornflow/manufacturing/tiles.py`).  This
module turns the horn's area law into the parts to cut:

- the four walls of each section, developed along the flare. Each wall is one
  tile from joint to joint; ``tiles.plan_wall`` says where ribs go across it,
  so the wall rings above the band (owner decision, 2026-12-10: one tile plus
  ribs, no seam in the middle of a section, half the joints to seal). A wall
  that is over the piece mass limit or wider than a board is split at its ribs
  instead, and then each rib carries a seam;
- each rib is a 15 mm bar glued across the outside of its tile, as long as the
  wall is wide, a part of its own;
- a stiff bar as wide as the lap is glued on the mouth-side end of every tile,
  inside the lap: it keeps the tile's end straight under the foam and the caul;
- each tile bends onto its ribs along the flare; its sag and bend radius say
  how far, so a thicker sheet that will not bend shows up;
- the top and bottom walls lap over the side walls, so they are two
  thicknesses wider than the duct;
- there is no frame: the bigger section's tile laps 40 mm over the one before
  it, so the 15 mm frame board is gone and the tiles are the joint;
- the parts laid onto boards, a row packing with a saw gap, and the board count;
- a CSV and an R12 DXF (one LINE per edge, a layer per board) for the shop.

``aspect`` is the section's width over its height. By default it is the
horn's own at each point (``printing.aspect_at``): 1 at the throat, growing to
the brief's ``mouth_aspect`` at the mouth, as the 3-D mesh has it. The area is
the horn's own, so the 1-D results do not change.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import printing as _printing
from . import tiles as _tiles

BOARD_MM = (2500.0, 1250.0)      # birch plywood board, the common European size
GAP_MM = 6.0                     # saw kerf plus a margin between parts
BAR_FACE_MM = 40.0               # the rib's depth across the wall, and a stiff bar's width
LAP_MM = 40.0                    # joint B: the bigger section laps this far over the one before
FOAM_MM = 3.0                    # the closed cell EPDM foam strip in every overlap
# The lap is the joint: the model owes one number per lap and it is this one, so
# the step the bore takes and the stiff bar's width both read it here (HORN-245).
STIFF_BAR_MM = LAP_MM
# The CSV the shop reads: one row per part, with the section and the ring a builder
# places it by (HORN-243).
CSV_COLUMNS = ("part", "section", "ring", "kind", "board", "thickness_mm", "length_mm",
               "width_mm", "mass_kg", "x_from_m", "x_to_m", "first_mode_hz", "sag_mm",
               "bend_radius_m")
# The ring each wall has in every part's name, the same order the mouth pieces use
# for their quarters: a builder places a tile by its section and this number
# (HORN-222, after HORN-227).
WALL_RINGS = {"top": 1, "bottom": 2, "left": 3, "right": 4}


def _part_name(section: int, ring: int, label: str) -> str:
    """A part's name, from the one function that owns the form (HORN-227)."""
    from .portable.pieces import part_name

    return part_name(section, ring, label)
# The skeleton build's own frame line (owner, 2026-12-10): the printed throat ends at
# 0.29 m and five plywood sections follow it to the mouth.  Every module that needs
# those joints reads them from here (HORN-234).
THROAT_END_M = 0.29
PLYWOOD_SECTIONS = 5


@dataclass
class Part:
    name: str
    kind: str                    # "tile", "stiff" or "rib"
    outline_mm: np.ndarray       # closed outline, in the part's own frame
    thickness_mm: float
    mass_kg: float
    info: dict = field(default_factory=dict)

    @property
    def size_mm(self) -> tuple:
        lo, hi = self.outline_mm.min(axis=0), self.outline_mm.max(axis=0)
        return float(hi[0] - lo[0]), float(hi[1] - lo[1])


@dataclass
class Placement:
    part: Part
    board: int
    x_mm: float
    y_mm: float
    turned: bool


@dataclass
class CutList:
    parts: list
    placements: list
    boards: int
    board_mm: tuple
    material: str
    notes: list = field(default_factory=list)

    @property
    def mass_kg(self) -> float:
        return sum(p.mass_kg for p in self.parts)

    @property
    def tiles(self) -> list:
        return [p for p in self.parts if p.kind == "tile"]

    @property
    def ribs(self) -> list:
        return [p for p in self.parts if p.kind == "rib"]


def section_size_m(design, x: float, aspect=None) -> tuple:
    """Inner width and height of the duct at ``x`` [m].

    ``aspect`` defaults to the horn's own at ``x`` (``printing.aspect_at``).
    """
    if aspect is None:
        aspect = _printing.aspect_at(design, x)
    area = float(design.area(float(x)))
    return math.sqrt(area * aspect), math.sqrt(area / aspect)


def skeleton_frames(design) -> list:
    """The skeleton build's joints, from the printed throat to the mouth [m].

    Five equal sections from 0.29 m give the owner's positions on the brief: 0.29,
    0.532, 0.774, 1.015 and 1.257 m, and the mouth frame at the horn's own length.
    """
    start, length = THROAT_END_M, float(design.length)
    if length <= start:
        raise ValueError(f"the horn is {length:.3f} m long, shorter than the "
                         f"{start:.2f} m printed throat: no plywood section fits")
    return [round(start + (length - start) * i / PLYWOOD_SECTIONS, 3)
            for i in range(PLYWOOD_SECTIONS + 1)]


def _wall_curve(design, x0: float, x1: float, aspect: float, which: str, n: int = 200):
    """Points along one wall from x0 to x1: (x, offset from the axis, wall width)."""
    xs = np.linspace(x0, x1, n)
    w, h = zip(*(section_size_m(design, x, aspect) for x in xs))
    w, h = np.array(w), np.array(h)
    if which in ("top", "bottom"):
        return xs, h / 2.0, w
    return xs, w / 2.0, h


def _develop(xs, ys):
    """Arc length along a wall's curve."""
    ds = np.hypot(np.diff(xs), np.diff(ys))
    return np.concatenate([[0.0], np.cumsum(ds)])


def _sag_mm(xs, ys, i0: int, i1: int) -> float:
    """Largest distance of the curve from the chord between two of its points."""
    p0 = np.array([xs[i0], ys[i0]])
    p1 = np.array([xs[i1], ys[i1]])
    d = p1 - p0
    norm = float(np.hypot(*d))
    pts = np.column_stack([xs[i0:i1 + 1], ys[i0:i1 + 1]]) - p0
    return float(np.max(np.abs(pts[:, 0] * d[1] - pts[:, 1] * d[0])) / norm) * 1e3


def _trapezoid(length: float, w0: float, w1: float) -> np.ndarray:
    return np.array([[0.0, -w0 / 2.0], [length, -w1 / 2.0], [length, w1 / 2.0],
                     [0.0, w0 / 2.0], [0.0, -w0 / 2.0]])


def wall_tiles(design, x0: float, x1: float, which: str, section: int, *,
               material: str = "birch-ply-9", rib_material: str = "birch-ply-15",
               aspect=None, board_mm=None, rib_mm: float = None, **plan_kw) -> list:
    """The tile, or tiles, of one wall of one section, its ribs and its stiff bar.

    One tile runs from joint to joint. ``tiles.plan_wall`` gives the rib
    positions that bring the wall's first mode above the band; each rib is a
    bar glued across the outside. Only when one tile would be over the piece
    mass limit or would not fit a board is the wall cut at its ribs.  Every
    tile carries one stiff bar, glued on its mouth-side end, as wide as the lap
    it sits under (HORN-245).
    """
    mat = _tiles.MATERIALS[material]
    rib_mat = _tiles.MATERIALS[rib_material]
    rib_mm = BAR_FACE_MM if rib_mm is None else float(rib_mm)
    board = tuple(map(float, board_mm or BOARD_MM))
    t = mat.total_mm * 1e-3
    xs, ys, widths = _wall_curve(design, x0, x1, aspect, which)
    lap = 2.0 * t if which in ("top", "bottom") else 0.0
    widths = widths + lap
    s = _develop(xs, ys)
    plan = _tiles.plan_wall(float(widths.max()), float(s[-1]), mat,
                            near_throat=x0 < 0.3, **plan_kw)
    cuts = np.linspace(0.0, s[-1], plan.tiles + 1)
    idx = [int(np.argmin(np.abs(s - c))) for c in cuts]

    whole_chord = float(np.hypot(xs[-1] - xs[0], ys[-1] - ys[0]))
    whole_area = whole_chord * float(widths[0] + widths[-1]) / 2.0
    big, small = sorted((whole_chord * 1e3, float(widths.max()) * 1e3), reverse=True)
    fits = big <= max(board) and small <= min(board)
    max_kg = float(plan_kw.get("max_piece_kg", _tiles.DEFAULT_MAX_PIECE_KG))
    split = not fits or whole_area * mat.mass_kg_m2 > max_kg
    spans = [(idx[k], idx[k + 1]) for k in range(plan.tiles)] if split else [(0, len(xs) - 1)]

    parts = []
    for k, (i0, i1) in enumerate(spans):
        chord = float(np.hypot(xs[i1] - xs[i0], ys[i1] - ys[i0]))
        w0, w1 = float(widths[i0]), float(widths[i1])
        area = chord * (w0 + w1) / 2.0
        sag = _sag_mm(xs, ys, i0, i1)
        radius = chord ** 2 / (8.0 * sag * 1e-3) if sag > 1e-6 else math.inf
        ring = WALL_RINGS[which]
        of = f" {k + 1}/{len(spans)}" if split else ""
        name = _part_name(section, ring, f"{which} tile{of}")
        parts.append(Part(
            name, "tile", _trapezoid(chord, w0, w1) * 1e3, mat.total_mm,
            round(area * mat.mass_kg_m2, 3),
            {"section": section, "ring": ring, "wall": which,
             "x_from_m": round(float(xs[i0]), 4),
             "x_to_m": round(float(xs[i1]), 4), "area_m2": round(area, 4),
             "first_mode_hz": round(plan.first_mode_hz, 1),
             "sag_mm": round(sag, 2), "bend_radius_m": round(radius, 2),
             "verdict": plan.verdict, "ribs": plan.tiles - 1, "split_at_ribs": split}))
        # The stiff bar of this tile: glued on the tile's mouth-side end, on the
        # outside, as wide as the lap the next section laps over it (HORN-245).
        bar_len = float(widths[i1]) * 1e3
        bar = np.array([[0.0, 0.0], [bar_len, 0.0], [bar_len, STIFF_BAR_MM],
                        [0.0, STIFF_BAR_MM], [0.0, 0.0]])
        parts.append(Part(
            _part_name(section, ring, f"{which} stiff bar{of}"), "stiff", bar,
            rib_mat.total_mm,
            round(bar_len * STIFF_BAR_MM * 1e-6 * rib_mat.mass_kg_m2, 3),
            {"section": section, "ring": ring, "wall": which,
             "x_m": round(float(xs[i1]), 4), "bar_mm": STIFF_BAR_MM}))
    for r, i in enumerate(idx[1:-1], start=1):
        length = float(widths[i]) * 1e3
        outline = np.array([[0.0, 0.0], [length, 0.0], [length, rib_mm], [0.0, rib_mm],
                            [0.0, 0.0]])
        parts.append(Part(
            _part_name(section, WALL_RINGS[which], f"{which} rib {r}"), "rib", outline,
            rib_mat.total_mm, round(length * rib_mm * 1e-6 * rib_mat.mass_kg_m2, 3),
            {"section": section, "ring": WALL_RINGS[which], "wall": which,
             "x_m": round(float(xs[i]), 4), "seam": split}))
    return parts


def nest(parts, board_mm=BOARD_MM, gap_mm: float = GAP_MM) -> tuple:
    """Lay the parts onto boards by their bounding boxes, in rows; turned when needed."""
    bx, by = map(float, board_mm)
    placements, board, x, y, row = [], 1, 0.0, 0.0, 0.0
    order = sorted(parts, key=lambda p: -max(p.size_mm))
    for p in order:
        a, b = p.size_mm
        options = [(a, b, False), (b, a, True)]
        options = [o for o in options if o[0] <= bx and o[1] <= by]
        if not options:
            raise ValueError(f"{p.name} ({a:.0f} x {b:.0f} mm) does not fit a "
                             f"{bx:.0f} x {by:.0f} mm board")
        # the orientation that keeps the row shallow
        w, h, turned = min(options, key=lambda o: o[1])
        if x + w > bx:
            x, y, row = 0.0, y + row + gap_mm, 0.0
        if y + h > by:
            board, x, y, row = board + 1, 0.0, 0.0, 0.0
        placements.append(Placement(p, board, x, y, turned))
        x += w + gap_mm
        row = max(row, h)
    return placements, board


def cut_list(design, frames_m=None, *, sections: int = 3, material: str = "birch-ply-9",
             bar_material: str = "birch-ply-15", aspect=None,
             printed_to_m: float = 0.0, board_mm=BOARD_MM, **plan_kw) -> CutList:
    """Every tile, rib and stiff bar of the plywood part of the horn, onto boards.

    ``frames_m`` are the joints along the horn; by default ``sections`` equal
    sections from ``printed_to_m`` (where the printed throat ends) to the mouth.
    """
    length = float(design.length)
    start = float(printed_to_m)
    if not 0.0 <= start < length:
        raise ValueError(f"the plywood starts on the horn, 0 to {length:.3f} m")
    if frames_m is None:
        if sections < 1:
            raise ValueError("at least one section")
        frames_m = list(np.linspace(start, length, int(sections) + 1))
    frames = sorted({round(float(x), 6) for x in frames_m} | {start, length})
    frames = [x for x in frames if start <= x <= length]
    parts = []
    for i, (x0, x1) in enumerate(zip(frames[:-1], frames[1:]), start=1):
        for which in ("top", "bottom", "left", "right"):
            parts += wall_tiles(design, x0, x1, which, i, material=material,
                                rib_material=bar_material, aspect=aspect,
                                board_mm=board_mm, **plan_kw)
    # No frame at the joints: the sections lap, and the lap is the joint (HORN-245).
    by_material = {}
    for p in parts:
        by_material.setdefault(p.thickness_mm, []).append(p)
    placements, boards, notes = [], 0, []
    for thick, group in sorted(by_material.items()):
        placed, n = nest(group, board_mm)
        for pl in placed:
            pl.board += boards
        placements += placed
        boards += n
        notes.append(f"{n} boards of {thick:g} mm")
    tile_parts = [p for p in parts if p.kind == "tile"]
    worst = max(tile_parts, key=lambda p: p.info["sag_mm"])
    tightest = min(p.info["bend_radius_m"] for p in tile_parts)
    notes.append(f"largest tile sag {worst.info['sag_mm']:.1f} mm ({worst.name}): the tiles "
                 f"bend onto their ribs along the flare, at a radius of {tightest:.1f} m or more")
    return CutList(parts, placements, boards, tuple(board_mm), material, notes)


def write_csv(cut: CutList, path) -> Path:
    """One row per part, sizes in mm, with the section and ring it is placed by."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [",".join(CSV_COLUMNS)]
    board_of = {id(pl.part): pl.board for pl in cut.placements}
    for p in cut.parts:
        a, b = p.size_mm
        i = p.info
        rows.append(",".join(str(v) for v in (
            p.name, i.get("section", ""), i.get("ring", ""), p.kind,
            board_of.get(id(p), ""), p.thickness_mm, round(a, 1), round(b, 1),
            p.mass_kg, i.get("x_from_m", i.get("x_m", "")), i.get("x_to_m", ""),
            i.get("first_mode_hz", ""), i.get("sag_mm", ""), i.get("bend_radius_m", ""))))
    path.write_text("\n".join(rows) + "\n", encoding="ascii")
    return path


def dxf_polylines(cut: CutList, board: int = None) -> list:
    """Every outline at its place on its board, a layer per board.

    ``board`` limits the drawing to one board's parts and its own edge, so a shop
    can be handed one file per sheet (HORN-243); without it every board is drawn
    side by side, one layer each.
    """
    out = []
    bx, by = cut.board_mm
    boards = [int(board)] if board is not None else list(range(1, cut.boards + 1))
    for pl in cut.placements:
        if board is not None and pl.board != board:
            continue
        shapes = [pl.part.outline_mm]
        lo = pl.part.outline_mm.min(axis=0)
        for shape in shapes:
            pts = shape - lo
            if pl.turned:
                pts = pts[:, ::-1]
            origin = np.array([(pl.board - 1) * (bx + 200.0) + pl.x_mm, pl.y_mm])
            out.append((f"board{pl.board}", pts + origin))
    for b in boards:
        x0 = (b - 1) * (bx + 200.0)
        out.append((f"board{b}_edge", np.array([[x0, 0.0], [x0 + bx, 0.0], [x0 + bx, by],
                                                 [x0, by], [x0, 0.0]])))
    return out


def write_dxf(cut: CutList, path, board: int = None) -> Path:
    """The cut list as a DXF: every board side by side, or one board (HORN-243)."""
    from .. import build

    return build.write_dxf(dxf_polylines(cut, board=board), path)


def write_board_dxfs(cut: CutList, folder) -> list:
    """One DXF per board, each drawing that board on its own layer, for the shop."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    return [write_dxf(cut, folder / f"board{board}.dxf", board=board)
            for board in range(1, cut.boards + 1)]
