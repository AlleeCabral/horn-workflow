"""The uniform-pipe oracle and its closed-cavity split (HORN-142, ADR-0018).

Split out of ``hornflow/bem_validate.py`` (HORN-194).
"""

from __future__ import annotations

import math

import numpy as np

from .common import C_AIR, RHO_AIR, WALLS_MM

PIPE_RADIUS = 0.13
PIPE_AREA = 0.0530929          # [m^2] the JBL throat
PIPE_LENGTH = 1.499            # [m]
PIPE_END_CORRECTION = 0.6      # x the equivalent radius, unflanged open end


class _Pipe:
    """The minimum a body mesh needs: a centreline and its sections."""

    fold_id = "pipe"

    def __init__(self, centreline, sections):
        self.centreline = centreline
        self.sections = sections


def pipe_candidate(area: float = PIPE_AREA, length: float = PIPE_LENGTH,
                   stations: int = 16, aspect: float = 1.0):
    """A uniform pipe of the JBL throat section: a closed-open tube."""
    from ..domain.geometry import Centreline, Section

    z = np.linspace(0.0, float(length), int(stations))
    points = np.column_stack([np.zeros_like(z), np.zeros_like(z), z])
    sections = [Section.from_area(float(s), float(area), float(aspect)) for s in z]
    return _Pipe(Centreline(points), sections)


def pipe_mesh(k: int = 3, wall_mm: float = WALLS_MM[0], stations: int = 16):
    from ..manufacturing import meshbuild

    return meshbuild.exterior_body_mesh(pipe_candidate(stations=stations),
                                        acoustic_wall_mm=float(wall_mm), k=int(k))


def pipe_resonances(c: float = 343.0, length: float = PIPE_LENGTH,
                    area: float = PIPE_AREA, count: int = 3,
                    end_correction: float = PIPE_END_CORRECTION) -> list:
    """Closed-open pipe resonances with the open-end correction: (2n-1)c/4(L+0.6r)."""
    r_eq = math.sqrt(float(area) / math.pi)
    effective = float(length) + float(end_correction) * r_eq
    return [(2 * n - 1) * float(c) / (4.0 * effective) for n in range(1, int(count) + 1)]


def pipe_impedance(frequency: float, *,
                   solve=None) -> complex:
    """|Z_throat| of the uniform pipe from the same exterior solve as the horn."""
    solve = solve or _pipe_solve
    return complex(solve(float(frequency)))


def _pipe_solve(frequency: float, mesh=None) -> complex:
    from ..physics.solvers import bempp as adapter

    built = mesh if mesh is not None else pipe_mesh()
    return adapter.exterior_throat_impedance(built, frequency=float(frequency),
                                             c=C_AIR, rho=RHO_AIR)


def pipe_cavity_mesh(k: int = 5, stations: int = 32, radius: float = PIPE_RADIUS,
                    length: float = PIPE_LENGTH):
    """A closed pipe: rigid tube, piston cap at one end, rigid lid at the other.

    Tag 1 is the driven piston face, tag 2 everything rigid. The problem is an
    interior one (a closed cavity), so it has no end correction at all: its first
    |Z| peak is c / 2L by construction, which is what splits an error at the throat
    end from an error at the mouth.
    """
    from ..mesh import SurfaceMesh

    n = 4 * int(k)
    z = np.linspace(0.0, float(length), int(stations))
    angle = np.linspace(0.0, 2.0 * np.pi, n, endpoint=False)
    ring = np.column_stack([radius * np.cos(angle), radius * np.sin(angle)])
    nodes = [(float(x), float(y), float(zz)) for zz in z for x, y in ring]
    centre_low = len(nodes)
    nodes.append((0.0, 0.0, 0.0))
    centre_high = len(nodes)
    nodes.append((0.0, 0.0, float(length)))
    tris = []
    for i in range(len(z) - 1):
        for a in range(n):
            b = (a + 1) % n
            i0, i1 = i * n + a, i * n + b
            j0, j1 = (i + 1) * n + a, (i + 1) * n + b
            tris.append((i0, j1, j0, 2))
            tris.append((i0, i1, j1, 2))
    for a in range(n):
        b = (a + 1) % n
        tris.append((centre_low, b, a, 1))                       # piston, outward -z
        tris.append((centre_high, (len(z) - 1) * n + a, (len(z) - 1) * n + b, 2))
    m = SurfaceMesh()
    m.nodes, m.tris = nodes, tris
    m.physical = {1: "throat", 2: "wall"}
    m.meta = {"kind": "closed-pipe", "length_m": float(length),
              "radius_m": float(radius), "rings": n, "stations": int(stations)}
    return m


def closed_pipe_impedance(frequency: float, *, mesh=None, probe_m: float = 0.01,
                          length: float = PIPE_LENGTH) -> complex:
    """Throat impedance of the closed cavity, probe just inside the piston face."""
    from ..physics.solvers import bempp as adapter

    built = mesh if mesh is not None else pipe_cavity_mesh()
    probe = np.array([[0.0, 0.0, float(probe_m)]])
    return complex(adapter.interior_throat_impedance(built, frequency=float(frequency),
                                                     c=C_AIR, rho=RHO_AIR, probe=probe))


def closed_pipe_peak(start: float, stop: float, step: float, *, k: int = 5,
                     stations: int = 32) -> dict:
    """Sweep and fit the first |Z| peak of the closed pipe (c / 2L expected)."""
    built = pipe_cavity_mesh(k=k, stations=stations)
    result = pipe_peak(start, stop, step,
                       solve=lambda f: closed_pipe_impedance(f, mesh=built))
    result["expected"] = C_AIR / (2.0 * pipe_length_from_mesh(built))
    result["length"] = pipe_length_from_mesh(built)
    return result


