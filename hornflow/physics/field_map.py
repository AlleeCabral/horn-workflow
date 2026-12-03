"""The 3-D field on a grid the model chooses: the mouth plane and two arcs (3.10).

The viewer colours the mouth plane from these points and the polar plots draw the
two arcs; 3.11's sound-at-the-event view reads the same points.  One boundary
solve per frequency answers every point (`SimulationRun.p_obs` already carries
the field at any observation point), so the grid costs a fraction of a solve.

The condition is D7's reference, the horn standing on the ground (the image
mesh), and `case="free"` solves the body alone for the comparison.  The badge
every number carries is the oracle record's (`physics.oracles`), never a word
this module chooses.
"""

from __future__ import annotations

import math

import numpy as np

from ..domain import orientation
from . import oracles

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


def _field_point_set(candidate, *, shape=MOUTH_GRID, radius=ARC_RADIUS_M,
                     n_arc=ARC_POINTS, up_axis=None) -> dict:
    """The mouth grid and the two arcs, in one array and one order per stage."""
    mouth = mouth_points(candidate, shape, up_axis=up_axis)
    horizontal = arc_points(candidate, radius=radius, n=n_arc, plane="horizontal",
                            up_axis=up_axis)
    vertical = arc_points(candidate, radius=radius, n=n_arc, plane="vertical",
                          up_axis=up_axis)
    return {"mouth": mouth, "horizontal": horizontal, "vertical": vertical,
            "points": np.vstack([mouth, horizontal, vertical]),
            "count": len(mouth) + len(horizontal) + len(vertical),
            "n_mouth": len(mouth), "n_arc": len(horizontal),
            "shape": (int(shape[0]), int(shape[1])),
            "radius_m": float(radius)}


def polar_rows(frequencies, count: int = POLAR_FREQUENCIES) -> list:
    """``count`` rows of the band grid, spread geometrically across it.

    The polars are drawn at the solver's own frequencies instead of a second
    grid, so one solve answers the whole stage (should-fix 9).
    """
    n = len(frequencies)
    if n <= count:
        return list(range(n))
    return sorted({int(round(i)) for i in np.linspace(0, n - 1, int(count))})


def nearest_row(frequencies, target: float) -> int:
    """The band row nearest ``target``: the event's frequency is one of the band's."""
    f = np.asarray(frequencies, dtype=float)
    return int(np.argmin(np.abs(f - float(target))))


