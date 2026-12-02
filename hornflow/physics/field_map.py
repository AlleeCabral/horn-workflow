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
# ---------------------------------------------------------------- 3.11 event
EVENT_FREQUENCY_HZ = 80.0        # the bass frequency the mockup picks
EAR_HEIGHT_M = 1.6               # ear height above the ground
MAP_SHAPE = (13, 17)             # rows ahead (2 to 40 m), columns across (30 m)
MAP_EXTENT_M = (40.0, 30.0)
MAP_FLOOR_FROM_M = 10.0          # the dance floor's near edge, ahead on the axis
DISTANCES_M = (1.0, 2.0, 4.0, 8.0, 10.0, 12.0, 20.0, 30.0, 40.0)
DANCE_FLOOR_M = (10.0, 8.0)      # width across the axis, depth along it
WIDTH_DROP_DB = 3.0              # how far down the "good bass" band reaches


def ground_height(candidate) -> float:
    """The floor the horn stands on: the body's lowest x (x is up, see 3.8)."""
    from ..manufacturing.meshbuild import exterior_body_mesh

    body = exterior_body_mesh(candidate, acoustic_wall_mm=80.0, k=4, stride=2)
    return float(np.asarray(body.nodes, dtype=float)[:, 0].min())


def _at_ear_height(candidate, point) -> np.ndarray:
    """The same horizontal position, lifted to ear height above the ground."""
    p = np.asarray(point, dtype=float).copy()
    p[0] = ground_height(candidate) + EAR_HEIGHT_M
    return p


def map_points(candidate, shape=MAP_SHAPE, extent=MAP_EXTENT_M) -> np.ndarray:
    """The ear-height grid ahead of the mouth, row by row from near to far."""
    centre, axis, width, _up = _frame(candidate)
    ahead = np.linspace(2.0, float(extent[0]), int(shape[0]))
    side = np.linspace(-float(extent[1]) / 2.0, float(extent[1]) / 2.0, int(shape[1]))
    return np.array([_at_ear_height(candidate, centre + a * axis + s * width)
                     for a in ahead for s in side])


def distance_points(candidate, distances=DISTANCES_M) -> np.ndarray:
    """The straight-ahead line at ear height."""
    centre, axis, _width, _up = _frame(candidate)
    return np.array([_at_ear_height(candidate, centre + float(d) * axis)
                     for d in distances])


def dance_floor(params) -> tuple:
    """The floor's size from the brief, defaulting to 10 x 8 m (width x depth)."""
    brief = ((getattr(params, "raw", None) or {}).get("brief") or {})
    size = brief.get("dance_floor_m")
    try:
        return float(size[0]), float(size[1])
    except (TypeError, ValueError, IndexError, KeyError):
        return DANCE_FLOOR_M


def _cell_class(value: float, lo: float, hi: float) -> str:
    span = max(float(hi) - float(lo), 1e-9)
    index = int(round((float(hi) - float(value)) / span * (LEGEND_STOPS - 1)))
    return f"heat-{min(max(index, 0), LEGEND_STOPS - 1)}"


def _widest_run(flags) -> int:
    best = run = 0
    for flag in flags:
        run = run + 1 if flag else 0
        best = max(best, run)
    return best
