"""The D1 harness: convergence, wall sensitivity, the solver check and the verdicts.

Split out of ``hornflow/bem_validate.py`` (HORN-194).  Nothing here builds an oracle
mesh; it compares the solves against the 1-D model and the AKABAK export.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from .common import (CHANNEL_CURVE, CONTROLS, D1_HIGH_DB, D1_LOW_DB, D1_SOLVER_DB,
                     DESIGN_CURVES, REFERENCE, REFERENCE_DIR, WALLS_MM, _finish,
                     _measure_pair, _one_dimensional, decibels, finish_at,
                     peak_frequency, ratio)

def convergence(frequency: float, sides, *, wall_mm: float = WALLS_MM[0],
                measure=None, reference=None) -> list[dict]:
    """One row per mesh: sides, elements, seconds, |Z|/|Z_1D| and its decibels."""
    measure = measure or _measure
    want = complex(reference) if reference is not None else _reference(frequency)
    rows = []
    for count in sides:
        elements, seconds, z = measure(float(frequency), int(count), float(wall_mm))
        magnitude = ratio(z, want)
        rows.append({"sides": int(count), "elements": int(elements),
                     "seconds": float(seconds), "ratio": magnitude,
                     "db": decibels(magnitude)})
    return rows


def wall_sensitivity(frequencies, *, walls=WALLS_MM, sides: int = 8,
                     pair=None) -> list[dict]:
    """The 80 against 120 mm difference in throat impedance and in on-axis SPL."""
    pair = pair or _measure_pair
    thin, thick = float(walls[0]), float(walls[1])
    rows = []
    for frequency in frequencies:
        z_thin, p_thin = pair(float(frequency), int(sides), thin)[2:]
        z_thick, p_thick = pair(float(frequency), int(sides), thick)[2:]
        rows.append({"frequency": float(frequency),
                     "impedance_db": decibels(ratio(z_thick, z_thin)),
                     "spl_db": decibels(ratio(p_thick, p_thin))})
    return rows


def reference(design: str, curve: str, folder=None) -> tuple:
    """``(frequency, values)`` of one AKABAK export; pressure curves are dB SPL."""
    from .. import bem

    folder = Path(folder or REFERENCE_DIR)
    path = folder / f"Akabak-{design}-{curve}.vips"
    parsed = bem.parse_any(path.read_text(encoding="utf-8", errors="replace"))
    labels = list(parsed["curves"])
    wanted = next((name for name in labels if name.startswith(curve)), labels[0])
    return (np.asarray(parsed["freq"], dtype=float),
            np.asarray(parsed["curves"][wanted], dtype=float))


def magnitude(design: str, curve: str, folder=None) -> tuple:
    """``(frequency, amplitude)`` of one AKABAK export, with no dB conversion.

    A Peak column (LE1, LE4) and a SoundPressure column (Mic1, LE5) both come back
    as the stored amplitude, which is what an amplitude ratio needs.
    """
    from .. import bem

    folder = Path(folder or REFERENCE_DIR)
    parsed = bem.parse_any((folder / f"Akabak-{design}-{curve}.vips").read_text(
        encoding="utf-8", errors="replace"))
    labels = list(parsed["magnitude"])
    wanted = next((name for name in labels if name.startswith(curve)), labels[0])
    return (np.asarray(parsed["freq"], dtype=float),
            np.asarray(parsed["magnitude"][wanted], dtype=float))


def channels(freq, data: dict, design: str, folder=None) -> dict:
    """The per-frequency difference on every channel this design exports."""
    freq = np.asarray(freq, dtype=float)
    out: dict = {}
    for name, curve in CHANNEL_CURVE.items():
        if curve not in DESIGN_CURVES.get(design, ()):
            continue
        ref_freq, ref_values = reference(design, curve, folder)
        want = np.interp(freq, ref_freq, ref_values)
        if name == "z_db":
            values = 20.0 * np.log10(np.abs(np.asarray(data["z"], dtype=complex)) / want)
        elif name == "spl_db":
            values = np.asarray(data["spl_db"], dtype=float) - want
        else:
            # AKABAK's LE1 is labelled Peak; the driver model carries rms.
            values = 20.0 * np.log10(np.sqrt(2.0) * np.abs(np.asarray(data["excursion"]))
                                     / want)
        out[name] = [[float(f), float(v)] for f, v in zip(freq, values)]
    return out


def worst_of(rows: dict) -> dict:
    """The largest ``|dB|`` of each channel, the number the band is read against."""
    return {name: max(abs(value) for _f, value in values) for name, values in rows.items()}


def solver_verdict(worst: dict) -> dict:
    """The D1 solver check: every channel within 2 dB of AKABAK on the 24 frequencies."""
    channels_pass = {name: abs(float(value)) <= D1_SOLVER_DB for name, value in worst.items()}
    return {"band_db": D1_SOLVER_DB, "channels": channels_pass,
            "passed": bool(channels_pass) and all(channels_pass.values())}


def control_verdict(design: str, worst: dict) -> dict:
    """A negative control passes when the check REJECTS it: some channel over the band."""
    over = {name: abs(float(value)) > D1_SOLVER_DB for name, value in worst.items()}
    return {"design": design, "over_band": over, "failed": any(over.values())}


def triangulation(*, sides: int = 4, wall_mm: float = WALLS_MM[0], measure=None,
                  folder=None) -> dict:
    """Which of the three is the odd one out, on the 24 reference frequencies.

    (a) the 1-D Webster model free-standing, (b) the headless 3-D solve, (c) AKABAK.
    All three report the throat impedance and the pressure at Mic1 per unit throat
    volume velocity, so the driver model is out of the loop.
    """
    measure = measure or _measure_pair
    mic_f, mic_spl = reference(REFERENCE, "Mic1", folder)
    freq = np.asarray(mic_f, dtype=float)
    q_f, q_peak = magnitude(REFERENCE, "LE4", folder)
    z_f, z_akabak = magnitude(REFERENCE, "RadImp1", folder)
    z_1d, pq_1d = _one_dimensional(freq)
    z_ak = np.interp(freq, z_f, z_akabak)
    pq_ak = (P_REF_PA * 10.0 ** (np.interp(freq, mic_f, mic_spl) / 20.0)
             * np.sqrt(2.0) / np.interp(freq, q_f, q_peak))
    rows = []
    for i, f in enumerate(freq):
        one = measure(float(f))          # one solve gives both channels
        z_bem, p_bem = complex(one[2]), complex(one[3])
        rows.append({"frequency": float(f),
                     "z_1d": abs(z_1d[i]), "z_bem": abs(z_bem), "z_akabak": float(z_ak[i]),
                     "z_bem_minus_1d": float(20.0 * np.log10(abs(z_bem) / abs(z_1d[i]))),
                     "z_akabak_minus_1d": float(20.0 * np.log10(z_ak[i] / abs(z_1d[i]))),
                     "pq_1d": float(pq_1d[i]), "pq_bem": abs(p_bem),
                     "pq_akabak": float(pq_ak[i]),
                     "pq_bem_minus_1d": float(20.0 * np.log10(abs(p_bem) / pq_1d[i])),
                     "pq_akabak_minus_1d": float(20.0 * np.log10(pq_ak[i] / pq_1d[i]))})
    peaks = {"z_1d": peak_frequency(freq, z_1d),
             "z_bem": peak_frequency(freq, [row["z_bem"] for row in rows]),
             "z_akabak": peak_frequency(freq, z_ak),
             "pq_1d": peak_frequency(freq, pq_1d),
             "pq_bem": peak_frequency(freq, [row["pq_bem"] for row in rows]),
             "pq_akabak": peak_frequency(freq, pq_ak)}
    return {"rows": rows, "peaks": peaks, "frequency": np.asarray(freq, dtype=float)}


STAGE_A_FREQUENCIES = (60.0, 100.0, 150.0)
P_REF_PA = 20.0e-6


def stage_a(frequencies=STAGE_A_FREQUENCIES, *, measure=None, folder=None) -> dict:
    """Stage A: the solver alone, with no driver model in the loop.

    Two channels at the chosen frequencies: the throat radiation impedance against
    `RadImp1`, and the pressure at the Mic1 point per unit throat volume velocity
    against `Mic1` over `LE4`. Both are amplitude ratios, so neither the drive
    level nor the rear enclosure can enter.
    """
    measure = measure or _measure_pair
    mic_f, mic_spl = reference(REFERENCE, "Mic1", folder)
    q_f, q_peak = magnitude(REFERENCE, "LE4", folder)
    z_f, z_ref = magnitude(REFERENCE, "RadImp1", folder)
    rows = []
    for frequency in frequencies:
        measured = measure(float(frequency))
        z_bem, p_bem = complex(measured[2]), complex(measured[3])
        spl = float(np.interp(frequency, mic_f, mic_spl))
        q_at = float(np.interp(frequency, q_f, q_peak))
        # peak pressure from the rms-referenced SPL, over the peak volume velocity
        pq_ref = P_REF_PA * 10.0 ** (spl / 20.0) * np.sqrt(2.0) / q_at
        rows.append({"frequency": float(frequency),
                     "z_bem": abs(z_bem), "z_ref": float(np.interp(frequency, z_f, z_ref)),
                     "pq_bem": abs(p_bem), "pq_ref": float(pq_ref),
                     "z_db": float(20.0 * np.log10(abs(z_bem)
                                                   / float(np.interp(frequency, z_f, z_ref)))),
                     "pq_db": float(20.0 * np.log10(abs(p_bem) / float(pq_ref)))})
    worst = {name: max(abs(row[name]) for row in rows) for name in ("z_db", "pq_db")}
    return {"rows": rows, "worst": worst, "verdict": solver_verdict(worst)}


def solver_check(*, sides: int = 4, wall_mm: float = WALLS_MM[0], measure=None,
                 finish=None, folder=None) -> dict:
    """The D1 solver check: 3-D BEM against ``Rad1_23Sept26`` on its 24 frequencies.

    One solve per frequency gives both the throat impedance and the mic pressure,
    so the three channels (impedance, SPL, excursion) come from the same dataset.
    """
    measure = measure or _measure_pair
    finish = finish or _finish
    freq, _spl = reference(REFERENCE, "Mic1", folder)
    measured = [measure(float(f)) for f in freq]
    data = {"z": np.array([row[2] for row in measured], dtype=complex),
            "spl_db": None, "excursion": None}
    done = finish(data["z"], np.array([row[3] for row in measured], dtype=complex))
    data["spl_db"], data["excursion"] = done["spl_db"], done["excursion"]
    rows = channels(freq, data, REFERENCE, folder)
    worst = worst_of(rows)
    return {"frequency": np.asarray(freq, dtype=float), "data": data, "rows": rows,
            "worst": worst, "elements": [row[0] for row in measured],
            "seconds": [row[1] for row in measured],
            "verdict": solver_verdict(worst),
            "controls": {design: control_verdict(design, worst_of(
                channels(freq, data, design, folder))) for design in CONTROLS}}


def verdict(rows: list[dict]) -> str:
    """The best ratio, read against the ADR's 1 to 2 dB band.

    This is the convergence trend against the 1-D reference, not the D1 solver
    check (which is 3-D against AKABAK on the 24 frequencies); the two numbers are
    near enough in size that the band is stated here.
    """
    if not rows:
        return "no rows"
    best = min(row["db"] for row in rows)
    if best < D1_LOW_DB:
        return (f"{best:.2f} dB: tighter than the {D1_LOW_DB:g} dB floor, check the "
                "reference is like for like")
    if best <= D1_HIGH_DB:
        return f"{best:.2f} dB: inside the {D1_LOW_DB:g} to {D1_HIGH_DB:g} dB band"
    return f"{best:.2f} dB: outside the {D1_LOW_DB:g} to {D1_HIGH_DB:g} dB band"


def _table(rows: list[dict], columns: list[str]) -> str:
    head = "| " + " | ".join(columns) + " |"
    rule = "|" + "|".join("---" for _ in columns) + "|"
    body = []
    for row in rows:
        cells = []
        for name in columns:
            value = row[name]
            cells.append(f"{value:.3f}" if isinstance(value, float) else str(value))
        body.append("| " + " | ".join(cells) + " |")
    return "\n".join([head, rule, *body])
