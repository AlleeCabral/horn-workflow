"""The 3.8 signal case: the 3-D answer carries the signal's delay (HORN-229).

One case lives here: ``signal-3.8``.  A sweep says what the level is; a signal needs the
phase too, and a horn's phase is a delay.  The 3-D solve answers at the mic with a complex
pressure per unit throat volume velocity, so its group delay across the 24 reference
frequencies is read off that answer, and the 1-D model's own pressure, phase and all, is
the baseline the same point carries.
"""

from __future__ import annotations

import math

from .common import Case, _band, _jbl_body, _jbl_params

SIGNAL_CASE = "signal-3.8"
# The plan's band: the 3-D delay follows the 1-D model within half a millisecond.
GROUP_DELAY_MS = 0.5


def frequencies() -> list:
    """The 24 reference frequencies."""
    return _band()


def point(case: str, frequency: float, adapter) -> dict:
    """One frequency: the 3-D pressure at the mic, with the 1-D answer beside it.

    Both are pressures per unit throat volume velocity at the same mic point, so the
    phase and the level are like for like and no drive level enters.
    """
    from hornflow import bem_validate as bv

    params, body, mic = _jbl_body()
    sim = params.simulation
    z, p = adapter.exterior_response(body, frequency=float(frequency), c=sim.c,
                                     rho=sim.rho, points=mic)
    one_d = complex(bv.one_dimensional_pressure([float(frequency)])[0])
    return {"z": complex(z), "p": complex(p[0]), "elements": len(body.tris),
            "extra": {"pq_1d_re": one_d.real, "pq_1d_im": one_d.imag}}


def judge(case: str, points: list) -> tuple:
    """The 3-D signal against the 1-D model: the delay and the level, on D1's bands.

    A level tighter than the band's floor is a failure too: two models that agree to
    under 0.5 dB on every point are one number copied, not a measurement.
    """
    from hornflow.app.curves import group_delay_ms
    from hornflow.physics.solvers.bem_manual import TOLERANCE_RANGE_DB

    low_db, high_db = (float(value) for value in TOLERANCE_RANGE_DB)
    frequencies = [float(p["frequency"]) for p in points]
    three_d = [complex(p["p_re"], p["p_im"]) for p in points]
    one_d = [complex(p["pq_1d_re"], p["pq_1d_im"]) for p in points]
    delay = [a - b for a, b in zip(group_delay_ms(frequencies, three_d),
                                   group_delay_ms(frequencies, one_d))]
    level = [20.0 * math.log10(abs(a) / abs(b)) for a, b in zip(three_d, one_d)]
    failing = [frequency for frequency, d, l
               in zip(frequencies, delay, level)
               if abs(d) > GROUP_DELAY_MS or not (low_db <= abs(l) <= high_db)]
    worst_delay = max(range(len(delay)), key=lambda index: abs(delay[index]))
    worst_level = max(range(len(level)), key=lambda index: abs(level[index]))
    result = {"band_ms": GROUP_DELAY_MS, "band_db": [low_db, high_db],
              "points": len(points),
              "worst_delay_ms": round(abs(delay[worst_delay]), 3),
              "worst_delay_frequency": frequencies[worst_delay],
              "worst_level_db": round(abs(level[worst_level]), 2),
              "worst_level_frequency": frequencies[worst_level],
              "delay_ms": _delay_model(),
              "failing_frequencies": failing}
    rows = [(f"{frequency:g}", f"delay {d:+.3f} ms, level {l:+.2f} dB", point_row)
            for frequency, d, l, point_row
            in zip(frequencies, delay, level, points)]
    return ("pass" if not failing else "fail"), result, rows


def _delay_model() -> dict:
    """The two delays the comparison is told about: the path's and the mic's.

    A pressure at a mic judged against a model referenced to the throat carries both,
    and the fold keeps its centreline length equal to the straight design's, so the 1-D
    design states the path without a second geometry.
    """
    from hornflow import theory

    params = _jbl_params()
    sim = params.simulation
    design = theory.solve_design(params.horn, params.target, c=sim.c, rho=sim.rho)
    path_ms = float(design.length) / float(sim.c) * 1e3
    observation_m = float(sim.observation_distance)
    mouth_ms = observation_m / float(sim.c) * 1e3
    return {"path_ms": round(path_ms, 3), "mouth_ms": round(mouth_ms, 3),
            "total_ms": round(path_ms + mouth_ms, 3), "observation_m": observation_m}


CASES = {SIGNAL_CASE: Case(name=SIGNAL_CASE, oracle="harness", frequencies=frequencies,
                           point=point, judge=judge)}
