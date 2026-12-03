"""Read a REW text export: units from the column header, no assumed context."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass
class Measurement:
    """One measured curve and the context it was taken with."""

    freq_hz: np.ndarray
    spl_db: np.ndarray
    phase_deg: np.ndarray | None
    kind: str                    # "spl" or "impedance"
    distance_m: float | None
    drive_vrms: float | None
    on_ground: bool | None
    source_name: str


def _fields(line: str, *, header: bool = False) -> list[str]:
    """Split a REW line; a decimal comma is accepted with ; or tab separators."""
    if ";" in line:
        return [part.strip().replace(",", ".") for part in line.split(";")]
    if "\t" in line:
        return [part.strip().replace(",", ".") for part in line.split("\t")]
    if "," in line:
        parts = [part.strip() for part in line.split(",")]
        if header or all(_is_number(part) for part in parts if part):
            return parts
        return [part.replace(",", ".") for part in line.split()]
    return [part.replace(",", ".") for part in line.split()]


def _is_number(text: str) -> bool:
    try:
        float(text)
        return True
    except ValueError:
        return False


def _column(columns: list[str], *needles: str) -> int | None:
    for index, name in enumerate(columns):
        low = name.lower()
        if any(needle in low for needle in needles):
            return index
    return None


def read_rew_txt(path, *, distance_m=None, drive_vrms=None,
                 on_ground=None) -> Measurement:
    """Read one REW text file; an SPL file needs the three context values."""
    path = Path(path)
    columns: list[str] | None = None
    header_line = 0
    frequencies: list[float] = []
    values: list[float] = []
    phases: list[float] = []
    has_phase = False
    for number, raw in enumerate(path.read_text(encoding="utf-8",
                                               errors="replace").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("*"):
            continue
        if columns is None:
            if not any(char.isalpha() for char in line):
                raise ValueError(f"line {number}: no column header before the data")
            columns = _fields(line, header=True)
            header_line = number
            frequency_at = _column(columns, "hz")
            kind_at = _column(columns, "db", "ohm")
            if frequency_at is None or kind_at is None:
                raise ValueError(
                    f"line {number}: the column header names no unit "
                    "(expected Hz and dB or ohm)")
            phase_at = _column(columns, "deg", "phase")
            has_phase = phase_at is not None
            kind = "spl" if "db" in columns[kind_at].lower() else "impedance"
            continue
        parts = _fields(line)
        try:
            frequencies.append(float(parts[frequency_at]))
            values.append(float(parts[kind_at]))
            if has_phase:
                phases.append(float(parts[phase_at]))
        except (IndexError, ValueError):
            raise ValueError(
                f"line {number}: expected numbers, got {raw!r}") from None
    if columns is None:
        raise ValueError("the file has no column header")
    if kind == "spl":
        for name, value in (("distance_m", distance_m), ("drive_vrms", drive_vrms),
                            ("on_ground", on_ground)):
            if value is None:
                raise ValueError(f"{name} is required for an SPL measurement")
    return Measurement(
        freq_hz=np.asarray(frequencies, dtype=float),
        spl_db=np.asarray(values, dtype=float),
        phase_deg=np.asarray(phases, dtype=float) if has_phase else None,
        kind=kind,
        distance_m=None if distance_m is None else float(distance_m),
        drive_vrms=None if drive_vrms is None else float(drive_vrms),
        on_ground=on_ground,
        source_name=path.name,
    )
