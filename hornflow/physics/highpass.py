"""Butterworth high-pass for the DSP, and the corner that keeps the driver safe.

WHY THIS MODULE EXISTS
----------------------
The MURA LABS JP150 has two TAS3251 stages: 4 x 150 W BTL or 2 x 300 W PBTL.
PBTL doubles the current, not the voltage, so the bass channel driving one
4 ohm JBL 1200B is **voltage limited**.  The excursion gate therefore runs at
``simulation.amp_max_vrms`` (24.0 V rms from the JP150 documentation), and the
power is only reported next to it (24^2 / 4 ohm = 144 W).

Below the horn's cut-off the driver is unloaded, so the DSP high-pass is the
only lever that buys excursion back.  The gate asks two questions and this
module answers the second one:

* with the configured high-pass (or none), does the passband stay inside Xmax?
* which corner frequency, for a Butterworth of order 2 and 4, is the lowest one
  that keeps peak travel at or below one-way peak Xmax at that voltage?

The ADAU1452 in the JP150 implements each Butterworth section as cascaded
biquads, so the recommended order maps straight onto the DSP's filters.

CONVENTIONS (fixed - do not change silently)
--------------------------------------------
``highpass_response`` .... magnitude and phase of the **drive voltage**, so the
                           displacement scales by ``|H|`` exactly (the model is
                           linear in drive level)
corner ................... ``|H(fc)| = 1/sqrt(2)`` (-3.01 dB), unity well above
                           ``fc``: no gain is hidden in the filter
evidence ................. ``ANALYTICAL_ESTIMATE``
"""

from __future__ import annotations

import math

import numpy as np

from ..domain.excursion import RMS_TO_PEAK

EVIDENCE = "ANALYTICAL_ESTIMATE"


# --------------------------------------------------------------------------- #
#  the filter
# --------------------------------------------------------------------------- #
def butterworth_poles(order: int) -> np.ndarray:
    """The ``order`` left-half-plane poles of the unit-cut-off low-pass prototype.

    The high-pass is that prototype with ``s -> fc/s``: its transfer function is
    ``s^n / prod(s - p_k)``, which gives ``|H|^2 = (f/fc)^2n / (1 + (f/fc)^2n)``.
    """
    n = int(order)
    if n < 1:
        raise ValueError(f"a high-pass order must be >= 1 (got {order!r})")
    k = np.arange(n, dtype=float)
    return np.exp(1j * np.pi * (2.0 * k + n + 1.0) / (2.0 * n))


def highpass_response(f, fc_hz: float, order: int = 2) -> np.ndarray:
    """Butterworth high-pass response applied to the drive voltage.

    Returns the complex response at each frequency in ``f`` (Hz).  ``fc_hz`` is
    the -3 dB corner; the response tends to unity well above it, so the passband
    level is unchanged by the filter.
    """
    fc = float(fc_hz)
    if fc <= 0.0:
        raise ValueError(f"the high-pass corner must be > 0 (got {fc_hz!r})")
    n = int(order)
    poles = butterworth_poles(n)
    s = 1j * np.asarray(f, dtype=float) / fc
    return s ** n / np.prod([s - p for p in poles], axis=0)


# --------------------------------------------------------------------------- #
#  the recommendation
# --------------------------------------------------------------------------- #
def recommend_highpass(params, drive_vrms: float | None = None,
                       orders=(2, 4), result=None) -> list[dict]:
    """The lowest corner per order that keeps peak travel inside Xmax.

    Returns ``[{"order", "fc_hz", "peak_mm", "feasible"}]``.  ``peak_mm`` is the
    one-way peak travel at ``drive_vrms`` with that corner applied; a corner
    that cannot bring the peak inside Xmax even at the top of the simulated band
    is returned with ``feasible: False`` rather than silently dropped.

    Displacement is linear in drive voltage, so the solver runs once at
    ``simulation.voltage`` and the result is scaled to ``drive_vrms``.  Without a
    declared Xmax there is nothing to recommend against, and the list is empty.
    """
    from .. import response as _response

    limit = params.driver.Xmax_one_way_peak
    if limit is None:
        return []
    sim = params.simulation
    v0 = float(sim.voltage)
    v = float(sim.gate_voltage if drive_vrms is None else drive_vrms)
    if v <= 0.0 or v0 <= 0.0:
        raise ValueError("the drive voltages must be > 0")

    result = result if result is not None else _response.simulate(params)
    f = np.asarray(result.f, dtype=float)
    travel = np.abs(result.excursion) * (v / v0)
    lo, hi = float(f[0]), float(f[-1])

    def peak_m(fc: float, order: int) -> float:
        """One-way peak travel at ``fc`` [m] - the value that compares to Xmax."""
        travel_at_fc = travel * np.abs(highpass_response(f, fc, order))
        return float(np.max(travel_at_fc)) * RMS_TO_PEAK

    out = []
    for order in orders:
        n = int(order)
        fc = _lowest_safe_corner(n, peak_m, lo, hi, limit)
        if fc is None:
            # no corner in the simulated band brings the peak inside Xmax
            peak = peak_m(hi, n)
            out.append({"order": n, "fc_hz": round(hi, 2),
                        "peak_mm": round(peak * 1e3, 4), "feasible": False})
            continue
        peak = peak_m(fc, n)
        out.append({
            "order": n,
            "fc_hz": round(float(fc), 2),
            "peak_mm": round(peak * 1e3, 4),
            "feasible": bool(peak <= limit),
        })
    return out


def _lowest_safe_corner(order: int, peak_m, lo: float, hi: float,
                        limit: float, steps: int = 240, refine: int = 40):
    """The lowest corner whose peak travel is inside Xmax, or ``None``.

    The peak as a function of the corner is **not** monotone: a corner placed at
    the excursion peak leaves 0.707 of it, while a corner far below it leaks
    through, so bisection would be wrong.  Scan upward from the lowest frequency
    and take the first safe corner, then refine within the bracketing interval.
    """
    grid = np.logspace(math.log10(lo), math.log10(hi), steps)
    previous = None
    for fc in grid:
        if peak_m(float(fc), order) <= limit:
            if previous is None:
                return float(fc)
            for cand in np.linspace(previous, float(fc), refine + 1)[1:]:
                if peak_m(float(cand), order) <= limit:
                    return math.ceil(float(cand) * 100.0) / 100.0
            return math.ceil(float(fc) * 100.0) / 100.0
        previous = float(fc)
    return None
