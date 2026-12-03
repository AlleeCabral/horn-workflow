"""Measured against modelled: deviation, third-octave rows and one diary entry."""

from __future__ import annotations

import datetime
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

THIRD_OCTAVE_HZ = (50.0, 63.0, 80.0, 100.0, 125.0, 160.0, 200.0, 250.0)


@dataclass
class Comparison:
    """The deviation of one aligned measurement from the matching model."""

    freq_hz: np.ndarray
    deviation_db: np.ndarray
    third_octave: list
    worst_db: float
    worst_hz: float | None
    label: str = "MEASURED"
    source_name: str = ""
    rules: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    on_ground: bool | None = None
    three_d: dict | None = None


def _at(curve: dict, frequencies) -> np.ndarray:
    model_f = np.asarray(curve["f_hz"], dtype=float)
    model_spl = np.asarray(curve["spl_db"], dtype=float)
    return np.interp(np.log10(np.asarray(frequencies, dtype=float)),
                     np.log10(model_f), model_spl)


def _third_octave(frequencies, deviation) -> list:
    rows = []
    for center in THIRD_OCTAVE_HZ:
        low, high = center / 2.0 ** (1.0 / 6.0), center * 2.0 ** (1.0 / 6.0)
        mask = (frequencies >= low) & (frequencies <= high)
        mean = float(np.mean(deviation[mask])) if np.any(mask) else None
        rows.append({"hz": center, "mean_db": mean})
    return rows


def _worst(frequencies, deviation) -> tuple:
    mask = (frequencies >= 50.0) & (frequencies <= 250.0)
    if not np.any(mask):
        return 0.0, None
    band = np.abs(deviation[mask])
    index = int(np.argmax(band))
    return float(deviation[mask][index]), float(frequencies[mask][index])


def compare(aligned, model_curves: dict) -> Comparison:
    """Compare an aligned measurement with the model that matches its ground case."""
    model = model_curves.get("ground") if aligned.on_ground else model_curves.get("free")
    if model is None:
        model = model_curves.get("free") or model_curves.get("ground") or model_curves
    frequencies = np.asarray(aligned.freq_hz, dtype=float)
    deviation = np.asarray(aligned.spl_db, dtype=float) - _at(model, frequencies)
    worst_db, worst_hz = _worst(frequencies, deviation)
    three_d = None
    curve_3d = model_curves.get("three_d")
    if curve_3d:
        dev_3d = np.asarray(aligned.spl_db, dtype=float) - _at(curve_3d, frequencies)
        rows = _third_octave(frequencies, dev_3d)
        badge = str(curve_3d.get("badge") or "3-D BEM, not validated")
        for row in rows:
            row["badge"] = badge
        worst_3d, hz_3d = _worst(frequencies, dev_3d)
        three_d = {"badge": badge, "rows": rows, "worst_db": worst_3d,
                   "worst_hz": hz_3d}
    return Comparison(
        freq_hz=frequencies, deviation_db=deviation,
        third_octave=_third_octave(frequencies, deviation),
        worst_db=worst_db, worst_hz=worst_hz, label="MEASURED",
        source_name=str(getattr(aligned, "source_name", "")),
        rules=list(getattr(aligned, "rules", []) or []),
        warnings=list(getattr(aligned, "warnings", []) or []),
        on_ground=getattr(aligned, "on_ground", None), three_d=three_d)


def store_comparison(run_dir, comparison: Comparison) -> dict:
    """Append one measurement entry to the run's diary, through the state writer."""
    from ..io.state_store import update_state

    entry = {
        "kind": "measurement",
        "source_name": comparison.source_name,
        "rules": list(comparison.rules),
        "warnings": list(comparison.warnings),
        "worst_db": comparison.worst_db,
        "worst_hz": comparison.worst_hz,
        "label": comparison.label,
        "created_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }

    def append(state):
        state.extra.setdefault("measurements", []).append(entry)
        return entry

    return update_state(Path(run_dir) / "state.json", append)