def field_block(params, candidate, run, *, plan, case: str = "ground",
                rows=None) -> dict:
    """The 3.10 block from a run already solved at the plan's points.

    ``rows`` selects which of the run's frequencies the polars draw.  The mouth
    grid, the key, the legend and the scene read one scale, at the frequency the
    map shows (should-fix 4); in the ground case an arc point below the floor has
    no level and is emitted as ``None`` (should-fix 5).
    """
    points = plan["field"]
    f = np.asarray(getattr(run, "frequency_hz", []), dtype=float)
    p = np.asarray(run.p_obs, dtype=complex)
    if p.ndim == 1 and len(f) and p.size % len(f) == 0:
        p = p.reshape(len(f), -1)       # a solver that returned one point per row
    if p.ndim != 2 or p.shape[0] != len(f) or p.shape[1] < points["count"]:
        return {"available": False,
                "reason": "the solver returned no field at the grid",
                "detail": f"p_obs is {p.shape}, the grid is {points['count']} points"}
    rows = list(range(len(f))) if rows is None else list(rows)
    f = f[rows]
    p = p[rows, :points["count"]]
    spl = 20.0 * np.log10(np.maximum(np.abs(p), 1e-12) / P_REF)
    ground_case = str(case) == "ground"
    below = np.zeros(points["count"], dtype=bool)
    if ground_case and plan.get("floor") is not None:
        floor = float(plan["floor"])
        below = np.asarray(points["points"], dtype=float)[:, orientation.GROUND_AXIS] < floor
    spl[:, below] = np.nan             # under the floor: no level, not a low one
    n_mouth, n_arc_points = points["n_mouth"], points["n_arc"]
    mouth_spl = spl[:, :n_mouth]
    shown = int(len(f) // 2) if len(f) else 0
    shown_hz = round(float(f[shown]), 2) if len(f) else 0.0
    shown_mouth = mouth_spl[shown] if len(f) else np.array([])
    finite = shown_mouth[np.isfinite(shown_mouth)]
    lo = round(float(np.min(finite)), 2) if finite.size else 0.0
    hi = round(float(np.max(finite)), 2) if finite.size else 0.0
    return {
        "available": True,
        "case": case,
        "badge": oracles.badge(),
        "drive_v": drive_voltage(params),
        "conditions": condition_text(params, case=case, radius_m=points["radius_m"],
                                     plane="the mouth grid is on the mouth plane"),
        "key": (f"dB SPL at {drive_voltage(params):.2f} V, {shown_hz:.0f} Hz, "
                f"{case_text(case)}"),
        "frequencies_hz": [round(float(v), 2) for v in f],
        "frequency_hz": shown_hz,
        "scale": {"frequency_hz": shown_hz, "min_db": lo, "max_db": hi},
        "radius_m": points["radius_m"],
        "pose": orientation.pose_record(candidate, plan.get("up_axis")),
        "angles_deg": angles_deg(n_arc_points),
        "mouth": {"shape": [points["shape"][0], points["shape"][1]],
                  "spl_db": [_db_row(row) for row in mouth_spl],
                  "min_db": lo, "max_db": hi},
        "horizontal": [_db_row(row)
                       for row in spl[:, n_mouth:n_mouth + n_arc_points]],
        "vertical": [_db_row(row) for row in spl[:, n_mouth + n_arc_points:]],
        "solver": run.solver,
        "n_elements": run.n_elements,
        "max_edge_over_lambda": run.max_edge_over_lambda,
        "mesh_sha256": run.mesh_sha256,
    }


def evaluate(params, candidate, *, master=None, frequencies=None,
             case: str = "ground", radius: float = ARC_RADIUS_M,
             shape=MOUTH_GRID, n_arc: int = ARC_POINTS, body=None,
             floor: float = None) -> dict:
    """The field at the mouth grid and the two arcs, one solve per frequency.

    The stage reads this block off its own band solve (``stage_points``); this
    wrapper is for a caller that needs the field alone and starts a solve here.
    """
    from .solvers import registry

    f = np.asarray(frequencies if frequencies is not None
                   else band_frequencies(params), dtype=float)
    up_axis = orientation.up_axis_for(params)
    if case == "ground" and floor is None:
        floor = ground_height(candidate, up_axis, body=body)
    field = _field_point_set(candidate, shape=shape, radius=radius, n_arc=n_arc,
                             up_axis=up_axis)
    plan = {"field": field, "floor": floor, "up_axis": up_axis}
    run, skipped = registry.solve(params, master=master, candidate=candidate,
                                  frequencies=f, ground=(case == "ground"),
                                  observation_points=field["points"], body=body)
    if run is None:
        return {"available": False, "reason": skipped.get("reason"),
                "detail": skipped.get("detail")}
    return field_block(params, candidate, run, plan=plan, case=case)
# ---------------------------------------------------------------- 3.11 event
EVENT_FREQUENCY_HZ = 80.0        # the bass frequency the mockup picks
EAR_HEIGHT_M = 1.6               # ear height above the ground
MAP_SHAPE = (13, 17)             # rows ahead (2 to 40 m), columns across (30 m)
MAP_EXTENT_M = (40.0, 30.0)
MAP_FLOOR_FROM_M = 10.0          # the dance floor's near edge, ahead on the axis
DISTANCES_M = (1.0, 2.0, 4.0, 8.0, 10.0, 12.0, 20.0, 30.0, 40.0)
DANCE_FLOOR_M = (10.0, 8.0)      # width across the axis, depth along it
WIDTH_DROP_DB = 3.0              # how far down the "good bass" band reaches
WIDTH_COLUMNS = 121              # samples across the 10 m row, 0.25 m apart


def ground_height(candidate, up_axis=None, *, body=None) -> float:
    """The floor the horn stands on: the lowest point of the body in its pose.

    The body is built in the playing pose (``domain.orientation``) and the floor
    is the horizontal plane through its lowest point, so the plane is parallel to
    the mouth axis under the foot for a straight, a J and a U fold.  Passing the
    body down (``body``) is what keeps this one body mesh per stage instead of one
    per point.
    """
    if body is None:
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


def width_points(candidate, *, up_axis=None, floor: float = None,
                 extent=MAP_EXTENT_M, columns: int = WIDTH_COLUMNS) -> np.ndarray:
    """A cross row at exactly the floor's near edge, at ear height (3.11).

    The map's own rows are about 3 m apart, so a level read off the nearest map
    row is not the level at 10 m; this row is solved at 10 m and the two 3 dB
    crossings are interpolated along it (Phase 3 review, should-fix 6).
    """
    floor = ground_height(candidate, up_axis) if floor is None else float(floor)
    centre, axis, width, _up = _frame(candidate, up_axis)
    side = np.linspace(-float(extent[1]) / 2.0, float(extent[1]) / 2.0, int(columns))
    return np.array([_at_ear_height(centre + float(MAP_FLOOR_FROM_M) * axis + s * width,
                                    floor) for s in side])


def dance_floor(params) -> tuple:
    """The floor's size from the brief: two positive finite metres, else 10 x 8.

    Strict on purpose (should-fix 8): a string, a negative or a third number is
    not a size and never reaches the map, whatever wrote it.
    """
    brief = ((getattr(params, "raw", None) or {}).get("brief") or {})
    size = brief.get("dance_floor_m")
    if isinstance(size, (list, tuple)) and len(size) == 2:
        values = list(size)
        if all(isinstance(v, (int, float)) and not isinstance(v, bool)
               and math.isfinite(float(v)) and float(v) > 0.0 for v in values):
            return float(values[0]), float(values[1])
    return DANCE_FLOOR_M


def _db_row(row) -> list:
    """Round a row for the page; a point with no level (under the floor) is ``None``."""
    return [None if not math.isfinite(float(v)) else round(float(v), 2) for v in row]


def _cell_class(value: float, lo: float, hi: float) -> str:
    span = max(float(hi) - float(lo), 1e-9)
    index = int(round((float(hi) - float(value)) / span * (LEGEND_STOPS - 1)))
    return f"heat-{min(max(index, 0), LEGEND_STOPS - 1)}"


def _crossing_width(values, positions, drop_db: float) -> tuple:
    """The span between the two crossings of ``max - drop_db``, interpolated.

    Walks out from the peak on each side to the first sample below the target and
    interpolates the crossing between the two samples.  A side with no crossing
    inside the map is reported as the map edge, never as a number the map does
    not contain.  Returns ``(width_m, limited_sides)``.
    """
    v = np.asarray(values, dtype=float)
    x = np.asarray(positions, dtype=float)
    finite = np.isfinite(v)
    if not finite.any():
        return 0.0, ["left", "right"]
    target = float(np.nanmax(v)) - float(drop_db)
    peak = int(np.nanargmax(v))

    def crossing(step: int) -> float:
        j = peak
        while 0 <= j + step < len(v):
            k = j + step
            if np.isfinite(v[j]) and np.isfinite(v[k]) and v[k] < target:
                span = float(v[j] - v[k])
                part = (float(v[j]) - target) / span if span else 0.0
                return float(x[j] + part * (x[k] - x[j]))
            j = k
        return None

    left, right = crossing(-1), crossing(1)
    limited = []
    if left is None:
        left = float(x[0])
        limited.append("left")
    if right is None:
        right = float(x[-1])
        limited.append("right")
    return float(right - left), limited


def _event_point_set(candidate, *, up_axis, floor: float, shape=MAP_SHAPE,
                     extent=MAP_EXTENT_M, columns: int = WIDTH_COLUMNS) -> dict:
    """The map grid, the distance line and the 10 m cross row, once per stage."""
    grid = map_points(candidate, shape, extent, up_axis=up_axis, floor=floor)
    line = distance_points(candidate, up_axis=up_axis, floor=floor)
    width = width_points(candidate, up_axis=up_axis, floor=floor, extent=extent,
                         columns=columns)
    return {"grid": grid, "line": line, "width": width,
            "points": np.vstack([grid, line, width]),
            "count": len(grid) + len(line) + len(width),
            "n_grid": len(grid), "n_line": len(line), "n_width": len(width),
            "shape": (int(shape[0]), int(shape[1])),
            "extent": (float(extent[0]), float(extent[1])),
            "columns": int(columns), "offset": 0}


def event_block(params, candidate, ground_run, free_run, *, plan,
                frequency: float = None, row: int = None) -> dict:
    """The 3.11 block from the two runs the stage already solved.

    The event frequency is one of the band's own rows, the one nearest the
    mockup's 80 Hz, so the map costs no solve of its own (should-fix 9).  The
    3 dB-down width is interpolated on the row at 10 m (should-fix 6).
    """
    points = plan["event"]
    f = np.asarray(getattr(ground_run, "frequency_hz", []), dtype=float)
    if row is None:
        row = nearest_row(f, EVENT_FREQUENCY_HZ if frequency is None else frequency)
    cases = {}
    for name, run in (("ground", ground_run), ("free", free_run)):
        p = np.asarray(run.p_obs, dtype=complex)
        if p.ndim == 1 and len(f) and p.size % len(f) == 0:
            p = p.reshape(len(f), -1)
        off = int(points.get("offset", 0))
        if p.ndim != 2 or p.shape[0] <= int(row) or p.shape[1] < off + points["count"]:
            return {"available": False, "badge": oracles.badge(),
                    "reason": "the solver returned no field at the grid",
                    "detail": (f"p_obs is {p.shape}, the event needs "
                               f"{off + points['count']} points")}
        row_values = p[int(row), off:off + points["count"]]
        spl = 20.0 * np.log10(np.maximum(np.abs(row_values), 1e-12) / P_REF)
        cases[name] = {"map": spl[:points["n_grid"]],
                       "line": spl[points["n_grid"]:points["n_grid"] + points["n_line"]],
                       "width": spl[points["n_grid"] + points["n_line"]:],
                       "n_elements": run.n_elements,
                       "max_edge_over_lambda": run.max_edge_over_lambda}
    ground, free = cases["ground"], cases["free"]
    rows, cols = points["shape"]
    extent = points["extent"]
    up_axis = plan.get("up_axis")
    ground_m = float(plan.get("floor") or 0.0)
    event_hz = float(f[int(row)])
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
    width_along = np.linspace(-float(extent[1]) / 2.0, float(extent[1]) / 2.0,
                              int(points["n_width"]))
    width, limited = _crossing_width(ground["width"], width_along, WIDTH_DROP_DB)
    drive = drive_voltage(params)
    where = (f"10 m ahead, ear height {EAR_HEIGHT_M:.1f} m, "
             f"{event_hz:.0f} Hz, {drive:.2f} V")
    figures = [
        {"label": f"Level, {case_text('ground')}, {where}",
         "value": f"{ground_db[at_ten]:.0f} dB"},
        {"label": f"Ground against free-standing, {where}",
         "value": f"{ground_db[at_ten] - free_db[at_ten]:+.1f} dB"},
        {"label": f"Width {WIDTH_DROP_DB:.0f} dB down, {case_text('ground')}, "
                  f"{where}",
         "value": (f"> {width:.0f} m" if limited else f"{width:.0f} m")},
    ]
    return {
        "available": True,
        "badge": oracles.badge(),
        "frequency_hz": event_hz,
        "drive_v": drive,
        "ear_height_m": float(EAR_HEIGHT_M),
        "conditions": condition_text(params, case="ground",
                                     ear_height_m=EAR_HEIGHT_M),
        "key": (f"dB SPL at {drive:.2f} V, ear height {EAR_HEIGHT_M:.1f} m, "
                f"{event_hz:.0f} Hz"),
        "pose": orientation.pose_record(candidate, up_axis),
        "floor_m": round(float(ground_m), 3),
        "shape": [rows, cols],
        "extent_m": [float(extent[0]), float(extent[1])],
        "legend": stops,
        "map": {"cells": cells},
        "floor": dance,
        "width": {"m": round(width, 1), "row_m": float(MAP_FLOOR_FROM_M),
                  "drop_db": float(WIDTH_DROP_DB), "columns": int(points["n_width"]),
                  "limited_by": limited},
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


def stage_points(params, candidate, *, up_axis=None, floor: float = None,
                 shape=MOUTH_GRID, radius: float = ARC_RADIUS_M,
                 n_arc: int = ARC_POINTS, map_shape=MAP_SHAPE,
                 map_extent=MAP_EXTENT_M, body=None) -> dict:
    """Every point the 3-D stage evaluates, and the one body mesh it builds.

    The field map and the sound at the event are read off the same two solves
    (ground and free-standing) instead of eight extra ones, and the body mesh is
    built once (Phase 3 review, should-fix 9).  The plan is passed to ``solve``
    as ``observation_points`` and to the two block builders.
    """
    up_axis = orientation.up_axis_for(params) if up_axis is None else up_axis
    if body is None:
        from ..manufacturing.meshbuild import exterior_body_mesh

        posed = orientation.playing_candidate(candidate, up_axis)
        body = exterior_body_mesh(posed, acoustic_wall_mm=80.0, k=4, stride=2)
    if floor is None:
        floor = ground_height(candidate, up_axis, body=body)
    field = _field_point_set(candidate, shape=shape, radius=radius, n_arc=n_arc,
                             up_axis=up_axis)
    event = _event_point_set(candidate, up_axis=up_axis, floor=float(floor),
                             shape=map_shape, extent=map_extent)
    event["offset"] = field["count"]
    return {"body": body, "floor": float(floor), "up_axis": up_axis,
            "field": field, "event": event,
            "points": np.vstack([field["points"], event["points"]])}


def event(params, candidate, *, master=None, frequency: float = EVENT_FREQUENCY_HZ,
          shape=MAP_SHAPE, extent=MAP_EXTENT_M) -> dict:
    """The sound at the event (3.11): one map from above, two cases, one frequency.

    The stage reads this block off its own band solve (``stage_points``); this
    wrapper is for a caller that needs the event alone and starts its own solves.
    """
    from .solvers import registry

    up_axis = orientation.up_axis_for(params)
    floor = ground_height(candidate, up_axis)
    event_points = _event_point_set(candidate, up_axis=up_axis, floor=floor,
                                    shape=shape, extent=extent)
    runs = {}
    for case in ("ground", "free"):
        run, skipped = registry.solve(params, master=master, candidate=candidate,
                                      frequencies=[float(frequency)],
                                      ground=(case == "ground"),
                                      observation_points=event_points["points"])
        if run is None:
            return {"available": False, "badge": oracles.badge(),
                    "reason": skipped.get("reason"), "detail": skipped.get("detail")}
        runs[case] = run
    plan = {"event": event_points, "floor": float(floor), "up_axis": up_axis}
    return event_block(params, candidate, runs["ground"], runs["free"], plan=plan,
                       frequency=float(frequency))
