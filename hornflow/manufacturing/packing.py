"""Transport: the packed load on the four-wheel platform behind the cargo bike.

The owner's decision D14: the platform is sized after the horn, so this does
no fit check against a given trailer. It packs the pieces of the skeleton
build (tiles, frames, printed parts) and reports what the platform has to
carry: its smallest footprint, the load height, the total mass, the heaviest
piece and the centre of mass.

The packing is a planning estimate, not an optimum. Pieces lie on their
largest face. Pieces of the same footprint stack up to ``max_stack_mm``. The
stacks go onto the platform in rows across its width, each row as deep as its
deepest stack. A ``max_width_mm`` the owner names is the platform's width, and
the load must respect it: the rows wrap at that width and the real length is
reported. Without it the smallest footprint wins, tried at every width in 50 mm
steps up to the widest piece, and the narrower one on a tie.
"""

from __future__ import annotations

from dataclasses import dataclass, field

MAX_PIECE_KG = 10.0      # D8: transport.max_piece_mass_kg, a target, not a hard limit
MAX_STACK_MM = 600.0
WIDTH_STEP_MM = 50.0


@dataclass
class Item:
    name: str
    size_mm: tuple           # any order; the piece lies on its largest face
    mass_kg: float

    @property
    def lying(self) -> tuple:
        """(long, short, height) of the piece lying on its largest face."""
        a, b, c = sorted(map(float, self.size_mm), reverse=True)
        return a, b, c


@dataclass
class Stack:
    footprint: tuple         # (long, short) mm
    items: list = field(default_factory=list)

    @property
    def height_mm(self) -> float:
        return sum(i.lying[2] for i in self.items)

    @property
    def mass_kg(self) -> float:
        return sum(i.mass_kg for i in self.items)

    @property
    def lift_mm(self) -> float:
        """Height of the stack's centre of mass above the platform."""
        z, moment = 0.0, 0.0
        for i in self.items:
            moment += i.mass_kg * (z + i.lying[2] / 2.0)
            z += i.lying[2]
        return moment / self.mass_kg if self.mass_kg else 0.0


@dataclass
class Placed:
    stack: Stack
    x_mm: float              # corner along the platform's length
    y_mm: float              # corner across its width
    along_mm: float
    across_mm: float


@dataclass
class LoadReport:
    width_mm: float
    length_mm: float
    height_mm: float
    total_kg: float
    heaviest: Item
    centre_mm: tuple         # (along, across, up) from the front left corner
    placed: list = field(default_factory=list)
    over_limit: list = field(default_factory=list)
    notes: list = field(default_factory=list)

    @property
    def area_m2(self) -> float:
        return self.width_mm * self.length_mm * 1e-6


def items_from_tiles(plan, wall: str, thickness_mm: float) -> list:
    """The tiles of one wall plan (``tiles.TilePlan``) as transport items."""
    return [Item(f"{wall} tile {i + 1}/{plan.tiles}",
                 (plan.tile_width_m * 1e3, plan.tile_length_m * 1e3, float(thickness_mm)),
                 float(plan.tile_mass_kg)) for i in range(int(plan.tiles))]


def items_from_print(plan) -> list:
    """The pieces of one printed part (``printing.TilingPlan``) as transport items."""
    return [Item(p.name, tuple(p.size_mm), float(p.mass_kg)) for p in plan.pieces]


def stack(items, max_stack_mm: float = MAX_STACK_MM) -> list:
    """Pieces of the same footprint, to 10 mm, stacked up to ``max_stack_mm``."""
    groups: dict = {}
    for it in sorted(items, key=lambda i: (-i.lying[0], -i.lying[1], -i.mass_kg)):
        a, b, c = it.lying
        if c > max_stack_mm:
            raise ValueError(f"{it.name} is {c:.0f} mm thick lying flat, over the "
                             f"{max_stack_mm:.0f} mm stack limit")
        key = (round(a / 10.0), round(b / 10.0))
        piles = groups.setdefault(key, [])
        for pile in piles:
            if pile.height_mm + c <= max_stack_mm:
                pile.items.append(it)
                break
        else:
            piles.append(Stack((a, b), [it]))
    return [s for piles in groups.values() for s in piles]


def _rows(stacks, width: float):
    """Rows across ``width``; returns the placements and the length, or None."""
    placed, x, row_y, row_depth = [], 0.0, 0.0, 0.0
    for s in sorted(stacks, key=lambda s: -s.footprint[0]):
        a, b = s.footprint
        if b > width:
            return None
        options = [(b, a)] + ([(a, b)] if a <= width else [])   # (across, along)
        for across, along in options:
            if row_y + across <= width:
                placed.append(Placed(s, x, row_y, along, across))
                row_y += across
                row_depth = max(row_depth, along)
                break
        else:
            x += row_depth                       # a new row, the short side across
            across, along = options[0]
            placed.append(Placed(s, x, 0.0, along, across))
            row_y, row_depth = across, along
    return placed, x + row_depth


def pack(items, *, max_stack_mm: float = MAX_STACK_MM, max_piece_kg: float = MAX_PIECE_KG,
         max_width_mm: float | None = None) -> LoadReport:
    """The packed load: the platform footprint and what it carries.

    ``max_width_mm`` is the width of the platform the owner named, and it is a
    constraint rather than a suggestion: the rows wrap at it and the load's real
    length, width and height are reported.  Minimising area alone packs a 40 part
    cut list as one 10.7 m strip on a 1700 mm platform (HORN-219).
    """
    items = list(items)
    if not items:
        raise ValueError("nothing to pack")
    stacks = stack(items, max_stack_mm)
    narrowest = max(s.footprint[1] for s in stacks)
    if max_width_mm is not None:
        limit = float(max_width_mm)
        out = _rows(stacks, limit) if limit >= narrowest else None
        if out is None:
            raise ValueError(f"a {narrowest:.0f} mm piece does not fit a "
                             f"{limit:.0f} mm wide platform")
        placed, length = out
        width = max(p.y_mm + p.across_mm for p in placed)
    else:
        # No platform named: the smallest footprint wins, and a width wider than
        # the widest piece cannot help, so the search stops there.
        widest = max(s.footprint[0] for s in stacks)
        best = None
        w = narrowest
        while True:
            out = _rows(stacks, min(w, widest))
            if out is not None:
                placed_row, length_row = out
                used = max(p.y_mm + p.across_mm for p in placed_row)
                key = (used * length_row, used)
                if best is None or key < best[0]:
                    best = (key, used, length_row, placed_row)
            if w >= widest:
                break
            w += WIDTH_STEP_MM
        _, width, length, placed = best
    total = sum(i.mass_kg for i in items)
    cx = sum(p.stack.mass_kg * (p.x_mm + p.along_mm / 2.0) for p in placed) / total
    cy = sum(p.stack.mass_kg * (p.y_mm + p.across_mm / 2.0) for p in placed) / total
    cz = sum(p.stack.mass_kg * p.stack.lift_mm for p in placed) / total
    report = LoadReport(round(width, 1), round(length, 1),
                        round(max(p.stack.height_mm for p in placed), 1), round(total, 2),
                        max(items, key=lambda i: i.mass_kg),
                        (round(cx, 1), round(cy, 1), round(cz, 1)), placed)
    report.over_limit = [i.name for i in items if i.mass_kg > max_piece_kg]
    if report.over_limit:
        report.notes.append(f"{len(report.over_limit)} pieces over the {max_piece_kg:g} kg "
                            "carry target")
    report.notes.append("a row packing, an upper bound on the footprint, not the optimum")
    return report
