"""The model-check case and its mesh-level diagnosis (HORN-152, ADR-0018).

Two cases live here: ``model-check`` (a record case) and ``mc-level2`` (a diagnostic
that repeats the failing frequencies at 10 304 elements, so the mesh half of the
96.1 Hz question is read beside the standard rows).
"""

from __future__ import annotations

import math

from hornflow import bem_validate as bv

from .common import Case, _band

MODEL_CHECK_DB = 3.0
DIAGNOSTIC_FREQUENCIES = {"mc-level2": (91.206, 96.107, 101.272)}
DIAGNOSTIC_SIDES = {"mc-level2": 8}   # 4 is the gate's 5 152 elements
# A case that states its own formulation, so the record cannot inherit a stale one from
# an earlier solve in the same process.
CASE_FORMULATION = {"mc-level2": "single layer"}


def frequencies(case: str = "model-check") -> list:
    """The 24 reference frequencies, or the diagnosis triad."""
    if case in DIAGNOSTIC_FREQUENCIES:
        return [float(f) for f in DIAGNOSTIC_FREQUENCIES[case]]
    return _band()


def point(case: str, frequency: float, adapter) -> dict:
    """One frequency: 3-D |Z| against the 1-D value, free-standing, at the case's level."""
    sides = DIAGNOSTIC_SIDES.get(case, 4)
    return _model_check_point(float(frequency), adapter, sides=sides)


def _model_check_point(frequency: float, adapter, *, sides: int = 4) -> dict:
    """One frequency of the model check: 3-D |Z| against the 1-D value, free-standing.

    ``sides`` is the mesh level: 4 is the gate's 5 152 elements and 8 is the 10 304 the
    diagnostic repeats the three failing frequencies on.
    """
    import numpy as np

    elements, _seconds, z = bv._measure(float(frequency), sides, bv.WALLS_MM[0])
    z_1d = complex(bv._one_dimensional([float(frequency)])[0][0])
    return {"z": complex(z), "p": None, "elements": int(elements),
            "extra": {"z_1d_re": z_1d.real, "z_1d_im": z_1d.imag,
                      "db": 20.0 * math.log10(abs(z) / abs(z_1d))}}


def judge(case: str, points: list) -> tuple:
    """A record case is judged against the 3 dB band; the diagnostic carries no verdict."""
    if case in DIAGNOSTIC_FREQUENCIES:
        return _judge_diagnostic(case, points)
    pairs = [(p["frequency"], float(p["db"])) for p in points]
    worst = max(pairs, key=lambda pair: abs(pair[1]))
    failing = [frequency for frequency, value in pairs if abs(value) > MODEL_CHECK_DB]
    result = {"band_db": MODEL_CHECK_DB, "points": len(pairs),
              "worst_db": round(abs(worst[1]), 2), "worst_frequency": worst[0],
              "worst_signed_db": round(worst[1], 2), "failing_frequencies": failing}
    rows = [(f"{frequency:g}", f"{value:+.2f} dB", point_row)
            for (frequency, value), point_row in zip(pairs, points)]
    return ("pass" if not failing else "fail"), result, rows


def _judge_diagnostic(case: str, points: list) -> tuple:
    """A diagnostic: the numbers and the dB against 1-D, with no band and no verdict.

    The two cases exist to tell the mesh level and the formulation apart, so they must
    never read as a gate: the band is None, the verdict is "diagnostic", and the
    summary says so at the top level as well.
    """
    pairs = [(p["frequency"], float(p["db"])) for p in points]
    result = {"diagnostic": True, "band_db": None, "points": len(pairs),
              "formulations": sorted({str(p.get("formulation") or "single layer")
                                      for p in points}),
              "elements": sorted({int(p.get("elements") or 0) for p in points}),
              "db": [[frequency, round(value, 2)] for frequency, value in pairs]}
    rows = [(f"{frequency:g}", f"{value:+.2f} dB", point_row)
            for (frequency, value), point_row in zip(pairs, points)]
    return "diagnostic", result, rows


def _diagnostic_frequencies() -> list:
    return frequencies("mc-level2")


CASES = {
    "model-check": Case(name="model-check", oracle="harness", frequencies=frequencies,
                        point=point, judge=judge),
    "mc-level2": Case(name="mc-level2", oracle="harness",
                      frequencies=_diagnostic_frequencies, point=point, judge=judge,
                      diagnostic=True, formulation="single layer"),
}
