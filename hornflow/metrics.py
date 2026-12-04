"""Response metrics shared by the report, the box models and the sensitivity run.

The -3 dB point is the crossing, not "the first grid point below band mean minus
3 dB", which is almost always the lowest frequency on the grid: every sensitivity row
reported 20 Hz and a sealed box reported its own f_min.  The crossing is defined
once, here, and everything that names a cutoff calls it (audit P3).
"""

from __future__ import annotations

import math

import numpy as np


def minus3db_cutoff(f, spl, f_lo: float, f_hi: float) -> float | None:
    """The low-frequency -3 dB point of ``spl`` over ``[f_lo, f_hi]``.

    The band mean is the reference.  The scan starts at the lowest in-band point
    and walks down in frequency, returning the first crossing at or below
    ``mean - 3 dB``, interpolated linearly in log f.  ``None`` means the response
    never drops that far on the grid, so the run has no cutoff to report.  ``NaN``
    means the band held no usable sample: that is a different fact from "never
    drops" and must not be reported as ``None``.

    The band mean ignores NaN samples, so one bad frequency does not hide a real
    crossing.
    """
    f = np.asarray(f, float)
    spl = np.asarray(spl, float)
    if f.size < 2 or spl.size != f.size:
        return None
    in_band = (f >= f_lo) & (f <= f_hi)
    if not np.any(in_band):
        return None
    band = spl[in_band]
    if np.all(np.isnan(band)):
        return float("nan")
    level = float(np.nanmean(band)) - 3.0
    upper = int(np.argmax(in_band))               # the lowest in-band index
    lower = None
    if spl[upper] <= level:
        lower = upper - 1                         # already down at the band edge
    else:
        for j in range(upper - 1, -1, -1):
            if spl[j] <= level:
                lower = j
                break
    if lower is None:
        return None
    if lower < 0:
        # the grid ends before the crossing: report it only if the last point is
        # already below the level, otherwise there is nothing honest to say
        return float(f[0]) if spl[0] <= level else None
    f_lo_grid, f_hi_grid = float(f[lower]), float(f[upper])
    s_lo, s_hi = float(spl[lower]), float(spl[upper])
    if s_hi == s_lo:
        return f_hi_grid
    t = (level - s_lo) / (s_hi - s_lo)
    return float(np.exp(np.log(f_lo_grid)
                        + t * (np.log(f_hi_grid) - np.log(f_lo_grid))))


def band_mean(f, spl, f_lo: float, f_hi: float) -> float:
    """Mean level in a frequency band [dB]; NaN when the band holds no sample.

    One definition for the response class, the portable report and the mouth
    check, so two screens cannot average the same curve differently (T9).
    """
    f = np.asarray(f, float)
    spl = np.asarray(spl, float)
    inside = (f >= f_lo) & (f <= f_hi)
    if not np.any(inside):
        return float("nan")
    return float(np.nanmean(spl[inside]))


def band_ripple(f, spl, f_lo: float, f_hi: float) -> float:
    """Peak-to-peak ripple in a frequency band [dB]; NaN when the band is empty."""
    f = np.asarray(f, float)
    spl = np.asarray(spl, float)
    inside = (f >= f_lo) & (f <= f_hi)
    if not np.any(inside):
        return float("nan")
    band = spl[inside]
    return float(np.nanmax(band) - np.nanmin(band))


def spl_at(f, spl, frequency: float) -> float:
    """The level at one frequency, interpolated linearly in log f."""
    f = np.asarray(f, float)
    spl = np.asarray(spl, float)
    return float(np.interp(math.log10(frequency), np.log10(f), spl))


def low_limit(f, spl, f_lo: float, f_hi: float, tolerance_db: float = 6.0):
    """The lowest frequency within ``tolerance_db`` of the band mean, or None.

    The mouth card reads this as "Low limit, 3-D (within 6 dB of the mean)".  The
    reference is the band mean, and the whole curve is scanned from the lowest
    point up, so a curve that never comes within the tolerance has no limit to
    report (6.1, HORN-202).
    """
    f = np.asarray(f, float)
    spl = np.asarray(spl, float)
    if f.size == 0 or spl.size != f.size:
        return None
    reference = band_mean(f, spl, f_lo, f_hi)
    if math.isnan(reference):
        return None
    level = reference - tolerance_db
    for frequency, value in sorted(zip(f.tolist(), spl.tolist())):
        if value is not None and not math.isnan(value) and value >= level:
            return float(frequency)
    return None


def band_dip(f, spl, f_lo: float, f_hi: float) -> dict:
    """The deepest dip in a band: its frequency, its level and its depth.

    The depth is measured from the band mean, which is what tells one
    ground-reflection notch apart from ripple across the band (HORN-184, and 6.1
    with HORN-202: the card reads these three numbers from here).
    """
    f = np.asarray(f, float)
    spl = np.asarray(spl, float)
    inside = (f >= f_lo) & (f <= f_hi) & ~np.isnan(spl)
    if not np.any(inside):
        return {"dip_hz": None, "dip_db": None, "dip_depth_db": None}
    band_f, band_s = f[inside], spl[inside]
    at = int(np.argmin(band_s))
    dip_db = float(band_s[at])
    return {"dip_hz": float(band_f[at]), "dip_db": dip_db,
            "dip_depth_db": float(np.nanmean(band_s)) - dip_db}