def pipe_length_from_mesh(mesh) -> float:
    """Piston face to lip face, measured on the mesh nodes.

    The exterior body closes behind the throat plane with the plug's back, so its
    plain coordinate range runs longer than the bore by the plug's depth: the
    driven face at the throat plane is what the acoustics sees, and
    ``bore_length_m`` measures from that face.  The closed cavity has no plug and
    its range is the length.
    """
    if mesh.meta.get("kind") == "exterior-body":
        from ..manufacturing import meshbuild

        return meshbuild.bore_length_m(mesh)
    z = np.asarray(mesh.nodes, dtype=float)[:, 2]
    return float(z.max() - z.min())


def pipe_peak(start: float, stop: float, step: float, *, k: int = 3,
              wall_mm: float = WALLS_MM[0], stations: int = 16,
              solve=None, mesh=None) -> dict:
    """Sweep the band, then fit a parabola to the three points around the maximum.

    A grid maximum is quantised to the step; the vertex of the parabola through the
    best point and its two neighbours is the resonance with sub-step precision.
    """
    built = mesh if mesh is not None else _pipe_built(k, wall_mm, stations)
    solve = solve or (lambda f: _pipe_solve(f, mesh=built))
    points = []
    frequency = float(start)
    while frequency <= float(stop) + 1e-9:
        points.append((frequency, abs(complex(solve(frequency)))))
        frequency += float(step)
    best = max(range(len(points)), key=lambda i: points[i][1])
    peak, value = points[best][0], points[best][1]
    if 0 < best < len(points) - 1:
        (x0, y0), (x1, y1), (x2, y2) = points[best - 1], points[best], points[best + 1]
        # vertex of the parabola through the three points: x1 + h (y0 - y2) / (2 D),
        # D = y0 - 2 y1 + y2, which is negative when the middle point is the highest
        curvature = y0 - 2.0 * y1 + y2
        if curvature < 0.0:
            peak = x1 + (x1 - x0) * (y0 - y2) / (2.0 * curvature)
    return {"peak": float(peak), "at_grid": float(points[best][0]),
            "magnitude": float(value), "points": points,
            "elements": int(len(built.tris)),
            "sides_per_ring": 4 * int(built.meta.get("sides_per_ring") or k),
            "stations": int(built.meta.get("stations") or stations)}


def _pipe_built(k: int, wall_mm: float, stations: int):
    return pipe_mesh(k=int(k), wall_mm=float(wall_mm), stations=int(stations))


def end_correction_prediction(lip_mm: float, radius: float = PIPE_RADIUS) -> float:
    """Dalmont, Nederveen and Joly (2001) finite-lip correction, delta / a.

    delta/a = 0.821 - 0.13 (w/a + 0.42) ** -0.54, with w the lip width. The exponent
    is reconstructed from the two published limits (thin and infinite flange), which
    is recorded in ADR-0018.
    """
    w = float(lip_mm) * 1e-3 / float(radius)
    return 0.821 - 0.13 * (w + 0.42) ** -0.54


def pipe_peak_within(frequency: float, *, tolerance: float = 0.03,
                     solve=None) -> dict:
    """Is the |Z| peak within ``tolerance`` of ``frequency``?

    Three solves: the analytic resonance and one either side of the band. A peak
    inside the band makes the middle value the largest of the three.
    """
    solve = solve or _pipe_solve
    low = abs(pipe_impedance(frequency * (1.0 - tolerance), solve=solve))
    centre = abs(pipe_impedance(frequency, solve=solve))
    high = abs(pipe_impedance(frequency * (1.0 + tolerance), solve=solve))
    return {"frequency": float(frequency), "low": low, "centre": centre, "high": high,
            "within": bool(centre > low and centre > high)}


PIPE_ORACLE_LEVELS = ({"k": 5, "stations": 32, "step": 0.5},
                      {"k": 8, "stations": 64, "step": 1.0})


def pipe_oracle(start: float = 52.0, stop: float = 58.0, levels=PIPE_ORACLE_LEVELS,
                tolerance: float = 0.03, *, peak=None) -> dict:
    """The pipe oracle on the mesh levels the review measured (HORN-142).

    ``levels`` are dicts of ``k`` (segments per ring / 4, so 5 is the 20-segment
    ring), ``stations`` and the sweep ``step``.  The step is coarser on 32 x 64
    because one solve there assembles sixteen times the pairs of 20 x 32, and the
    job that runs it has a 120-minute timeout.  The reference is the finite-lip
    (Dalmont) prediction for the pipe's 80 mm acoustic wall, 53.96 Hz; the band is
    3 percent around it.
    """
    radius = math.sqrt(PIPE_AREA / math.pi)
    delta = end_correction_prediction(WALLS_MM[0]) * radius
    expected = C_AIR / (4.0 * (PIPE_LENGTH + delta))
    sweep = peak or pipe_peak
    rows = []
    for level in levels:
        out = sweep(start, stop, float(level.get("step", 0.5)),
                    k=int(level["k"]), stations=int(level["stations"]))
        peak = float(out["peak"])
        rows.append({"sides_per_ring": int(out["sides_per_ring"]),
                     "stations": int(out["stations"]),
                     "elements": int(out["elements"]),
                     "step_hz": float(level.get("step", 0.5)),
                     "peak_hz": round(peak, 2),
                     "at_grid_hz": round(float(out["at_grid"]), 2),
                     "magnitude": round(float(out["magnitude"])),
                     "error_pct": round(100.0 * (peak - expected) / expected, 2),
                     "within": bool(abs(peak - expected) <= tolerance * expected)})
    return {"expected_hz": round(expected, 2), "tolerance": float(tolerance),
            "levels": rows, "pass": all(row["within"] for row in rows)}
