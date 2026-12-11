"""Joints of the skeleton build: the pressure at each joint, and what seals it.

The build is a skeleton of frames at the section joints plus braces that split
each wall into tiles (`hornflow/manufacturing/tiles.py`). Every joint, a frame
between two sections or a brace between two tiles, has to be airtight. This
module answers three questions per joint, at the D2 drive level (the
amplifier's maximum output voltage, with the DSP high-pass), over the passband:

1. How much pressure does the joint see? The 1-D model gives the pressure and
   the volume velocity at any point along the horn, not only at the throat.
2. How large may a gap in the joint be before the leak matters? The leak is a
   thin slit through the joint. Its flow is the smaller of the viscous slit
   flow and the orifice flow, so the answer is an upper bound on the leak. The
   ratio of the leak to the horn's own flow at that point does not depend on
   the drive level, so the allowed gap does not either.
3. Which gasket cord takes up the flatness of the parts? A static face seal
   is squeezed by 15 to 30 percent of its cord. The usable travel, the
   difference, has to cover the worst gap between the tile and the frame.

It also gives the outward load on each latch, from the peak pressure on one
tile. Planning numbers, to be checked on the test corner of Phase 8 (task 8.2).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

AIR_VISCOSITY = 1.81e-5      # Pa s, air at 20 C
RMS_TO_PEAK = math.sqrt(2.0)
P_REF = 20e-6                # Pa
ORIFICE_CD = 0.61            # discharge coefficient of a sharp slit

LEAK_LIMIT = 0.01            # a leak below 1 percent of the local flow, -40 dB
SQUEEZE_MIN = 0.15           # static face seal: least squeeze of the cord
SQUEEZE_MAX = 0.30           # ... and the most, before the cord takes a set
CORDS_MM = (3.0, 4.0, 5.0, 6.0, 8.0, 10.0)   # EPDM cord sizes on sale


# --------------------------------------------------------------------------- #
#  the field along the horn
# --------------------------------------------------------------------------- #
def _chain(design, f, x: float, n_segments: int) -> tuple:
    """Two-port of the horn from the throat to ``x``: [p0, U0] = M [px, Ux]."""
    from .. import theory

    f = np.asarray(f, dtype=float)
    one = np.ones_like(f, dtype=complex)
    zero = np.zeros_like(f, dtype=complex)
    if x <= 0.0:
        return one, zero, zero, one
    n = max(1, int(math.ceil(n_segments * x / design.length)))
    xs = np.linspace(0.0, x, n + 1)
    areas = design.area(xs)
    A, B, C, D = one, zero, zero, one
    dx = x / n
    for i in range(n):
        a, b, cc, dd = theory._segment_abcd(f, float(areas[i]), float(areas[i + 1]), dx,
                                            design.c, design.rho)
        A, B, C, D = (A * a + B * cc, A * b + B * dd, C * a + D * cc, C * b + D * dd)
    return A, B, C, D


def drive_scale(params, result) -> tuple:
    """The factor from the run's voltage to the D2 level, and how it was chosen.

    The D2 level is ``simulation.gate_voltage`` through the DSP high-pass. The
    configured high-pass is used; without one, the recommended 4th order corner
    is (the report says which), and without either the drive is unfiltered.
    """
    from ..physics import highpass

    sim = params.simulation
    v0 = float(sim.voltage)
    v = float(sim.gate_voltage)
    f = np.asarray(result.f, dtype=float)
    hp = getattr(sim, "highpass", None)
    if hp:
        fc, order = float(hp["fc_hz"]), int(hp["order"])
        how = f"configured high-pass, order {order} at {fc:.1f} Hz"
    else:
        rec = [r for r in highpass.recommend_highpass(params, orders=(4,), result=result)
               if r["feasible"]]
        if rec:
            fc, order = float(rec[0]["fc_hz"]), 4
            how = f"recommended high-pass, order 4 at {fc:.1f} Hz"
        else:
            fc, order = None, 0
            how = "no high-pass"
    scale = np.full(f.shape, v / v0, dtype=complex)
    if fc is not None:
        scale = scale * highpass.highpass_response(f, fc, order)
    return scale, f"{v:.1f} V rms, {how}"


def field_at(params, x_m: float, result=None) -> tuple:
    """Pressure and volume velocity (rms, complex) at ``x_m`` from the throat.

    Returns ``(f, p, U, drive)`` at the D2 level, over the simulated range.
    """
    from .. import response

    result = result if result is not None else response.simulate(params)
    design = result.design
    x = float(x_m)
    if not 0.0 <= x <= design.length + 1e-9:
        raise ValueError(f"the joint must lie on the horn, 0 to {design.length:.3f} m "
                         f"from the throat (got {x_m!r})")
    scale, drive = drive_scale(params, result)
    u0 = result.velocity * params.driver.Sd * scale
    p0 = result.Zt * u0
    A, B, C, D = _chain(design, result.f, min(x, design.length),
                        int(params.simulation.segments))
    det = A * D - B * C
    px = (D * p0 - B * u0) / det
    ux = (-C * p0 + A * u0) / det
    return np.asarray(result.f, dtype=float), px, ux, drive


# --------------------------------------------------------------------------- #
#  the leak and the gasket
# --------------------------------------------------------------------------- #
def leak_flow(p_pa, gap_m: float, length_m: float, depth_m: float):
    """Flow through a slit ``gap`` high and ``length`` long, ``depth`` deep [m3/s].

    The smaller of the viscous slit flow, ``p h^3 L / (12 mu w)``, and the
    orifice flow, ``Cd h L sqrt(2 p / rho)``. Both overstate a real leak (the
    air's mass in the slit only lowers it), so this is an upper bound.
    """
    p = np.abs(np.asarray(p_pa, dtype=float))
    if gap_m < 0.0 or length_m <= 0.0 or depth_m <= 0.0:
        raise ValueError("the gap must be >= 0 and the slit length and depth > 0")
    viscous = p * gap_m ** 3 * length_m / (12.0 * AIR_VISCOSITY * depth_m)
    orifice = ORIFICE_CD * gap_m * length_m * np.sqrt(2.0 * p / 1.205)
    return np.minimum(viscous, orifice)


def allowed_gap_m(z_local, length_m: float, depth_m: float,
                  limit: float = LEAK_LIMIT) -> float:
    """The largest slit whose viscous leak stays under ``limit`` of the local flow.

    ``z_local`` is p / U at the joint across the band. The leak ratio is
    ``h^3 L |Z| / (12 mu w)``, so the gap that meets it at the worst frequency
    is ``(12 mu w limit / (L max|Z|))^(1/3)``, whatever the drive level.
    """
    z = float(np.max(np.abs(np.asarray(z_local))))
    return (12.0 * AIR_VISCOSITY * depth_m * limit / (length_m * z)) ** (1.0 / 3.0)


@dataclass
class Gasket:
    cord_mm: float
    groove_depth_mm: float       # the cord squeezed by the middle of the range
    groove_width_mm: float       # room for the squeezed cord to spread
    travel_mm: float             # the flatness it can take up


def pick_gasket(flatness_mm: float = 0.5) -> Gasket:
    """The smallest EPDM cord whose squeeze range covers ``flatness_mm``.

    The groove goes in the frame or the brace, which is thicker than the tile.
    """
    if flatness_mm <= 0.0:
        raise ValueError("the flatness must be > 0 mm")
    for cord in CORDS_MM:
        travel = cord * (SQUEEZE_MAX - SQUEEZE_MIN)
        if travel >= flatness_mm:
            squeeze = 0.5 * (SQUEEZE_MIN + SQUEEZE_MAX)
            return Gasket(cord, round(cord * (1.0 - squeeze), 2), round(cord * 1.3, 2),
                          round(travel, 2))
    raise ValueError(f"no cord up to {CORDS_MM[-1]:.0f} mm takes up {flatness_mm} mm: "
                     "flatten the parts or shim the frame")


# --------------------------------------------------------------------------- #
#  the corner rail and the test corner (HORN-228)
# --------------------------------------------------------------------------- #
RAIL_SECTION_MM = (30.0, 30.0)      # the rail's outer square, mm
RAIL_WALL_MM = 4.0                  # the rail's printed wall, mm
LATCH_SPACING_MM = 200.0            # one latch every 200 mm of rail
LATCH_MM = (40.0, 25.0, 20.0)       # a printed hook latch, mm
TEST_CORNER_MM = 150.0              # the leg of the printable test corner, mm
TEST_WALL_MM = 9.0                  # the test corner's wall, mm


@dataclass
class CornerRail:
    """One corner's rail: its printed bars, its latches and the cord it seals."""

    length_mm: float
    section_mm: tuple
    wall_mm: float
    latches: int
    latch_load_n: float          # the outward load one latch takes
    segments: int                # printed bars the rail is made of
    gasket: Gasket
    fits: bool


def corner_rail(length_m: float, load_n: float, *, printer: str = "common",
                flatness_mm: float = 0.5) -> CornerRail:
    """The rail along one corner, and the latches that hold it (HORN-228).

    ``load_n`` is the outward load on the whole rail, from the peak pressure on
    the walls it joins, and each latch takes an equal share.  The rail is a
    printed square bar, one bar per bed length, and the cord is the one the
    joint's flatness needs, so the corner printed to test it is the horn's corner.
    """
    from . import printing

    if float(length_m) <= 0.0:
        raise ValueError("a corner rail has a positive length")
    if float(load_n) < 0.0:
        raise ValueError("the outward load on a rail cannot be negative")
    length_mm = float(length_m) * 1e3
    segments = max(1, int(math.ceil(length_mm / printing.bed(printer)[0])))
    latches = max(1, int(math.ceil(length_mm / LATCH_SPACING_MM)))
    bar_mm = length_mm / segments
    return CornerRail(
        length_mm=round(length_mm, 1),
        section_mm=RAIL_SECTION_MM,
        wall_mm=RAIL_WALL_MM,
        latches=latches,
        latch_load_n=round(float(load_n) / latches, 1),
        segments=segments,
        gasket=pick_gasket(flatness_mm),
        fits=printing.fits((bar_mm, RAIL_SECTION_MM[0], RAIL_SECTION_MM[1]), printer),
    )


@dataclass
class TestCorner:
    """The printable corner: two walls, one rail, one latch, and what to measure."""

    leg_mm: float
    rail: CornerRail
    gap_mm: float                # the flatness the cord has to close
    squeeze_mm: float            # the squeeze the cord gets at that gap
    spare_mm: float              # the travel the cord has left
    parts: list = field(default_factory=list)
    notes: list = field(default_factory=list)


def test_corner(load_n: float, *, flatness_mm: float = 0.5,
                leg_mm: float = TEST_CORNER_MM, printer: str = "common") -> TestCorner:
    """The corner to print and measure before the horn is made (HORN-228).

    Two wall stubs ``leg_mm`` square, one rail and one latch: it fits the smallest
    common bed, costs about an hour, and tells the builder what the full horn will
    ask of the cord and the latch.  The squeeze is the middle of the cord's range,
    as a static face seal is set, and the spare is the travel left over a worse gap.
    """
    from . import printing

    rail = corner_rail(float(leg_mm) / 1e3, load_n, printer=printer,
                       flatness_mm=flatness_mm)
    travel = float(rail.gasket.travel_mm)
    gap = min(float(flatness_mm), travel)
    squeeze = rail.gasket.cord_mm * 0.5 * (SQUEEZE_MIN + SQUEEZE_MAX)
    parts = [
        {"name": "wall", "count": 2,
         "size_mm": (float(leg_mm), float(leg_mm), TEST_WALL_MM),
         "fits": printing.fits((float(leg_mm), float(leg_mm), TEST_WALL_MM), printer)},
        {"name": "rail", "count": 1,
         "size_mm": (round(rail.length_mm / rail.segments, 1), *rail.section_mm),
         "fits": rail.fits},
        {"name": "latch", "count": 1, "size_mm": LATCH_MM,
         "fits": printing.fits(LATCH_MM, printer)},
    ]
    notes = [
        (f"{rail.gasket.cord_mm:.0f} mm EPDM cord in a "
         f"{rail.gasket.groove_depth_mm:.2f} mm deep, "
         f"{rail.gasket.groove_width_mm:.2f} mm wide groove"),
        (f"close the latch to {rail.latch_load_n:.0f} N and measure the gap: it has "
         f"to close {gap:.2f} mm"),
    ]
    return TestCorner(leg_mm=float(leg_mm), rail=rail, gap_mm=round(gap, 2),
                      squeeze_mm=round(squeeze, 2), spare_mm=round(travel - gap, 2),
                      parts=parts, notes=notes)


CORNER_EVIDENCE = "ANALYTICAL_ESTIMATE"


def _pieces_words(parts) -> tuple:
    """How many pieces to print, and each kind listed once (HORN-234, round 3).

    The step and the facts read this, so the corner cannot say 'three parts' above
    a list of four.  A kind of one is singular, and the last kind takes 'and'.
    """
    words = {"wall": ("wall", "walls"), "rail": ("rail bar", "rail bars"),
             "latch": ("latch", "latches")}
    total = sum(int(row["count"]) for row in parts)
    listed = []
    for row in parts:
        count = int(row["count"])
        one, many = words.get(row["name"], (row["name"], row["name"] + "s"))
        listed.append(f"{count} {one if count == 1 else many}")
    if len(listed) > 1:
        text = ", ".join(listed[:-1]) + " and " + listed[-1]
    else:
        text = listed[0] if listed else ""
    return total, text
NO_STL_NOTE = ("The STL files for these pieces are written into the run beside the "
               "printed throat's, one file per piece, so a slicer can be handed the "
               "corner straight from the run.")


def _box_mesh(size_mm):
    """A closed box the size of one piece: 8 nodes, 12 outward triangles (HORN-235)."""
    from .. import mesh

    a, b, c = (float(value) for value in size_mm)
    if min(a, b, c) <= 0.0:
        raise ValueError("a printable piece has three positive sizes")
    nodes = [(0.0, 0.0, 0.0), (a, 0.0, 0.0), (a, b, 0.0), (0.0, b, 0.0),
             (0.0, 0.0, c), (a, 0.0, c), (a, b, c), (0.0, b, c)]
    faces = ((0, 3, 2), (0, 2, 1), (4, 5, 6), (4, 6, 7),
             (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5),
             (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7))
    return mesh.SurfaceMesh(nodes=nodes, tris=[(*face, 1) for face in faces],
                            physical={1: "part"},
                            meta={"size_mm": (a, b, c)})


def test_corner_meshes(params, *, corner: dict | None = None, leg_mm: float = TEST_CORNER_MM,
                       flatness_mm: float = 0.5, printer: str = "common") -> dict:
    """One printable mesh per piece of the test corner, keyed by the card's names.

    The card lists a kind of piece and how many to print; a kind printed twice is two
    files, so ``wall`` becomes ``wall 1`` and ``wall 2`` while ``rail`` and ``latch``
    keep their own names.  Each mesh is a closed box of the size the card prints, so
    the STL a builder hands to a slicer is the piece the sizes describe (HORN-235).
    """
    corner = corner if corner is not None else test_corner_block(
        params, leg_mm=leg_mm, flatness_mm=flatness_mm, printer=printer)
    meshes = {}
    for row in corner.get("parts") or []:
        count = int(row["count"])
        for index in range(1, count + 1):
            name = row["name"] if count == 1 else f"{row['name']} {index}"
            meshes[name] = _box_mesh(row["size_mm"])
    return meshes



def test_corner_block(params, *, frames_m=None, leg_mm: float = TEST_CORNER_MM,
                      flatness_mm: float = 0.5, printer: str = "common",
                      result=None) -> dict:
    """The corner to print and measure, with the load the worst joint asks of it.

    The load is this module's own rule (HORN-163): the peak pressure at the joint
    times the tile a latch holds, divided by the latches along that tile's edge.  The
    tile is the first plywood section's widest wall, split by its braces the way
    `tiles.plan_wall` splits it, because that is the joint closest to the throat and
    the hardest to seal.  The corner itself then comes from `test_corner`, so the
    corner printed to test it is the horn's corner.
    """
    from ..domain.evidence import known_label, short_label
    from .. import response
    from . import cutlist, tiles

    result = result if result is not None else response.simulate(params)
    design = result.design
    frames = list(frames_m) if frames_m is not None else cutlist.skeleton_frames(design)
    width, height = cutlist.section_size_m(design, frames[0] + 1e-3)
    plan = tiles.plan_wall(max(width, height), frames[1] - frames[0],
                           tiles.MATERIALS["birch-ply-9"], near_throat=True)
    tile_area = max(width, height) * plan.tile_length_m
    per_tile = max(1, int(round(plan.latches / max(1, plan.tiles))))
    reports, reason = [], None
    for x_m in frames:
        w, h = cutlist.section_size_m(design, x_m)
        try:
            reports.append(joint_report(params, x_m, perimeter_m=2.0 * (w + h),
                                        tile_area_m2=tile_area,
                                        latches_per_tile=per_tile, result=result))
        except ValueError as exc:
            reason = str(exc)
    worst = max(reports, key=lambda report: report.latch_load_n or 0.0) if reports else None
    load = None if worst is None else (worst.latch_load_n or 0.0)
    corner = test_corner(load or 0.0, flatness_mm=flatness_mm,
                         leg_mm=leg_mm, printer=printer)
    notes = list(corner.notes)
    if reason:
        notes.append(f"The load was not taken: {reason}.  The corner's sizes stand.")
    total, listed = _pieces_words(corner.parts)
    # One number for the latch, printed by the step and by the facts (round 3): a
    # builder who reads 3.5 N in one place and 4 N in the other trusts neither.
    latch_n = None if load is None else corner.rail.latch_load_n
    latch_text = "not taken" if latch_n is None else f"{latch_n:.1f} N"
    if latch_n is None:
        latch_step = ("Press the cord into the groove, then close the latch. The pull "
                      "was not taken for this run's band.")
    else:
        latch_step = (f"Press the cord into the groove, then close the latch. It pulls "
                      f"with {latch_n:.1f} N.")
    return {
        "title": "Test corner: print this first",
        "purpose": (f"A small {corner.leg_mm:.0f} mm corner you print and close with a "
                    "latch. It shows whether the foam cord seals the joint before any "
                    "plywood is cut."),
        "steps": [
            f"Print the {total} pieces: {listed}.",
            latch_step,
            (f"Measure the gap between the two walls. It should close to "
             f"{corner.gap_mm:.2f} mm, and the cord should have {corner.spare_mm:.2f} mm "
             "of travel left."),
        ],
        "csv": {"label": "Download the parts list (CSV)",
                "name": "test_corner_parts.csv",
                "href": "/portable/test_corner_parts.csv"},
        "leg_mm": corner.leg_mm,
        "rail_mm": corner.rail.length_mm,
        "pieces": total,
        "parts_summary": f"{total} pieces: {listed}",
        "segments": corner.rail.segments,
        "latches": corner.rail.latches,
        "load_per_latch_n": latch_n,
        "latch_text": latch_text,
        "cord_mm": corner.rail.gasket.cord_mm,
        "groove_depth_mm": corner.rail.gasket.groove_depth_mm,
        "groove_width_mm": corner.rail.gasket.groove_width_mm,
        "gap_mm": corner.gap_mm,
        "squeeze_mm": corner.squeeze_mm,
        "spare_mm": corner.spare_mm,
        "parts": [{"name": row["name"], "count": row["count"],
                   "size_mm": [float(size) for size in row["size_mm"]],
                   "fits": bool(row["fits"])} for row in corner.parts],
        "notes": notes,
        "worst_joint": (None if worst is None else
                        {"x_m": worst.x_m, "peak_pa": worst.peak_pa,
                         "level_db": worst.level_db}),
        "tile_area_m2": round(tile_area, 4),
        "latches_per_tile": per_tile,
        "drive": None if worst is None else worst.drive,
        "evidence": CORNER_EVIDENCE,
        "badge": short_label(CORNER_EVIDENCE),
        "evidence_text": known_label(CORNER_EVIDENCE),
        "stl_note": NO_STL_NOTE,
    }


# --------------------------------------------------------------------------- #
#  one joint
# --------------------------------------------------------------------------- #
@dataclass
class JointReport:
    x_m: float
    peak_pa: float               # the highest peak pressure across the passband
    peak_hz: float
    level_db: float              # the same, as a sound level (rms)
    allowed_gap_mm: float        # the largest bare gap that stays under the leak limit
    gasket: Gasket
    latch_load_n: float | None   # outward peak load on one latch, when the tiles are known
    drive: str
    notes: list = field(default_factory=list)


def joint_report(params, x_m: float, *, perimeter_m: float, seal_depth_m: float = 0.02,
                 flatness_mm: float = 0.5, tile_area_m2: float | None = None,
                 latches_per_tile: int | None = None, result=None) -> JointReport:
    """Everything one joint needs, at ``x_m`` from the throat.

    ``perimeter_m`` is the length of the joint line (the frame's inner
    perimeter, or a tile's), ``seal_depth_m`` how far the leak has to travel
    through it (the frame's land, 20 mm by default).
    """
    from .. import response

    result = result if result is not None else response.simulate(params)
    f, p, u, drive = field_at(params, x_m, result)
    band = (f >= params.target.f_low) & (f <= params.target.f_high)
    if not band.any():
        raise ValueError("the simulated range does not cover the passband")
    pb, ub, fb = np.abs(p[band]), u[band], f[band]
    i = int(np.argmax(pb))
    peak = float(pb[i]) * RMS_TO_PEAK
    gap = allowed_gap_m(p[band] / ub, perimeter_m, seal_depth_m)
    load = None
    notes = []
    if tile_area_m2 is not None and latches_per_tile:
        load = peak * float(tile_area_m2) / int(latches_per_tile)
    if gap < 1e-4:
        notes.append(f"a bare joint would need a gap under {gap * 1e3:.2f} mm: gasket it")
    return JointReport(float(x_m), round(peak, 1), round(float(fb[i]), 1),
                       round(20.0 * math.log10(peak / RMS_TO_PEAK / P_REF), 1),
                       round(gap * 1e3, 3), pick_gasket(flatness_mm),
                       None if load is None else round(load, 1), drive, notes)


def rank_joints(params, positions_m, *, perimeter_m=None, **kw) -> list:
    """Every joint, the hardest to seal first (the highest peak pressure).

    ``perimeter_m`` defaults to the horn's own perimeter at the joint, taken as
    a circle of the local area: a lower bound for a rectangular section.
    """
    from .. import response

    result = kw.pop("result", None) or response.simulate(params)
    design = result.design
    out = []
    for x in positions_m:
        per = perimeter_m
        if per is None:
            per = 2.0 * math.sqrt(math.pi * float(design.area(float(x))))
        out.append(joint_report(params, x, perimeter_m=per, result=result, **kw))
    return sorted(out, key=lambda r: r.peak_pa, reverse=True)
