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
#  the corner rail and the test lap (HORN-228, HORN-245)
# --------------------------------------------------------------------------- #
RAIL_SECTION_MM = (30.0, 30.0)      # the rail's outer square, mm
RAIL_WALL_MM = 4.0                  # the rail's printed wall, mm
LATCH_SPACING_MM = 200.0            # one latch every 200 mm of rail
LATCH_MM = (40.0, 25.0, 20.0)       # a printed hook latch, mm
TEST_LAP_MM = 150.0                 # the leg of the two tile ends the lap is tested on
TEST_WALL_MM = 9.0                  # the plywood the test lap's tile ends are cut from
CAUL_MM = (150.0, 40.0, 18.0)       # the test lap's caul: length, width, thickness
STRAP_MM = (150.0, 25.0, 2.0)       # a 25 mm ratchet strap, as the test lap lays it


def lap_step_mm(tile_mm: float, foam_mm: float = None) -> float:
    """How far the bore steps outward at a lap, from the build-up [mm].

    The bigger section's tile lies on the smaller tile's outside face, so the
    step is the tile's thickness plus the foam left under it: the foam strip
    starts at 3 mm and is squeezed by up to ``SQUEEZE_MAX`` of its cord, so
    about 11 mm of tile and foam (HORN-245).
    """
    from . import cutlist

    foam = cutlist.FOAM_MM if foam_mm is None else float(foam_mm)
    return float(tile_mm) + foam * (1.0 - SQUEEZE_MAX)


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


def rail_mass_kg(length_mm: float, material: str = "PETG") -> float:
    """The mass of one printed rail bar: its square section less its wall [kg]."""
    from . import printing

    a = RAIL_SECTION_MM[0]
    area_mm2 = a * a - (a - 2.0 * RAIL_WALL_MM) ** 2
    return round(area_mm2 * float(length_mm) * 1e-9 * printing.DENSITY[material], 4)


def latch_mass_kg(material: str = "PETG") -> float:
    """The mass of one printed latch, as the solid its three sizes describe [kg]."""
    from . import printing

    volume = float(LATCH_MM[0] * LATCH_MM[1] * LATCH_MM[2]) * 1e-9
    return round(volume * printing.DENSITY[material], 4)


@dataclass
class TestLap:
    """The joint built and measured before the horn: two tile ends, a strap."""

    tile_mm: float
    step_mm: float               # the bore step the lap makes, mm
    foam_mm: float               # the foam strip's own thickness, mm
    squeezed_mm: tuple           # what the foam measures when it is pulled down
    parts: list = field(default_factory=list)
    notes: list = field(default_factory=list)


def test_lap(*, tile_mm: float = TEST_LAP_MM, wall_mm: float = TEST_WALL_MM) -> TestLap:
    """The lap to build and measure before the horn is made (HORN-245).

    Two tile ends of the horn's own plywood, a stiff bar on one end, a foam strip
    in the overlap, a caul and a strap: the joint B the whole horn is built of,
    150 mm of it, made from the parts a builder already has.  It answers the two
    things the app does not decide: whether one strap squeezes the foam enough,
    and which latch closes the corner rails.
    """
    from . import cutlist

    foam = float(cutlist.FOAM_MM)
    parts = [
        {"name": "tile end", "count": 2, "made": "cut",
         "size_mm": (float(tile_mm), float(tile_mm), float(wall_mm)),
         "material": f"{wall_mm:g} mm birch plywood"},
        {"name": "stiff bar", "count": 1, "made": "cut",
         "size_mm": (float(tile_mm), float(cutlist.STIFF_BAR_MM), 15.0),
         "material": "15 mm birch plywood"},
        {"name": "foam strip", "count": 1, "made": "bought",
         "size_mm": (float(tile_mm), float(cutlist.LAP_MM), foam),
         "material": "closed cell EPDM foam"},
        {"name": "caul", "count": 1, "made": "cut", "size_mm": CAUL_MM,
         "material": "18 mm plywood, curved to the tile"},
        {"name": "strap", "count": 1, "made": "bought", "size_mm": STRAP_MM,
         "material": "25 mm ratchet strap"},
    ]
    squeezed = (round(foam * (1.0 - SQUEEZE_MAX), 2), round(foam * (1.0 - SQUEEZE_MIN), 2))
    notes = [
        (f"One strap pulls the caul down on the overlap; the foam starts at {foam:.2f} mm "
         f"and should not close past {squeezed[0]:.2f} mm or stop short of "
         f"{squeezed[1]:.2f} mm."),
        (f"The bore steps outward by {lap_step_mm(wall_mm):.1f} mm at the overlap, the "
         f"way it does at every joint of the horn."),
    ]
    return TestLap(tile_mm=float(tile_mm), step_mm=round(lap_step_mm(wall_mm), 1),
                   foam_mm=round(foam, 2), squeezed_mm=squeezed, parts=parts, notes=notes)


