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
