"""The spherical-cap oracle: 3-D against the Legendre series (HORN-161, ADR-0018).

One case lives here: ``piston-cap``.
"""

from __future__ import annotations

import math

from .common import Case

# The replacement oracle's four ka rows on the 0.3 m sphere: ka c / (2 pi a), stated
# as arithmetic so the plan job can name them before numpy exists.  The cap constants
# themselves live in hornflow.bem_oracles.cap; tests/test_bem_job.py checks these agree.
CAP_FREQUENCIES = (36.393, 90.984, 181.967, 363.934)
CAP_DB, CAP_PHASE_DEG = 2.0, 10.0


def frequencies() -> list:
    """The cap's four ka rows."""
    return [float(f) for f in CAP_FREQUENCIES]


def point(case: str, frequency: float, adapter) -> dict:
    """One ka of the cap oracle: |Z| and phase against the Legendre series."""
    from hornflow import bem_validate as bv

    got = bv.cap_impedance(float(frequency))
    want = bv.cap_impedance_series(float(frequency))
    phase = (math.degrees(math.atan2(got.imag, got.real))
             - math.degrees(math.atan2(want.imag, want.real)))
    ka = 2.0 * math.pi * float(frequency) * bv.CAP_RADIUS / bv.C_AIR
    return {"z": complex(got), "p": None, "elements": len(bv.cap_mesh().tris),
            "extra": {"ka": round(ka, 3),
                      "db": round(20.0 * math.log10(abs(got) / abs(want)), 3),
                      "phase_deg": round(phase, 3), "analytic": abs(want)}}


def judge(case: str, points: list) -> tuple:
    """The spherical cap: |Z| and phase against the Legendre series at four ka."""
    pairs = [(p["frequency"], float(p["db"]), float(p["phase_deg"])) for p in points]
    worst = max(pairs, key=lambda row: (abs(row[1]), abs(row[2])))
    failing = [frequency for frequency, db, phase in pairs
               if abs(db) > CAP_DB or abs(phase) > CAP_PHASE_DEG]
    result = {"band_db": CAP_DB, "band_phase_deg": CAP_PHASE_DEG,
              "points": len(pairs), "worst_db": round(abs(worst[1]), 2),
              "worst_phase_deg": round(abs(worst[2]), 2), "worst_frequency": worst[0],
              "ka": sorted({float(p.get("ka")) for p in points
                            if p.get("ka") is not None}),
              "failing_frequencies": failing}
    rows = [(f"{frequency:g}", f"{db:+.2f} dB, {phase:+.1f} deg", point_row)
            for (frequency, db, phase), point_row in zip(pairs, points)]
    return ("pass" if not failing else "fail"), result, rows


CASES = {"piston-cap": Case(name="piston-cap", oracle="cap", frequencies=frequencies,
                            point=point, judge=judge)}
