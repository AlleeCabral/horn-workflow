"""The uniform-pipe oracle and its closed-cavity split (HORN-142, ADR-0018).

Three cases live here: ``pipe-20x32`` and ``pipe-32x64`` (the finite-lip resonance on
two mesh levels) and ``pipe-closed`` (a closed cavity, whose first peak is c / 2L with
no end correction to argue about).
"""

from __future__ import annotations

import math

from .common import Case, _fit_peak

PIPE_SWEEP = (52.0, 56.0, 0.25)
PIPE_EXPECTED_HZ = 53.96        # the finite-lip prediction for the pipe's 80 mm wall
PIPE_TOLERANCE = 0.03
PIPE_LEVELS = {"pipe-20x32": (5, 32), "pipe-32x64": (8, 64)}
# meshbuild's k is a quarter of the ring: k=5 is the 20-segment ring of "20 x 32", the
# same pair the oracle sweeps, so a case measures the level its name states.
CLOSED_PIPE_K, CLOSED_PIPE_STATIONS = 5, 32
CLOSED_PIPE_SWEEP = (113.0, 117.0, 0.5)
CLOSED_PIPE_TOLERANCE = 0.005   # c / 2L has no end correction to argue about


def _sweep(start: float, stop: float, step: float) -> list:
    count = int(round((stop - start) / step)) + 1
    return [round(start + step * index, 3) for index in range(count)]


def open_frequencies() -> list:
    """The open pipe's sweep around 53.96 Hz."""
    return _sweep(*PIPE_SWEEP)


def closed_frequencies() -> list:
    """The closed pipe's sweep around c / 2L."""
    return _sweep(*CLOSED_PIPE_SWEEP)


def point(case: str, frequency: float, adapter) -> dict:
    """One sweep point: the open pipe at its case's level, or the closed cavity."""
    from hornflow import bem_validate as bv

    if case == "pipe-closed":
        mesh = bv.pipe_cavity_mesh(k=CLOSED_PIPE_K, stations=CLOSED_PIPE_STATIONS)
        z = bv.closed_pipe_impedance(float(frequency), mesh=mesh)
        return {"z": complex(z), "p": None, "elements": len(mesh.tris)}
    k, stations = PIPE_LEVELS[case]
    mesh = bv.pipe_mesh(k=k, stations=stations)
    z = bv._pipe_solve(float(frequency), mesh=mesh)
    return {"z": complex(z), "p": None, "elements": len(mesh.tris)}


def judge(case: str, points: list) -> tuple:
    """The open pipe against the finite-lip prediction, or the closed pipe against c/2L."""
    if case == "pipe-closed":
        return _judge_closed_pipe(case, points)
    frequencies = [p["frequency"] for p in points]
    magnitudes = [math.hypot(p["z_re"], p["z_im"]) for p in points]
    fit = _fit_peak(frequencies, magnitudes)
    error = 100.0 * (fit["peak_hz"] - PIPE_EXPECTED_HZ) / PIPE_EXPECTED_HZ
    inside = abs(fit["peak_hz"] - PIPE_EXPECTED_HZ) <= PIPE_TOLERANCE * PIPE_EXPECTED_HZ
    result = {"expected_hz": PIPE_EXPECTED_HZ, "tolerance": PIPE_TOLERANCE,
              "peak_hz": round(fit["peak_hz"], 2), "at_grid_hz": fit["at_grid_hz"],
              "magnitude": round(fit["magnitude"]), "error_pct": round(error, 2),
              "elements": points[0].get("elements"), "points": len(points)}
    rows = [(f"{p['frequency']:g}",
             f"{math.hypot(p['z_re'], p['z_im']):,.0f} Pa s/m3", p) for p in points]
    return ("pass" if inside else "fail"), result, rows


def _judge_closed_pipe(case: str, points: list) -> tuple:
    """The closed-closed pipe: the first |Z| peak must sit on c / 2L."""
    from hornflow import bem_validate as bv

    frequencies = [p["frequency"] for p in points]
    magnitudes = [math.hypot(p["z_re"], p["z_im"]) for p in points]
    fit = _fit_peak(frequencies, magnitudes)
    length = bv.pipe_length_from_mesh(
        bv.pipe_cavity_mesh(k=CLOSED_PIPE_K, stations=CLOSED_PIPE_STATIONS))
    expected = bv.C_AIR / (2.0 * length)
    error = 100.0 * (fit["peak_hz"] - expected) / expected
    inside = abs(fit["peak_hz"] - expected) <= CLOSED_PIPE_TOLERANCE * expected
    result = {"expected_hz": round(expected, 2), "tolerance": CLOSED_PIPE_TOLERANCE,
              "length_m": round(float(length), 4), "peak_hz": round(fit["peak_hz"], 2),
              "at_grid_hz": fit["at_grid_hz"], "magnitude": round(fit["magnitude"]),
              "error_pct": round(error, 2), "elements": points[0].get("elements"),
              "points": len(points)}
    rows = [(f"{p['frequency']:g}",
             f"{math.hypot(p['z_re'], p['z_im']):,.0f} Pa s/m3", p) for p in points]
    return ("pass" if inside else "fail"), result, rows


CASES = {
    "pipe-20x32": Case(name="pipe-20x32", oracle="pipe", frequencies=open_frequencies,
                       point=point, judge=judge),
    "pipe-32x64": Case(name="pipe-32x64", oracle="pipe", frequencies=open_frequencies,
                       point=point, judge=judge),
    "pipe-closed": Case(name="pipe-closed", oracle="pipe", frequencies=closed_frequencies,
                        point=point, judge=judge),
}
