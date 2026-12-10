"""The pulsating-sphere oracle: 3-D against the analytic field (ADR-0018).

One case lives here: ``sphere``.  Its frequencies, its measured point and its judge
are together, so a reader of the workflow goes to one module and sees the whole
question (HORN-194).
"""

from __future__ import annotations

from .common import Case

SPHERE_FREQUENCIES = (60.0, 200.0)
SPHERE_PERCENT = 2.0            # real and imaginary parts, of the analytic magnitude


def frequencies() -> list:
    """The sphere's two frequencies."""
    return [float(f) for f in SPHERE_FREQUENCIES]


def point(case: str, frequency: float, adapter) -> dict:
    """One frequency: the analytic field against the solve, as the percent error."""
    from hornflow import bem_validate as bv

    out = bv.sphere_pressure(float(frequency))
    return {"z": None, "p": complex(out["measured"][0]), "elements": out["elements"],
            "extra": {"percent": round(float(out["percent"]), 3),
                      "analytic": abs(complex(out["analytic"][0]))}}


def judge(case: str, points: list) -> tuple:
    """The pulsating sphere: measured against the analytic field, worst of two ranges."""
    pairs = [(p["frequency"], float(p["percent"])) for p in points]
    worst = max(pairs, key=lambda pair: pair[1])
    failing = [frequency for frequency, value in pairs if value > SPHERE_PERCENT]
    result = {"band_percent": SPHERE_PERCENT, "points": len(pairs),
              "worst_percent": round(worst[1], 2), "worst_frequency": worst[0],
              "failing_frequencies": failing}
    rows = [(f"{frequency:g}", f"{value:.2f} percent", point_row)
            for (frequency, value), point_row in zip(pairs, points)]
    return ("pass" if not failing else "fail"), result, rows


CASES = {"sphere": Case(name="sphere", oracle="sphere", frequencies=frequencies,
                        point=point, judge=judge)}
