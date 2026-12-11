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
# D1's model check: 1-D against 3-D within 3 dB is consistent, and above that the
# difference is explained, never hidden.  The tolerance RANGE (0.5 to 20 dB) only
# limits what tolerance a person may set for an import, so it is not a pass band
# here: a good agreement must not fail for being too good.
LEVEL_DB = 3.0
# Two models that agree to nothing at all are one number copied, not a
# measurement: a miswired adapter.
IDENTICAL_DB = 0.01
IDENTICAL_MS = 0.001
IDENTICAL_REASON = (
    "every point is identical to the 1-D answer (level under 0.01 dB and delay "
    "under 0.001 ms): a miswired adapter, not a measurement")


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
    """The 3-D signal against the 1-D model: the delay and the level.

    The delay is D1's plan band, half a millisecond.  The level is D1's model
    check, 3 dB either way: within it the two models are consistent, above it
    the difference is an explained one.  There is no lower floor, because a good
    agreement failing for being too good is how a pass band stops meaning
    anything.  One failure is separate: every point identical to the 1-D answer
    is a miswired adapter, and says so in its own words.
    """
    from hornflow.app.curves import group_delay_ms

    frequencies = [float(p["frequency"]) for p in points]
    three_d = [complex(p["p_re"], p["p_im"]) for p in points]
    one_d = [complex(p["pq_1d_re"], p["pq_1d_im"]) for p in points]
    one_d_delay = group_delay_ms(frequencies, one_d)
    delay = [a - b for a, b in zip(group_delay_ms(frequencies, three_d),
                                   one_d_delay)]
    level = [20.0 * math.log10(abs(a) / abs(b)) for a, b in zip(three_d, one_d)]
    identical = all(abs(d) < IDENTICAL_MS and abs(l) < IDENTICAL_DB
                    for d, l in zip(delay, level))
    # Judged at the precision the result prints, so "3 dB or less" is what a
    # reader sees: a level that rounds to 3.00 passes.
    failing = [frequency for frequency, d, l
               in zip(frequencies, delay, level)
               if round(abs(d), 3) > GROUP_DELAY_MS or round(abs(l), 2) > LEVEL_DB]
    reason = None
    if identical:
        failing = list(frequencies)
        reason = IDENTICAL_REASON
    worst_delay = max(range(len(delay)), key=lambda index: abs(delay[index]))
    worst_level = max(range(len(level)), key=lambda index: abs(level[index]))
    result = {"band_ms": GROUP_DELAY_MS, "limit_db": LEVEL_DB,
              "identical": identical, "reason": reason,
              "identical_guard": {"level_db": IDENTICAL_DB, "delay_ms": IDENTICAL_MS},
              "points": len(points),
              "worst_delay_ms": round(abs(delay[worst_delay]), 3),
              "worst_delay_frequency": frequencies[worst_delay],
              "worst_level_db": round(abs(level[worst_level]), 2),
              "worst_level_frequency": frequencies[worst_level],
              "delay_1d_ms": _one_d_delay(frequencies, one_d_delay),
              "delay_ms": _delay_model(),
              "failing_frequencies": failing}
    rows = [(f"{frequency:g}", f"delay {d:+.3f} ms, level {l:+.2f} dB", point_row)
            for frequency, d, l, point_row
            in zip(frequencies, delay, level, points)]
    return ("pass" if not failing else "fail"), result, rows


def _one_d_delay(frequencies: list, delays: list) -> dict:
    """The 1-D group delay across the reference frequencies, in one record.

    The smallest, the middle and the largest of the 24 values, each with the
    frequency it sits on: the case owns these numbers, so no document quotes a
    hand sum.
    """
    import statistics

    pairs = [(float(f), float(d)) for f, d in zip(frequencies, delays)
             if math.isfinite(float(d))]
    if not pairs:
        return {"min": None, "median": None, "max": None,
                "min_frequency": None, "median_frequency": None,
                "max_frequency": None}
    low = min(pairs, key=lambda pair: pair[1])
    high = max(pairs, key=lambda pair: pair[1])
    median = statistics.median([d for _f, d in pairs])
    middle = min(pairs, key=lambda pair: abs(pair[1] - median))
    return {"min": round(low[1], 3), "min_frequency": low[0],
            "median": round(median, 3), "median_frequency": middle[0],
            "max": round(high[1], 3), "max_frequency": high[0]}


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
