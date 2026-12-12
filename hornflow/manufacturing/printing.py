"""Printer tiling: split each printed part into pieces that fit a printer bed.

The printed parts of the skeleton build are the throat segments (the part of
the horn too small and too curved for plywood), the frames at the section
joints and the corner rails. Each one is a rectangular tube or a flat bar.
This module splits a part into the fewest pieces that fit a bed, with an
overlap at every cut for the interlocking seam, and gives each piece's own
bounding box and mass.

The owner has no printer yet, so the beds are the common classes on sale in
December 2026, from the makers' own specifications:

- ``bambu-256``: 256 x 256 x 256 mm, Bambu Lab A1, P1S, P2S and X1C, and the
  Elegoo Centauri Carbon (bambulab.com P2S specifications). The default.
- ``prusa-250``: 250 x 210 x 220 mm, Prusa MK4S; the CORE One is 250 x 220 x 270
  (prusa3d.com CORE One+ page).
- ``budget-220``: 220 x 220 x 250 mm, Creality Ender-3 V3 SE and K1C.
- ``large-300``: 300 x 300 x 300 mm, Creality K1 Max and K2 Pro; the Prusa CORE
  One L is 300 x 300 x 330.

``common`` is the box that fits on all of the first three, 220 x 210 x 220 mm:
a part tiled for it prints on any of the common printers.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field

PRINTERS = {
    "bambu-256": (256.0, 256.0, 256.0),
    "prusa-250": (250.0, 210.0, 220.0),
    "budget-220": (220.0, 220.0, 250.0),
    "large-300": (300.0, 300.0, 300.0),
}
PRINTERS["common"] = tuple(min(PRINTERS[k][i] for k in ("bambu-256", "prusa-250",
                                                         "budget-220"))
                           for i in range(3))
DEFAULT_PRINTER = "bambu-256"
# The words a screen prints for each bed: a maker's model names, never the key.
PRINTER_LABELS = {
    "bambu-256": "Bambu Lab A1, P1S, X1C (256 mm)",
    "prusa-250": "Prusa MK4S (250 x 210 mm)",
    "budget-220": "Creality Ender-3 V3 SE, K1C (220 mm)",
    "large-300": "Creality K1 Max, Prusa CORE One L (300 mm)",
    "common": "any of the common printers (220 x 210 mm)",
}

DENSITY = {"PETG": 1270.0, "ASA": 1070.0}     # kg/m3, solid printed plastic
MARGIN_MM = 5.0          # kept clear at each edge of the bed (skirt, brim, clips)
SEAM_MM = 15.0           # overlap at each cut for the interlocking seam


def bed(printer="bambu-256", margin_mm: float = MARGIN_MM) -> tuple:
    """The usable box of a printer [mm], a name from PRINTERS or (x, y, z)."""
    size = PRINTERS[printer] if isinstance(printer, str) else tuple(map(float, printer))
    if len(size) != 3 or min(size) <= 2.0 * margin_mm:
        raise ValueError(f"a printer bed is three sizes larger than the margin (got {printer!r})")
    return (size[0] - 2.0 * margin_mm, size[1] - 2.0 * margin_mm, size[2] - margin_mm)


def _fits_footprint(a: float, b: float, bx: float, by: float) -> bool:
    """Does an a x b rectangle fit a bx x by bed, turned to any angle?"""
    if (a <= bx and b <= by) or (a <= by and b <= bx):
        return True
    a, b = max(a, b), min(a, b)
    for i in range(1, 90):
        t = math.radians(i)
        w = a * math.cos(t) + b * math.sin(t)
        h = a * math.sin(t) + b * math.cos(t)
        if w <= bx and h <= by:
            return True
    return False


def fits(size_mm, printer="bambu-256", margin_mm: float = MARGIN_MM, *,
         upright: bool = False) -> bool:
    """Does a box fit the bed in any orientation, turned on the plate if needed?

    ``upright`` keeps the third size vertical: a ring prints with its axis up,
    because a tube on its side needs support inside the duct.
    """
    bx, by, bz = bed(printer, margin_mm)
    if upright:
        a, b, h = map(float, size_mm)
        return h <= bz and _fits_footprint(a, b, bx, by)
    for a, b, h in itertools.permutations(map(float, size_mm)):
        if h <= bz and _fits_footprint(a, b, bx, by):
            return True
    return False


@dataclass
class Piece:
    name: str
    size_mm: tuple           # the piece's own bounding box, seams included
    mass_kg: float


@dataclass
class TilingPlan:
    part: str
    printer: str
    bed_mm: tuple
    pieces: list = field(default_factory=list)
    seams: int = 0
    notes: list = field(default_factory=list)

    @property
    def part_count(self) -> int:
        return len(self.pieces)

    @property
    def mass_kg(self) -> float:
        return sum(p.mass_kg for p in self.pieces)

    @property
    def heaviest_kg(self) -> float:
        return max((p.mass_kg for p in self.pieces), default=0.0)


def _cuts(length: float, limit: float, seam: float) -> int:
    """Fewest pieces along one length so each, with one seam overlap, is under limit."""
    if length <= limit:
        return 1
    if limit <= seam:
        raise ValueError("the seam overlap is as long as the bed: no split can fit")
    return int(math.ceil((length - seam) / (limit - seam)))


def tile_bar(name: str, length_mm: float, width_mm: float, thick_mm: float,
             printer="bambu-256", material: str = "PETG",
             seam_mm: float = SEAM_MM) -> TilingPlan:
    """A straight bar (a frame side or a corner rail), cut along its length."""
    if min(length_mm, width_mm, thick_mm) <= 0.0:
        raise ValueError("a bar has a positive length, width and thickness")
    b = bed(printer)
    plan = TilingPlan(name, printer if isinstance(printer, str) else "custom", b)
    if not fits((3.0 * seam_mm, width_mm, thick_mm), printer):
        raise ValueError(f"{name}: a {width_mm:.0f} mm wide piece does not fit this bed "
                         "even when short: make this part from plywood")
    n = 1
    while not fits((_piece_len(length_mm, n, seam_mm), width_mm, thick_mm), printer):
        n += 1
    piece = _piece_len(length_mm, n, seam_mm)
    rho = DENSITY[material]
    for i in range(n):
        vol = piece * width_mm * thick_mm * 1e-9
        plan.pieces.append(Piece(f"{name} {i + 1}/{n}", (round(piece, 1), width_mm, thick_mm),
                                 round(vol * rho, 3)))
    plan.seams = n - 1
    return plan


def _piece_len(length: float, n: int, seam: float) -> float:
    return length / n + (seam if n > 1 else 0.0)


def tile_tube(name: str, width_mm: float, height_mm: float, length_mm: float,
              wall_mm: float, printer="bambu-256", material: str = "PETG",
              seam_mm: float = SEAM_MM) -> TilingPlan:
    """A rectangular tube (a throat segment or a joint frame), inner size given.

    Tried in order, the first that fits wins: whole rings stacked along the
    length; two halves cut through the long side; four flat walls. Each is cut
    along the length as often as the bed needs.
    """
    if min(width_mm, height_mm, length_mm, wall_mm) <= 0.0:
        raise ValueError("a tube has a positive inner size, length and wall")
    b = bed(printer)
    plan = TilingPlan(name, printer if isinstance(printer, str) else "custom", b)
    ow, oh = width_mm + 2.0 * wall_mm, height_mm + 2.0 * wall_mm
    rho = DENSITY[material]
    long_side, short_side = max(ow, oh), min(ow, oh)
    shapes = [
        ("ring", 1, (ow, oh)),
        ("half", 2, (long_side / 2.0 + seam_mm, short_side)),
        ("wall", 4, None),
    ]
    section_area = ow * oh - width_mm * height_mm          # mm2 of plastic per mm
    for kind, per_ring, foot in shapes:
        if kind == "wall":
            plan.notes.append("cut into four flat walls: each prints lying down")
            for side, (w, count) in (("wide", (ow, 2)), ("narrow", (oh - 2 * wall_mm, 2))):
                # Two bars of each width, so each carries its own number: two parts
                # cannot share one name (HORN-222).
                for index in range(count):
                    bar = tile_bar(f"{name} {side} wall {index + 1}/{count}",
                                   length_mm, w, wall_mm, printer, material, seam_mm)
                    plan.pieces.extend(bar.pieces)
                    plan.seams += bar.seams
            plan.seams += 4
            return plan
        if not fits((foot[0], foot[1], 1.0), printer, upright=True):
            continue
        n = _cuts(length_mm, b[2], seam_mm)
        while not fits((foot[0], foot[1], _piece_len(length_mm, n, seam_mm)), printer,
                       upright=True):
            n += 1          # ends: the footprint fits, and a piece shrinks toward one seam
        piece = _piece_len(length_mm, n, seam_mm)
        vol = section_area / per_ring * piece * 1e-9
        for i in range(n):
            for j in range(per_ring):
                label = f"{name} ring {i + 1}/{n}" + (f" half {j + 1}" if per_ring == 2 else "")
                plan.pieces.append(Piece(label, (round(foot[0], 1), round(foot[1], 1),
                                                 round(piece, 1)), round(vol * rho, 3)))
        plan.seams = (n - 1) * per_ring + (n * 2 if per_ring == 2 else 0)
        if per_ring == 2:
            plan.notes.append("each ring is two halves, seamed along the length")
        return plan
    raise AssertionError("unreachable: the four walls always fit")


def printer_table(tile, *args, printers=None, **kw) -> list:
    """The same part tiled for every printer class: ``[(printer, part_count, heaviest_kg)]``."""
    out = []
    for name in printers or PRINTERS:
        plan = tile(*args, printer=name, **kw)
        out.append((name, plan.part_count, round(plan.heaviest_kg, 3)))
    return out


def aspect_at(design, x_m: float, morph: float = 1.5) -> float:
    """Width over height of the section at ``x_m``, as the 3-D mesh has it.

    A rectangular mouth's aspect grows from 1 at the throat to the brief's
    ``mouth_aspect`` at the mouth, with the same law as ``mesh.section_outline``,
    so the parts are cut to the horn the 3-D check solves. A round mouth is 1.
    """
    if str(getattr(design, "mouth_shape", "round")) != "rectangular":
        return 1.0
    length = float(design.length)
    t = 0.0 if length <= 0.0 else min(max(float(x_m) / length, 0.0), 1.0)
    return 1.0 + (float(getattr(design, "mouth_aspect", 1.0)) - 1.0) * t ** morph


def section_mm(design, x_m: float, aspect=None) -> tuple:
    """Inner width and height of the rectangular section at ``x_m`` [mm].

    ``aspect`` is width over height, by default the horn's own at that point
    (``aspect_at``); the area is the horn's own at that point.
    """
    if aspect is None:
        aspect = aspect_at(design, x_m)
    if aspect <= 0.0:
        raise ValueError("the aspect ratio must be > 0")
    area = float(design.area(float(x_m))) * 1e6
    return math.sqrt(area * aspect), math.sqrt(area / aspect)


def printed_reach_m(design, printer="bambu-256", wall_mm: float = 6.0,
                    aspect=None, step_m: float = 0.005) -> dict:
    """How far from the throat each way of printing still fits the bed.

    Returns ``{"ring": x, "half": x, "wall": x}`` in metres, or None where even
    the throat does not fit that way: past ``wall`` the section is too large to
    print even as flat walls, and plywood takes over.
    """
    bed(printer)
    reach = {"ring": None, "half": None, "wall": None}
    x = 0.0
    while x <= design.length + 1e-9:
        w, h = section_mm(design, x, aspect)
        ow, oh = w + 2.0 * wall_mm, h + 2.0 * wall_mm
        if fits((ow, oh, 2.0 * SEAM_MM), printer, upright=True):
            reach["ring"] = x
        if fits((max(ow, oh) / 2.0 + SEAM_MM, min(ow, oh), 2.0 * SEAM_MM), printer,
                upright=True):
            reach["half"] = x
        if fits((3.0 * SEAM_MM, max(ow, oh), wall_mm), printer):
            reach["wall"] = x
        x += step_m
    return {k: None if v is None else round(v, 3) for k, v in reach.items()}
