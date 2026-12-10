"""The baffled-piston oracle: 3-D against Rayleigh (HORN-142, ADR-0018).

One case lives here: ``piston``.
"""

from __future__ import annotations

import math

from .common import Case

PISTON_FREQUENCIES = (84.0, 210.0, 420.0)   # ka 0.2, 0.5 and 1.0 on the 0.13 m throat
PISTON_DB, PISTON_PHASE_DEG = 2.0, 10.0


def frequencies() -> list:
    """The piston's three ka rows."""
    return [float(f) for f in PISTON_FREQUENCIES]


def point(case: str, frequency: float, adapter) -> dict:
    """One ka of the piston: |Z| and phase against Rayleigh's R1 and X1."""
    from hornflow import bem_validate as bv

    got = bv.piston_impedance(float(frequency))
    want = bv.piston_impedance_analytic(float(frequency))
    phase = (math.degrees(math.atan2(got.imag, got.real))
             - math.degrees(math.atan2(want.imag, want.real)))
    return {"z": complex(got), "p": None, "elements": len(bv.piston_mesh().tris),
            "extra": {"db": round(20.0 * math.log10(abs(got) / abs(want)), 3),
                      "phase_deg": round(phase, 3), "analytic": abs(want)}}


def judge(case: str, points: list) -> tuple:
    """The baffled piston: |Z| and phase against Rayleigh, ka 0.2, 0.5 and 1.0."""
    pairs = [(p["frequency"], float(p["db"]), float(p["phase_deg"])) for p in points]
    worst = max(pairs, key=lambda row: (abs(row[1]), abs(row[2])))
    failing = [frequency for frequency, db, phase in pairs
               if abs(db) > PISTON_DB or abs(phase) > PISTON_PHASE_DEG]
    result = {"band_db": PISTON_DB, "band_phase_deg": PISTON_PHASE_DEG,
              "points": len(pairs), "worst_db": round(abs(worst[1]), 2),
              "worst_phase_deg": round(abs(worst[2]), 2), "worst_frequency": worst[0],
              "failing_frequencies": failing}
    rows = [(f"{frequency:g}", f"{db:+.2f} dB, {phase:+.1f} deg", point_row)
            for (frequency, db, phase), point_row in zip(pairs, points)]
    return ("pass" if not failing else "fail"), result, rows


CASES = {"piston": Case(name="piston", oracle="piston", frequencies=frequencies,
                        point=point, judge=judge)}