LAP_EVIDENCE = "ANALYTICAL_ESTIMATE"


def _pieces_words(parts) -> tuple:
    """How many pieces to make, and each kind listed once (HORN-234, round 3).

    The step and the facts read this, so the lap cannot say 'three parts' above
    a list of six.  A kind of one is singular, and the last kind takes 'and'.
    """
    words = {"tile end": ("tile end", "tile ends"),
             "stiff bar": ("stiff bar", "stiff bars"),
             "foam strip": ("foam strip", "foam strips"),
             "caul": ("caul", "cauls"), "strap": ("strap", "straps")}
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
LAP_STL_NOTE = ("The test lap has no printed part, so its run writes no STL for it.  The "
                "corner rails and their latches "
                "are printed parts of the horn, and the run lists them with the rest of "
                "its printed parts.")



def test_lap_block(params, *, frames_m=None, tile_mm: float = TEST_LAP_MM,
                   result=None) -> dict:
    """The lap to build first, with the pull the worst joint asks of its strap.

    The pull is this module's own rule (HORN-163), narrowed to the lap: the peak
    pressure at the hardest joint times the seal area one strap closes, which is
    the test lap's own perimeter times the lap.  A run whose band the simulation
    does not cover keeps the lap's parts and says the pull was not taken.
    """
    from ..domain.evidence import known_label, short_label
    from .. import response
    from . import cutlist

    result = result if result is not None else response.simulate(params)
    design = result.design
    frames = list(frames_m) if frames_m is not None else cutlist.skeleton_frames(design)
    lap = test_lap(tile_mm=tile_mm)
    area_m2 = 4.0 * lap.tile_mm * 1e-3 * cutlist.LAP_MM * 1e-3
    worst, reason = None, None
    for x_m in frames[:-1]:
        w, h = cutlist.section_size_m(design, x_m)
        try:
            report = joint_report(params, x_m, perimeter_m=2.0 * (w + h), result=result)
        except ValueError as exc:
            reason = str(exc)
            continue
        if worst is None or report.peak_pa > worst.peak_pa:
            worst = report
    pull = None if worst is None else round(worst.peak_pa * area_m2, 1)
    total, listed = _pieces_words(lap.parts)
    squeezed = lap.squeezed_mm
    if pull is None:
        strap_step = ("Set the caul over the overlap and pull the strap as tight as the "
                      "ratchet goes. The pull was not taken for this run's band.")
    else:
        strap_step = f"Set the caul over the overlap and pull the strap to {pull:.0f} N."
    steps = [
        f"Cut the {total} parts: {listed}.",
        "Glue the stiff bar on the mouth-side end of one tile end, on its outside face.",
        (f"Lay the foam strip in the overlap and set the second tile end "
         f"{cutlist.LAP_MM:.0f} mm over the first, with the bar under the lap."),
        strap_step,
        (f"Measure the foam. It should close from {lap.foam_mm:.2f} mm to between "
         f"{squeezed[0]:.2f} and {squeezed[1]:.2f} mm, and the tile end should not lift."),
    ]
    notes = list(lap.notes)
    if reason:
        notes.append(f"The pull was not taken: {reason}.  The lap's parts stand.")
    return {
        "title": "Test lap: build this first",
        "purpose": (f"A {lap.tile_mm:.0f} mm lap of two tile ends, a stiff bar, a foam "
                    "strip, a caul and a strap. It shows whether one strap squeezes the "
                    "foam enough before any of the horn is cut."),
        "steps": steps,
        "csv": {"label": "Download the parts list (CSV)",
                "name": "test_lap_parts.csv",
                "href": "/portable/test_lap_parts.csv"},
        "tile_mm": lap.tile_mm,
        "pieces": total,
        "parts_summary": f"{total} pieces: {listed}",
        "strap_n": pull,
        "strap_text": "not taken" if pull is None else f"{pull:.0f} N",
        "foam_mm": lap.foam_mm,
        "squeezed_min_mm": squeezed[0],
        "squeezed_max_mm": squeezed[1],
        "step_mm": lap.step_mm,
        "lap_mm": cutlist.LAP_MM,
        "parts": [{"name": row["name"], "count": row["count"],
                   "made": row["made"], "material": row["material"],
                   "size_mm": [float(size) for size in row["size_mm"]]}
                  for row in lap.parts],
        "notes": notes,
        "worst_joint": (None if worst is None else
                        {"x_m": worst.x_m, "peak_pa": worst.peak_pa,
                         "level_db": worst.level_db}),
        "drive": None if worst is None else worst.drive,
        "evidence": LAP_EVIDENCE,
        "badge": short_label(LAP_EVIDENCE),
        "evidence_text": known_label(LAP_EVIDENCE),
        "stl_note": LAP_STL_NOTE,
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
