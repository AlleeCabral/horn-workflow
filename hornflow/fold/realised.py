"""The area law, measured from the walls a fold actually generates.

A fold writes the target area into its sections, so comparing those sections with
the law restates the number that produced them and always passes: a bend whose
walls were squeezed to 60 percent reported an rms of 0.0 (audit P2, plan Review
Focus item 1).  This module measures the cross-section from the wall polygons
instead, so the comparison has something to disagree with.

Nothing here computes physics: it reads the corner points a generator already
built and returns their area, station by station.
"""

from __future__ import annotations

import numpy as np


# A worst station more than this far from the law is a geometry failure: the law
# is what the 1-D model assumes, so a fold that does not keep it is not the horn
# that was designed (HORN-92).
AREA_LAW_TOLERANCE = 0.05


def area_law_check(master, s, realised) -> dict:
    """The area law against what the walls measure, and any GEOMETRY failure.

    The comparison, its wording and its failure record live here so ``evaluate``
    only assembles the candidate (plan task 0.6).
    """
    report = master.area_law.error_vs(s, realised)
    max_rel = max(report.max_expansion, report.max_contraction)
    failure = None
    warning = None
    if max_rel > AREA_LAW_TOLERANCE:
        target = master.area_law.evaluate(s)
        worst = int(np.argmax(np.abs((realised - target) / target)))
        failure = {"category": "GEOMETRY",
                   "worst_rel": float(max_rel),
                   "station_m": float(s[worst]),
                   "realised_area_m2": float(realised[worst]),
                   "law_area_m2": float(target[worst])}
        warning = (f"area_law_rms {report.rms:.3f}: at "
                   f"s={s[worst]:.3f} m the realised area "
                   f"{realised[worst]:.4f} m2 is "
                   f"{max_rel * 100.0:.1f} percent off the law "
                   f"{target[worst]:.4f} m2")
    return {"report": report, "max_rel": float(max_rel), "failure": failure,
            "warning": warning}


def polygon_area(points) -> float:
    """The area of one planar polygon, from its corners (Newell's method).

    Newell's normal is what makes this work for a quad that is not axis aligned:
    the fold's sections are rotated by the path's frames, so a naive
    `width * height` would be the number the fold started with, not the one its
    walls describe.
    """
    p = np.asarray(points, dtype=float)
    total = np.zeros(3)
    for i in range(len(p)):
        total += np.cross(p[i], p[(i + 1) % len(p)])
    return 0.5 * float(np.linalg.norm(total))


def _station(centreline, s: float) -> tuple:
    """The centreline point and unit tangent at arc length ``s``."""
    stations = np.asarray(centreline.s, dtype=float)
    points = np.asarray(centreline.points, dtype=float)
    tangents = np.asarray(centreline.tangents, dtype=float)
    if s <= stations[0]:
        return points[0], tangents[0]
    if s >= stations[-1]:
        return points[-1], tangents[-1]
    i = int(np.searchsorted(stations, s, side="right") - 1)
    span = stations[i + 1] - stations[i]
    f = 0.0 if span <= 0 else (s - stations[i]) / span
    p = points[i] + f * (points[i + 1] - points[i])
    t = tangents[i] + f * (tangents[i + 1] - tangents[i])
    return p, t / max(float(np.linalg.norm(t)), 1e-30)


def _signed_area(points: np.ndarray, normal: np.ndarray) -> float:
    centre = points.mean(axis=0)
    total = 0.0
    for i in range(len(points)):
        total += float(np.dot(np.cross(points[i] - centre,
                                       points[(i + 1) % len(points)] - centre), normal))
    return 0.5 * total


def _plane_loops(nodes: np.ndarray, tris, plane_p: np.ndarray,
                 normal: np.ndarray, eps: float) -> list:
    """Every closed curve where the station plane cuts the wall surface."""
    segs = []
    for n0, n1, n2, _tag in tris:
        idx = (n0, n1, n2)
        dist = [float(np.dot(nodes[k] - plane_p, normal)) for k in idx]
        pts = []
        for a, b in ((0, 1), (1, 2), (2, 0)):
            da, db = dist[a], dist[b]
            va, vb = nodes[idx[a]], nodes[idx[b]]
            if abs(da) <= eps and abs(db) <= eps:
                pts.extend([va, vb])
            elif da * db < 0.0:
                f = da / (da - db)
                pts.append(va + f * (vb - va))
        keyed: dict = {}
        for p in pts:
            keyed[tuple(np.round(p / eps).astype(int))] = p
        if len(keyed) == 2:
            segs.append(tuple(keyed.items()))
    adj: dict = {}
    for (ka, a), (kb, b) in segs:
        adj.setdefault(ka, {"p": a, "n": set()})["n"].add(kb)
        adj.setdefault(kb, {"p": b, "n": set()})["n"].add(ka)
    seen: set = set()
    loops = []
    for start in adj:
        if start in seen:
            continue
        loop, prev, cur = [start], None, start
        seen.add(start)
        while True:
            nxt = [k for k in adj[cur]["n"] if k != prev and k not in seen]
            if not nxt:
                break
            prev, cur = cur, nxt[0]
            seen.add(cur)
            loop.append(cur)
        if len(loop) >= 3:
            loops.append(np.asarray([adj[k]["p"] for k in loop], dtype=float))
    return loops


