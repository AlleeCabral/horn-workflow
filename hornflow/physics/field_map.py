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

from ..domain import orientation

P_REF = 20.0e-6
LEGEND_STOPS = 5              # colour stops in the key; the model owns them
MOUTH_GRID = (7, 11)          # points across the mouth: height x width
ARC_POINTS = 37               # a point every 10 degrees, 0 to 360
ARC_RADIUS_M = 3.0            # far enough to be the far field at 63 Hz
POLAR_FREQUENCIES = 6         # 63 to 200 Hz, geometric


def _frame(candidate, up_axis=None) -> tuple:
    """The mouth's own frame: centre, axis out of the mouth, width and up.

    The frame is read off the fold in its playing pose (``domain.orientation``),
    so ``up`` points away from the floor for a straight, a J and a U fold alike.
    """
    posed = orientation.playing_candidate(candidate, up_axis)
    cl = posed.centreline
    centre = np.asarray(cl.points[-1], dtype=float)
    axis = np.asarray(cl.tangents[-1], dtype=float)      # the way the mouth fires
    width = np.asarray(cl.binormals[-1], dtype=float)
    up = np.cross(axis, width)
    up = up / max(float(np.linalg.norm(up)), 1e-12)
    # away from the floor, not into it: the straight fold's own frame pointed down
    ground = np.eye(3)[orientation.GROUND_AXIS]
    if float(up @ ground) < 0.0:
        up = -up
    return centre, axis, width, up


def mouth_points(candidate, shape=MOUTH_GRID, up_axis=None) -> np.ndarray:
    """A grid on the mouth plane, inset from the lip, in the mouth's own frame."""
    centre, _axis, width, up = _frame(candidate, up_axis)
    sec = candidate.sections[-1]
    half_w, half_h = 0.45 * float(sec.width), 0.45 * float(sec.height)
    us = np.linspace(-half_w, half_w, int(shape[1]))
    vs = np.linspace(-half_h, half_h, int(shape[0]))
    return np.array([centre + u * width + v * up for v in vs for u in us])


def arc_points(candidate, *, radius: float = ARC_RADIUS_M, n: int = ARC_POINTS,
               plane: str = "horizontal", up_axis=None) -> np.ndarray:
    """A circle around the mouth axis at ``radius``, in the horizontal or vertical plane.

    Angle 0 is straight out of the mouth, 90 degrees is the mouth's width side
    (horizontal) or its top (vertical), 180 is behind the horn.
    """
    centre, axis, width, up = _frame(candidate, up_axis)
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


def drive_voltage(params) -> float:
    """The drive every 3-D level in this run is quoted at, from the run itself."""
    sim = getattr(params, "simulation", None)
    return float(getattr(sim, "voltage", 2.83))


def case_text(case: str) -> str:
    """The placement, in the words the page prints."""
    return "standing on the ground" if str(case) == "ground" else "free-standing"


