"""Bring a measurement to the model's distance and drive level."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np


@dataclass
class Aligned:
    """A measurement after the distance and drive rules, with the rules named."""

    freq_hz: np.ndarray
    spl_db: np.ndarray
    rules: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    on_ground: bool | None = None
    source_name: str = ""
    distance_m: float | None = None
    drive_vrms: float | None = None


def align(measurement, model_distance_m: float, model_vrms: float,
          mouth_diagonal_m: float) -> Aligned:
    """Scale SPL to ``model_distance_m`` and ``model_vrms``; record every rule."""
    if measurement.kind != "spl":
        raise ValueError("align needs an SPL measurement, not impedance")
    if measurement.distance_m is None:
        raise ValueError("distance_m is required to align an SPL measurement")
    if measurement.drive_vrms is None:
        raise ValueError("drive_vrms is required to align an SPL measurement")
    if model_distance_m <= 0.0 or model_vrms <= 0.0:
        raise ValueError("the model distance and drive must be positive")
    distance = float(measurement.distance_m)
    drive = float(measurement.drive_vrms)
    rules: list[str] = []
    warnings: list[str] = []
    delta_distance = 20.0 * math.log10(distance / float(model_distance_m))
    if abs(delta_distance) > 1e-9:
        rules.append(f"distance {distance:g} m to {float(model_distance_m):g} m: "
                     f"{delta_distance:+.2f} dB")
    delta_drive = 20.0 * math.log10(float(model_vrms) / drive)
    if abs(delta_drive) > 1e-9:
        rules.append(f"drive {drive:g} V to {float(model_vrms):g} V: "
                     f"{delta_drive:+.2f} dB")
    if distance < 2.0 * float(mouth_diagonal_m):
        warnings.append(
            f"near field: level and shape are not comparable below "
            f"{2.0 * float(mouth_diagonal_m):g} m (measured at {distance:g} m)")
    return Aligned(
        freq_hz=np.asarray(measurement.freq_hz, dtype=float),
        spl_db=np.asarray(measurement.spl_db, dtype=float) + delta_distance + delta_drive,
        rules=rules, warnings=warnings, on_ground=measurement.on_ground,
        source_name=measurement.source_name, distance_m=distance,
        drive_vrms=drive)