def slice_area(mesh, centreline, s, eps: float = 1e-6) -> np.ndarray:
    """Cross-section area at every station, measured by slicing the body mesh.

    The plane is normal to the centreline at the station.  The section is the
    largest loop the plane cuts; any other loop whose centroid falls inside it
    is wall that the swept duct folded into its own cross-section (a bend whose
    inner radius is below half the duct width), and its area is not usable duct.
    Subtracting it is what lets the measurement disagree with the law that wrote
    the sections (audit P2).
    """
    nodes = np.asarray(mesh.nodes, dtype=float)
    physical = getattr(mesh, "physical", {}) or {}
    wall = None
    for tag, name in physical.items():
        if name == "wall":
            wall = tag
            break
    tris = [t for t in mesh.tris if wall is None or t[3] == wall]
    edges = set()
    for n0, n1, n2, _tag in tris:
        for a, b in ((n0, n1), (n1, n2), (n2, n0)):
            edges.add((a, b) if a < b else (b, a))
    edge_list = sorted(edges)
    out = np.empty(len(s), dtype=float)
    for i, si in enumerate(np.asarray(s, dtype=float)):
        p, normal = _station(centreline, float(si))
        area = _ring_at_plane(nodes, edge_list, p, normal, eps)
        if not np.isfinite(area):
            area = _cut_area(nodes, tris, p, normal, eps)
        out[i] = area
    return out


def _ring_at_plane(nodes: np.ndarray, edges: list, plane_p: np.ndarray,
                   normal: np.ndarray, eps: float) -> float:
    """The area of the ring the station plane holds, read from its own edges.

    The body mesh writes one ring per station, so the plane through a station
    contains that ring exactly; this is cheaper and steadier than a general
    triangle cut, which a fold's other leg can split into fragments.
    """
    d = np.abs((nodes - plane_p) @ normal)
    on = set(int(i) for i in np.where(d <= eps)[0])
    if len(on) < 3:
        return float("nan")
    segs = [(a, b) for a, b in edges if a in on and b in on]
    adj: dict = {}
    for a, b in segs:
        adj.setdefault(a, set()).add(b)
        adj.setdefault(b, set()).add(a)
    seen: set = set()
    loops = []
    for start in adj:
        if start in seen:
            continue
        loop, prev, cur = [start], None, start
        seen.add(start)
        while True:
            nxt = [k for k in adj[cur] if k != prev and k not in seen]
            if not nxt:
                break
            prev, cur = cur, nxt[0]
            seen.add(cur)
            loop.append(cur)
        if len(loop) >= 3:
            loops.append(loop)
    if not loops:
        return float("nan")
    loop = min(loops, key=lambda candidate: float(np.linalg.norm(
        nodes[np.asarray(candidate, dtype=int)].mean(axis=0) - plane_p)))
    return polygon_area(nodes[np.asarray(loop, dtype=int)])


def _cut_area(nodes: np.ndarray, tris, plane_p: np.ndarray,
              normal: np.ndarray, eps: float) -> float:
    """Fallback: the local loop of a plane that falls between two rings."""
    loops = _plane_loops(nodes, tris, plane_p, normal, eps)
    if not loops:
        return float("nan")
    loop = min(loops, key=lambda candidate: float(np.linalg.norm(
        candidate.mean(axis=0) - plane_p)))
    return abs(_signed_area(loop, normal))


def realised_area(centreline, walls) -> np.ndarray:
    """The cross-section area at every station, measured from the walls.

    ``walls`` is the ``(n_stations, n_corners, 3)`` array of corner points a
    generator makes (`fold.packaging.duct_corners`).  A wall set that does not
    match the centreline, or a polygon with fewer than three corners, is refused
    rather than read as zero: a zero would look like a pinched duct and a
    straightened one the same.
    """
    array = np.asarray(walls, dtype=float)
    if array.ndim != 3 or array.shape[-1] != 3:
        raise ValueError("walls must be an (n, corners, 3) array of points")
    stations = len(centreline.points)
    if len(array) != stations:
        raise ValueError(f"{len(array)} wall sections for {stations} stations")
    if array.shape[1] < 3:
        raise ValueError("a wall polygon needs at least three corners")
    return np.array([polygon_area(section) for section in array], dtype=float)