def condition_text(params, *, case: str, radius_m: float = None,
                   ear_height_m: float = None, plane: str = None) -> str:
    """One line naming every condition a 3-D level depends on.

    Drive voltage, distance or ear height, and the placement: a dB SPL figure
    without them is not a result (Phase 3 review, blocking 2).
    """
    parts = [case_text(case)]
    if ear_height_m is not None:
        parts.append(f"ear height {float(ear_height_m):.1f} m")
    if radius_m is not None:
        parts.append(f"{float(radius_m):.0f} m from the mouth")
    if plane:
        parts.append(plane)
    parts.append(f"{drive_voltage(params):.2f} V drive")
    return ", ".join(parts)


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
    up_axis = orientation.up_axis_for(params)
    mouth = mouth_points(candidate, shape, up_axis=up_axis)
    horizontal = arc_points(candidate, radius=radius, n=n_arc, plane="horizontal",
                            up_axis=up_axis)
    vertical = arc_points(candidate, radius=radius, n=n_arc, plane="vertical",
                          up_axis=up_axis)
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
        "drive_v": drive_voltage(params),
        "conditions": condition_text(params, case=case, radius=radius,
                                     plane="the mouth grid is on the mouth plane"),
        "key": f"dB SPL at {drive_voltage(params):.2f} V, {case_text(case)}",
        "frequencies_hz": [round(float(v), 2) for v in f],
        "frequency_hz": round(float(f[len(f) // 2]), 2),
        "radius_m": float(radius),
        "pose": orientation.pose_record(candidate, up_axis),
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


def ground_height(candidate, up_axis=None) -> float:
    """The floor the horn stands on: the lowest point of the body in its pose.

    The body is built in the playing pose (``domain.orientation``) and the floor
    is the horizontal plane through its lowest point, so the plane is parallel to
    the mouth axis under the foot for a straight, a J and a U fold.  Passing a
    ``floor`` down to the point builders is what keeps this one body mesh per
    stage instead of one per point.
    """
    from ..manufacturing.meshbuild import exterior_body_mesh

    posed = orientation.playing_candidate(candidate, up_axis)
    body = exterior_body_mesh(posed, acoustic_wall_mm=80.0, k=4, stride=2)
    return float(np.asarray(body.nodes, dtype=float)[:, orientation.GROUND_AXIS].min())


def _at_ear_height(point, floor: float) -> np.ndarray:
    """The same horizontal position, lifted to ear height above the ground."""
    p = np.asarray(point, dtype=float).copy()
    p[orientation.GROUND_AXIS] = float(floor) + EAR_HEIGHT_M
    return p


def map_points(candidate, shape=MAP_SHAPE, extent=MAP_EXTENT_M, *, up_axis=None,
               floor: float = None) -> np.ndarray:
    """The ear-height grid ahead of the mouth, row by row from near to far."""
    floor = ground_height(candidate, up_axis) if floor is None else float(floor)
    centre, axis, width, _up = _frame(candidate, up_axis)
    ahead = np.linspace(2.0, float(extent[0]), int(shape[0]))
    side = np.linspace(-float(extent[1]) / 2.0, float(extent[1]) / 2.0, int(shape[1]))
    return np.array([_at_ear_height(centre + a * axis + s * width, floor)
                     for a in ahead for s in side])


def distance_points(candidate, distances=DISTANCES_M, *, up_axis=None,
                    floor: float = None) -> np.ndarray:
    """The straight-ahead line at ear height."""
    floor = ground_height(candidate, up_axis) if floor is None else float(floor)
    centre, axis, _width, _up = _frame(candidate, up_axis)
    return np.array([_at_ear_height(centre + float(d) * axis, floor)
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
    up_axis = orientation.up_axis_for(params)
    ground_m = ground_height(candidate, up_axis)
    grid = map_points(candidate, shape, extent, up_axis=up_axis, floor=ground_m)
    line = distance_points(candidate, up_axis=up_axis, floor=ground_m)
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
    dance = {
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
    drive = drive_voltage(params)
    where = (f"10 m ahead, ear height {EAR_HEIGHT_M:.1f} m, "
             f"{float(frequency):.0f} Hz, {drive:.2f} V")
    figures = [
        {"label": f"Level, {case_text('ground')}, {where}",
         "value": f"{ground_db[at_ten]:.0f} dB"},
        {"label": f"Ground against free-standing, {where}",
         "value": f"{ground_db[at_ten] - free_db[at_ten]:+.1f} dB"},
        {"label": f"Width {WIDTH_DROP_DB:.0f} dB down, {case_text('ground')}, "
                  f"{where}", "value": f"{width:.0f} m"},
    ]
    return {
        "available": True,
        "badge": "3-D BEM, not validated",
        "frequency_hz": float(frequency),
        "drive_v": drive,
        "ear_height_m": float(EAR_HEIGHT_M),
        "conditions": condition_text(params, case="ground",
                                     ear_height_m=EAR_HEIGHT_M),
        "key": (f"dB SPL at {drive:.2f} V, ear height {EAR_HEIGHT_M:.1f} m, "
                f"{float(frequency):.0f} Hz"),
        "pose": orientation.pose_record(candidate, up_axis),
        "floor_m": round(float(ground_m), 3),
        "shape": [rows, cols],
        "extent_m": [float(extent[0]), float(extent[1])],
        "legend": stops,
        "map": {"cells": cells},
        "floor": dance,
        "distance": {"distances_m": distances, "ground_db": ground_db,
                     "free_db": free_db,
                     "min_db": round(min(min(ground_db), min(free_db)), 1),
                     "max_db": round(max(max(ground_db), max(free_db)), 1),
                     "x_label": "m ahead of the mouth",
                     "y_label": f"dB SPL at {drive:.2f} V, ear height "
                                f"{EAR_HEIGHT_M:.1f} m"},
        "figures": figures,
        "n_elements": ground["n_elements"],
        "max_edge_over_lambda": ground["max_edge_over_lambda"],
    }
