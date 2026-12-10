"""The two-monopole image oracle: the ground plane as an image body (ADR-0018).

One case lives here: ``monopole``.
"""

from __future__ import annotations

from .common import Case

MONOPOLE_FREQUENCIES = (60.0, 120.0)
MONOPOLE_DB = 1.0


def frequencies() -> list:
    """The image oracle's two frequencies."""
    return [float(f) for f in MONOPOLE_FREQUENCIES]


def point(case: str, frequency: float, adapter) -> dict:
    """One frequency: the dB of the ground pair against the analytic pair."""
    from hornflow import bem_validate as bv

    out = bv.monopole_image(float(frequency))
    return {"z": None, "p": complex(out["measured"]), "elements": out["elements"],
            "extra": {"db": round(float(out["db"]), 3),
                      "analytic": abs(complex(out["analytic"])),
                      "ground_plane_m": out["ground_plane_m"]}}


def judge(case: str, points: list) -> tuple:
    """The two-monopole image: the ground pair against the analytic pair, in dB."""
    pairs = [(p["frequency"], float(p["db"])) for p in points]
    worst = max(pairs, key=lambda pair: abs(pair[1]))
    failing = [frequency for frequency, value in pairs if abs(value) > MONOPOLE_DB]
    result = {"band_db": MONOPOLE_DB, "points": len(pairs),
              "worst_db": round(abs(worst[1]), 2), "worst_frequency": worst[0],
              "worst_signed_db": round(worst[1], 2), "failing_frequencies": failing}
    rows = [(f"{frequency:g}", f"{value:+.2f} dB", point_row)
            for (frequency, value), point_row in zip(pairs, points)]
    return ("pass" if not failing else "fail"), result, rows


CASES = {"monopole": Case(name="monopole", oracle="monopole", frequencies=frequencies,
                          point=point, judge=judge)}