def event(params, candidate, *, master=None, frequency: float = EVENT_FREQUENCY_HZ,
          shape=MAP_SHAPE, extent=MAP_EXTENT_M) -> dict:
    """The sound at the event (3.11): one map from above, two cases, one frequency.

    The map and the distance line come from two solves (ground and free-standing)
    of one body mesh; the polar coverage is 3.10's.  Every number and every cell
    colour is derived here, so the page only draws what it was given.
    """
    from .solvers import registry

    shape = (int(shape[0]), int(shape[1]))
    rows, cols = shape
    grid = map_points(candidate, shape, extent)
    line = distance_points(candidate)
    points = np.vstack([grid, line])
    cases = {}
    for case in ("ground", "free"):
        run, skipped = registry.solve(params, master=master, candidate=candidate,
                                      frequencies=[float(frequency)],
                                      ground=(case == "ground"),
                                      observation_points=points)
        if run is None:
            return {"available": False, "badge": "3-D BEM, not validated",
                    "reason": skipped.get("reason"), "detail": skipped.get("detail")}
        p = np.asarray(run.p_obs, dtype=complex)
        if p.ndim == 1 and len(p) == len(points):
            p = p.reshape(1, -1)       # a solver that returned one row of points
        if p.ndim != 2 or p.shape != (1, len(points)):
            return {"available": False, "badge": "3-D BEM, not validated",
                    "reason": "the solver returned no field at the grid",
                    "detail": f"p_obs is {p.shape}, the grid is {len(points)} points"}
        spl = 20.0 * np.log10(np.maximum(np.abs(p[0]), 1e-12) / P_REF)
        cases[case] = {"map": spl[:len(grid)], "line": spl[len(grid):],
                       "n_elements": run.n_elements,
                       "max_edge_over_lambda": run.max_edge_over_lambda}
    ground, free = cases["ground"], cases["free"]
    lo = float(min(ground["map"].min(), free["map"].min()))
    hi = float(max(ground["map"].max(), free["map"].max()))
    stops = []
    for i in range(LEGEND_STOPS):
        db = hi - (hi - lo) * i / float(LEGEND_STOPS - 1)
        stops.append({"db": round(db, 1),
                      "label": (f"{hi:.0f}+ dB" if i == 0 else f"{db:.0f}"),
                      "class": f"heat-{i}"})
    cells = [[_cell_class(v, lo, hi) for v in ground["map"][r * cols:(r + 1) * cols]]
             for r in range(rows)]
    ahead = np.linspace(2.0, float(extent[0]), rows)
    side = np.linspace(-float(extent[1]) / 2.0, float(extent[1]) / 2.0, cols)
    width_m, depth_m = dance_floor(params)
    floor = {
        "row0": int(np.searchsorted(ahead, MAP_FLOOR_FROM_M)),
        "row1": int(np.clip(np.searchsorted(ahead, MAP_FLOOR_FROM_M + depth_m),
                            1, rows - 1)),
        "col0": int(np.searchsorted(side, -width_m / 2.0)),
        "col1": int(np.clip(np.searchsorted(side, width_m / 2.0), 1, cols - 1)),
        "label": f"dance floor {width_m:.0f} x {depth_m:.0f} m",
    }
    distances = [float(d) for d in DISTANCES_M]
    ground_db = [round(float(v), 2) for v in ground["line"]]
    free_db = [round(float(v), 2) for v in free["line"]]
    at_ten = distances.index(10.0)
    row = int(np.argmin(np.abs(ahead - MAP_FLOOR_FROM_M)))
    row_values = np.asarray(ground["map"][row * cols:(row + 1) * cols], dtype=float)
    width = (_widest_run(row_values >= float(row_values.max()) - WIDTH_DROP_DB)
             * float(side[1] - side[0]))
    figures = [
        {"label": "Level 10 m ahead, ear height", "value": f"{ground_db[at_ten]:.0f} dB"},
        {"label": "Ground against free-standing at 10 m",
         "value": f"{ground_db[at_ten] - free_db[at_ten]:+.1f} dB"},
        {"label": f"Width {WIDTH_DROP_DB:.0f} dB down at 10 m", "value": f"{width:.0f} m"},
    ]
    return {
        "available": True,
        "badge": "3-D BEM, not validated",
        "frequency_hz": float(frequency),
        "shape": [rows, cols],
        "extent_m": [float(extent[0]), float(extent[1])],
        "legend": stops,
        "map": {"cells": cells},
        "floor": floor,
        "distance": {"distances_m": distances, "ground_db": ground_db,
                     "free_db": free_db,
                     "min_db": round(min(min(ground_db), min(free_db)), 1),
                     "max_db": round(max(max(ground_db), max(free_db)), 1)},
        "figures": figures,
        "n_elements": ground["n_elements"],
        "max_edge_over_lambda": ground["max_edge_over_lambda"],
    }
