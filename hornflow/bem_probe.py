"""The 3-frequency 3-D BEM probe (HORN-124, plan 3.7).

Three solves inside the 100 to 130 Hz range, where a single-layer solve without
Burton-Miller can be wrong: the probe's job is to notice that before a record is
written.  The closed pipe has a closed-form answer at every frequency (its first
|Z| peak sits on c / 2L with no end correction to argue about), so a point is
judged against that, never against another solver.

`probe` is the three-frequency version CI runs on a pull request that changes BEM
code; `sweep` keeps the on-demand one-per-Hz version.  A solver is injectable, so
the arithmetic and the verdict are tested without bempp.
"""

from __future__ import annotations

from statistics import median

# The three frequencies CI solves: both ends of the range and its middle.
DEFAULT_FREQUENCIES = (100.0, 115.0, 130.0)


def probe(frequencies=DEFAULT_FREQUENCIES, *, solve=None, mesh=None) -> list[dict]:
    """One row per frequency: the throat impedance and its magnitude."""
    from . import bem_validate as bv

    built = mesh if mesh is not None else bv.pipe_cavity_mesh(k=5, stations=32)
    measure = solve or (lambda f: bv.closed_pipe_impedance(f, mesh=built))
    rows = []
    for frequency in frequencies:
        z = complex(measure(float(frequency)))
        rows.append({"frequency": float(frequency), "z": z, "magnitude": abs(z)})
    return rows


def verdict(rows: list[dict], *, mesh=None) -> dict:
    """The probe's own check: the |Z| peak sits on the closed pipe's c / 2L.

    The peak has to be the frequency nearest ``c / 2L`` (within one grid step) and
    that frequency has to be bracketed by the probe; a flat or rising curve fails,
    which is what a solve that cannot carry the irregular range looks like.
    """
    from . import bem_validate as bv
    from .bem_oracles.common import C_AIR

    built = mesh if mesh is not None else bv.pipe_cavity_mesh(k=5, stations=32)
    expected = C_AIR / (2.0 * bv.pipe_length_from_mesh(built))
    picked = max(rows, key=lambda row: float(row["magnitude"]))
    frequencies = sorted(float(row["frequency"]) for row in rows)
    step = (median([b - a for a, b in zip(frequencies, frequencies[1:])])
            if len(frequencies) > 1 else 0.0)
    bracketed = bool(frequencies) and frequencies[0] <= expected <= frequencies[-1]
    near = abs(float(picked["frequency"]) - expected) <= max(step / 2.0, 1e-9)
    return {"expected_hz": round(expected, 2),
            "peak_hz": float(picked["frequency"]),
            "points": len(rows), "pass": bool(bracketed and near)}


def sweep(start: float, stop: float, step: float, *, solve=None, mesh=None) -> list:
    """The on-demand probe: every ``step`` Hz from ``start`` to ``stop``."""
    count = int(round((float(stop) - float(start)) / float(step))) + 1
    frequencies = [round(float(start) + float(step) * index, 6)
                   for index in range(count)]
    return probe(frequencies, solve=solve, mesh=mesh)
