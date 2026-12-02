"""The 3-D field on a grid the model chooses: the mouth plane and two arcs (3.10).

The viewer colours the mouth plane from these points and the polar plots draw the
two arcs; 3.11's sound-at-the-event view reads the same points.  One boundary
solve per frequency answers every point (`SimulationRun.p_obs` already carries
the field at any observation point), so the grid costs a fraction of a solve.

The condition is D7's reference, the horn standing on the ground (the image
mesh), and `case="free"` solves the body alone for the comparison.  Neither is
validated while HORN-142 is open, and every number here carries the badge.
"""

from __future__ import annotations

import math

import numpy as np

P_REF = 20.0e-6
LEGEND_STOPS = 5              # colour stops in the key; the model owns them
MOUTH_GRID = (7, 11)          # points across the mouth: height x width
ARC_POINTS = 37               # a point every 10 degrees, 0 to 360
ARC_RADIUS_M = 3.0            # far enough to be the far field at 63 Hz
POLAR_FREQUENCIES = 6         # 63 to 200 Hz, geometric


def _frame(candidate) -> tuple:
    """The mouth's own frame: centre, axis out of the mouth, width and up."""
    cl = candidate.centreline
    centre = np.asarray(cl.points[-1], dtype=float)
    axis = np.asarray(cl.tangents[-1], dtype=float)      # the way the mouth fires
    width = np.asarray(cl.binormals[-1], dtype=float)
    up = np.cross(axis, width)
    up = up / max(float(np.linalg.norm(up)), 1e-12)
    return centre, axis, width, up


def mouth_points(candidate, shape=MOUTH_GRID) -> np.ndarray:
    """A grid on the mouth plane, inset from the lip, in the mouth's own frame."""
    centre, _axis, width, up = _frame(candidate)
    sec = candidate.sections[-1]
    half_w, half_h = 0.45 * float(sec.width), 0.45 * float(sec.height)
    us = np.linspace(-half_w, half_w, int(shape[1]))
    vs = np.linspace(-half_h, half_h, int(shape[0]))
    return np.array([centre + u * width + v * up for v in vs for u in us])


def arc_points(candidate, *, radius: float = ARC_RADIUS_M, n: int = ARC_POINTS,
               plane: str = "horizontal") -> np.ndarray:
    """A circle around the mouth axis at ``radius``, in the horizontal or vertical plane.

    Angle 0 is straight out of the mouth, 90 degrees is the mouth's width side
    (horizontal) or its top (vertical), 180 is behind the horn.
    """
    centre, axis, width, up = _frame(candidate)
    side = width if plane == "horizontal" else up
    angles = np.linspace(0.0, 2.0 * math.pi, int(n), endpoint=False)
    return np.array([centre + radius * (math.cos(a) * axis + math.sin(a) * side)
                     for a in angles])


def angles_deg(n: int = ARC_POINTS) -> list:
    return [round(float(math.degrees(a)), 1)
            for a in np.linspace(0.0, 2.0 * math.pi, int(n), endpoint=False)]


def band_frequencies(params, count: int = POLAR_FREQUENCIES) -> np.ndarray:
    """The polar curves' frequencies: geometric points across the passband."""
    return np.geomspace(float(params.target.f_low), float(params.target.f_high),
                        int(count))


def evaluate(params, candidate, *, master=None, frequencies=None,
             case: str = "ground", radius: float = ARC_RADIUS_M,
             shape=MOUTH_GRID, n_arc: int = ARC_POINTS) -> dict:
    """Solve the field at the mouth grid and the two arcs, one solve per frequency.

    ``spl_db`` is the model's own conversion of the pressure it solved; the page
    prints it and computes nothing.  The mouth grid's colours and the legend's
    scale come from the same array, so the map and the key cannot disagree.
    """
    from .solvers import registry

    f = np.asarray(frequencies if frequencies is not None
                   else band_frequencies(params), dtype=float)
    mouth = mouth_points(candidate, shape)
    horizontal = arc_points(candidate, radius=radius, n=n_arc, plane="horizontal")
    vertical = arc_points(candidate, radius=radius, n=n_arc, plane="vertical")
    points = np.vstack([mouth, horizontal, vertical])
    run, skipped = registry.solve(params, master=master, candidate=candidate,
                                  frequencies=f, ground=(case == "ground"),
                                  observation_points=points)
    if run is None:
        return {"available": False, "reason": skipped.get("reason"),
                "detail": skipped.get("detail")}
    p = np.asarray(run.p_obs, dtype=complex)
    if p.ndim == 1 and len(f) and p.size % len(f) == 0:
        p = p.reshape(len(f), -1)       # a solver that returned one point per row
    if p.ndim != 2 or p.shape != (len(f), len(points)):
        return {"available": False,
                "reason": "the solver returned no field at the grid",
                "detail": f"p_obs is {p.shape}, the grid is {len(points)} points"}
    spl = 20.0 * np.log10(np.maximum(np.abs(p), 1e-12) / P_REF)
    n_mouth, n_arc_points = len(mouth), len(horizontal)
    mouth_spl = spl[:, :n_mouth]
    return {
        "available": True,
        "case": case,
        "badge": "3-D BEM, not validated",
        "frequencies_hz": [round(float(v), 2) for v in f],
        "frequency_hz": round(float(f[len(f) // 2]), 2),
        "radius_m": float(radius),
        "angles_deg": angles_deg(n_arc),
        "mouth": {"shape": [int(shape[0]), int(shape[1])],
                  "spl_db": [[round(float(v), 2) for v in row] for row in mouth_spl],
                  "min_db": round(float(np.min(mouth_spl)), 2),
                  "max_db": round(float(np.max(mouth_spl)), 2)},
        "horizontal": [[round(float(v), 2) for v in row]
                       for row in spl[:, n_mouth:n_mouth + n_arc_points]],
        "vertical": [[round(float(v), 2) for v in row]
                     for row in spl[:, n_mouth + n_arc_points:]],
        "solver": run.solver,
        "n_elements": run.n_elements,
        "max_edge_over_lambda": run.max_edge_over_lambda,
        "mesh_sha256": run.mesh_sha256,
    }
