"""Split the mouth into the pieces the variant asks for (D14)."""

from __future__ import annotations

from dataclasses import dataclass, field

from ...domain.geometry import Section
from . import build_section, develop

VARIANTS = ("ls", "flat-sheets")
THROAT_SECTIONS = 10           # the roadmap's default station count
# The mouth starts on the last throat section's station, so it is the section
# after the printed rings: the rings are sections 1 to 9, the mouth is 10.
MOUTH_SECTION = THROAT_SECTIONS


def part_name(section: int, ring: int, label: str) -> str:
    """A part's name: its section, its ring, then its own word (HORN-227).

    A part on the bench is placed by these two numbers, so they lead the name and
    every part sorts by where it goes.
    """
    return "S%02d R%d %s" % (int(section), int(ring), str(label))


def file_stem(section: int, ring: int, label: str) -> str:
    """The same name for a file: the two numbers, no spaces in a path."""
    return "S%02d-R%d-%s" % (int(section), int(ring), str(label).replace(" ", "-"))


@dataclass
class Piece:
    """One cut piece: its flat patterns, bounding box and sheet area."""

    name: str
    section: int
    ring: int
    label: str
    patterns: list
    bbox_mm: list
    area_m2: float
    nest_group: str
    quadrant: tuple | None = None
    seams: list = field(default_factory=list)

    @property
    def file(self) -> str:
        """The file name this part is saved under, its section and ring in it."""
        return file_stem(self.section, self.ring, self.label)


def _bbox(pattern) -> list:
    xs = [point[0] for point in pattern.outline_mm]
    ys = [point[1] for point in pattern.outline_mm]
    return [max(xs) - min(xs), max(ys) - min(ys)]


def _check_split(master, split_m: float) -> None:
    length = float(master.length)
    if length <= 0.0:
        raise ValueError("portable horn needs a horn with a positive length")
    if not (0.0 < float(split_m) < length):
        raise ValueError(
            f"split {float(split_m) * 1e3:.0f} mm is outside the horn: choose a "
            f"split between 0 and {length * 1e3:.0f} mm")


def mouth_pieces(master, split_m: float, variant: str) -> list:
    """The mouth pieces from ``split_m`` to the mouth, for ``variant``."""
    _check_split(master, split_m)
    if variant not in VARIANTS:
        raise ValueError(f"portable.variant must be one of {VARIANTS}, got {variant!r}")
    walls = {side: build_section.wall_strip(master, split_m, master.length, side)
             for side in build_section.SIDES}
    if variant == "flat-sheets":
        out = []
        for ring, side in enumerate(build_section.SIDES, start=1):
            pattern = develop.develop(walls[side])
            out.append(Piece(name=part_name(MOUTH_SECTION, ring, side),
                             section=MOUTH_SECTION, ring=ring, label=side,
                             patterns=[pattern], bbox_mm=_bbox(pattern),
                             area_m2=pattern.area_m2, nest_group="wall"))
        return out

    # ls: each quarter joins one horizontal half to one vertical half at a corner.
    combos = (("ne", "top", 1, "right", 1),
              ("nw", "top", -1, "left", 1),
              ("sw", "bottom", -1, "left", -1),
              ("se", "bottom", 1, "right", -1))
    out = []
    for ring, (name, horizontal, h_sign, vertical, v_sign) in enumerate(combos, start=1):
        first = develop.develop(walls[horizontal].half(h_sign))
        second = develop.develop(walls[vertical].half(v_sign))
        bbox = [max(_bbox(first)[0], _bbox(second)[0]),
                _bbox(first)[1] + _bbox(second)[1]]
        out.append(Piece(name=part_name(MOUTH_SECTION, ring, name),
                         section=MOUTH_SECTION, ring=ring, label=name,
                         patterns=[first, second], bbox_mm=bbox,
                         area_m2=first.area_m2 + second.area_m2,
                         nest_group="quarter", quadrant=(h_sign, v_sign),
                         seams=["x=0", "y=0"]))
    return out


def throat_sections(master, split_m: float, n: int = THROAT_SECTIONS) -> list:
    """The printed throat sections from the throat to the split.

    The last section is exactly the build rectangle at the split; the earlier
    ones carry the master's area and the same aspect morph.
    """
    _check_split(master, split_m)
    out = []
    for z in [split_m * i / (int(n) - 1) for i in range(int(n))]:
        width, height = build_section.build_rect(master, float(z))
        out.append(Section(s=float(z), area=float(width * height),
                           width=float(width), height=float(height),
                           aspect=float(width / height) if height > 0 else 1.0))
    return out
