"""Joint step acoustics: what an area step at each frame does to the sound.

A frame between two sections may not sit flush with the duct: its inner edge
can stand into the duct (a lip) or lie back from it (a recess), over the
frame's own width. In the 1-D model that is a short stretch of the Webster
chain with a different area, so the chain carries it exactly as a plane-wave
step: pressure and volume velocity are continuous across each edge.

``step_effect`` runs the driver against the stepped horn and compares the
mouth's volume velocity, and so the on-axis level, with the smooth horn's at
the same drive. The result is labelled ONE_D_SIMULATION: a plane-wave model
of a step, without the step's own evanescent near field, which only matters
when the step is a large part of a wavelength (it is not, in 60 to 200 Hz).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

LABEL = "ONE_D_SIMULATION"


@dataclass
class Step:
    x_m: float                   # the joint's centre, from the throat
    width_m: float = 0.03        # the frame's width along the horn
    lip_mm: float = 1.0          # + stands into the duct on every side, - lies back
    aspect: float = 1.0          # width over height of the rectangular section


def _step_area(design, step: Step, x: float) -> float:
    """The duct's area inside a step: the section narrowed by the lip on each side."""
    area = float(design.area(x))
    w = math.sqrt(area * step.aspect)
    h = math.sqrt(area / step.aspect)
    e = 2.0 * step.lip_mm * 1e-3
    if w - e <= 0.0 or h - e <= 0.0:
        raise ValueError(f"a {step.lip_mm} mm lip closes the duct at {x:.3f} m")
    return (w - e) * (h - e)


def stepped_abcd(design, f, steps, n_segments: int = 200) -> tuple:
    """Two-port of the horn with the steps: [p_throat, U_throat] = M [p_mouth, U_mouth]."""
    from .. import theory

    f = np.asarray(f, dtype=float)
    edges = {0.0, float(design.length)}
    for s in steps:
        lo, hi = s.x_m - s.width_m / 2.0, s.x_m + s.width_m / 2.0
        if lo < 0.0 or hi > design.length or s.width_m <= 0.0:
            raise ValueError(f"the step at {s.x_m} m must lie on the horn, "
                             f"0 to {design.length:.3f} m")
        edges.update((lo, hi))
    grid = set(np.linspace(0.0, design.length, int(n_segments) + 1).tolist()) | edges
    xs = sorted(grid)

    def inside(x):
        for s in steps:
            if s.x_m - s.width_m / 2.0 - 1e-12 <= x <= s.x_m + s.width_m / 2.0 + 1e-12:
                return s
        return None

    one = np.ones_like(f, dtype=complex)
    zero = np.zeros_like(f, dtype=complex)
    A, B, C, D = one, zero, zero, one
    for x0, x1 in zip(xs[:-1], xs[1:]):
        if x1 - x0 <= 1e-12:
            continue
        mid = 0.5 * (x0 + x1)
        s = inside(mid)
        if s is None:
            s1, s2 = float(design.area(x0)), float(design.area(x1))
        else:
            s1, s2 = _step_area(design, s, x0), _step_area(design, s, x1)
        a, b, cc, dd = theory._segment_abcd(f, s1, s2, x1 - x0, design.c, design.rho)
        A, B, C, D = (A * a + B * cc, A * b + B * dd, C * a + D * cc, C * b + D * dd)
    return A, B, C, D


@dataclass
class StepEffect:
    f: np.ndarray
    delta_db: np.ndarray         # stepped minus smooth on-axis level, per frequency
    worst_db: float              # the largest |delta| in the passband
    worst_hz: float
    mean_db: float               # the mean delta in the passband
    label: str = LABEL
    steps: list = field(default_factory=list)


def step_effect(params, steps, result=None) -> StepEffect:
    """The level change the steps make, against the smooth horn, same drive."""
    from .. import response, theory

    steps = list(steps)
    smooth = result if result is not None else response.simulate(params)
    design = smooth.design
    f = np.asarray(smooth.f, dtype=float)
    sim = params.simulation
    A, B, C, D = stepped_abcd(design, f, steps, int(sim.segments))
    zm = theory.mouth_impedance(sim.mouth_termination, design.rm, f, design.c, design.rho)
    zt = (A * zm + B) / (C * zm + D)
    stepped = response.simulate(params, throat_impedance=zt)
    u_throat = stepped.velocity * params.driver.Sd
    u_mouth = u_throat / (C * zm + D)
    delta = 20.0 * np.log10(np.abs(u_mouth) / np.abs(smooth.U_mouth))
    band = (f >= params.target.f_low) & (f <= params.target.f_high)
    i = int(np.argmax(np.abs(delta[band])))
    return StepEffect(f, delta, round(float(np.abs(delta[band])[i]), 3),
                      round(float(f[band][i]), 1), round(float(np.mean(delta[band])), 3),
                      steps=steps)


def allowed_lip_mm(params, x_positions, *, width_m: float = 0.03, limit_db: float = 0.5,
                   result=None) -> float:
    """The largest lip, the same at every joint, that keeps the worst change under limit.

    Searched in 0.5 mm steps up to 20 mm, both into the duct and back from it.
    """
    from .. import response

    result = result if result is not None else response.simulate(params)
    best = 0.0
    for lip in np.arange(0.5, 20.01, 0.5):
        worst = max(step_effect(params, [Step(x, width_m, sign * lip) for x in x_positions],
                                result).worst_db for sign in (1.0, -1.0))
        if worst > limit_db:
            break
        best = float(lip)
    return best
