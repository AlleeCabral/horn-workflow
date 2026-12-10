"""The wall-thickness cases: the 80 mm wall against a thicker one (ADR-0018).

Two cases live here: ``walls-120`` and ``walls-160``.
"""

from __future__ import annotations

import math

from .common import Case, _band

WALL_THICK_MM = {"walls-120": 120.0, "walls-160": 160.0}
WALL_SPL_DB = 0.5               # the ADR's modelling assumption, 80 against 120 mm


def frequencies() -> list:
    """The 24 reference frequencies: a wall comparison is read across the band."""
    return _band()


def point(case: str, frequency: float, adapter) -> dict:
    """One frequency: the 80 mm wall against the case's acoustic wall."""
    from hornflow import bem_validate as bv

    thick = WALL_THICK_MM[case]
    elements_thin, _s1, z_thin, p_thin = bv._measure_pair(float(frequency), 4,
                                                          bv.WALLS_MM[0])
    elements_thick, _s2, z_thick, p_thick = bv._measure_pair(float(frequency), 4, thick)
    return {"z": complex(z_thick), "p": complex(p_thick), "elements": int(elements_thick),
            "extra": {"wall_mm": thick, "elements_thin": int(elements_thin),
                      "impedance_db": 20.0 * math.log10(abs(z_thick) / abs(z_thin)),
                      "spl_db": 20.0 * math.log10(abs(p_thick) / abs(p_thin)),
                      "z_thin_re": z_thin.real, "z_thin_im": z_thin.imag,
                      "p_thin_re": p_thin.real, "p_thin_im": p_thin.imag}}


def judge(case: str, points: list) -> tuple:
    """The wall difference: the impedance and SPL means, worst SPL against the band."""
    impedance = [float(p["impedance_db"]) for p in points]
    spl = [float(p["spl_db"]) for p in points]
    result = {"wall_mm": WALL_THICK_MM[case], "band_db": WALL_SPL_DB,
              "points": len(points),
              "mean_impedance_db": round(sum(impedance) / len(impedance), 2),
              "worst_impedance_db": round(max(abs(v) for v in impedance), 2),
              "mean_spl_db": round(sum(spl) / len(spl), 2),
              "worst_spl_db": round(max(abs(v) for v in spl), 2)}
    rows = [(f"{p['frequency']:g}",
             f"{p['impedance_db']:+.2f} dB |Z|, {p['spl_db']:+.2f} dB SPL", p)
            for p in points]
    return ("pass" if result["worst_spl_db"] <= WALL_SPL_DB else "fail"), result, rows


CASES = {name: Case(name=name, oracle="harness", frequencies=frequencies,
                    point=point, judge=judge) for name in WALL_THICK_MM}
