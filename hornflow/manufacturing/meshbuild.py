"""Swept-duct surface meshes from a folded candidate.

Produces the acoustic cavity surface (for BEM/viz) and a closed wall shell (for
STL / printing).  Built directly on the existing ``mesh.SurfaceMesh`` container
so it reuses the validated MSH-2.2 and STL writers.
"""

from __future__ import annotations

import math

import numpy as np

from ..mesh import MESH_STEP_FRACTION, SurfaceMesh


def ring_local(sec, k: int = 4, wall: float = 0.0) -> list:
    """Closed rectangular ring (u,v) local coordinates, ``4*k`` points."""
    hw = sec.width / 2.0 + wall
    hh = sec.height / 2.0 + wall
    corners = [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]
    pts = []
    for i in range(4):
        a = np.array(corners[i]); b = np.array(corners[(i + 1) % 4])
        for t in np.linspace(0.0, 1.0, k, endpoint=False):
            p = a + t * (b - a)
            pts.append((float(p[0]), float(p[1])))
    return pts


def _ring3d(centreline, i: int, sec, k: int, wall: float = 0.0) -> np.ndarray:
    p = centreline.points[i]
    nv = centreline.normals[i]
    bv = centreline.binormals[i]
    pts = ring_local(sec, k, wall)
    return np.array([p + u * bv + v * nv for (u, v) in pts])


def _add_ring_quads(verts, tris, r0, r1, k, tag, flip=False):
    for j in range(k):
        a = r0[j]; b = r0[(j + 1) % k]
        c = r1[(j + 1) % k]; d = r1[j]
        if flip:
            tris.append((a, c, b, tag)); tris.append((a, d, c, tag))
        else:
            tris.append((a, b, c, tag)); tris.append((a, c, d, tag))


def _cap(verts, tris, ring, centre_idx, tag, flip=False):
    k = len(ring)
    for j in range(k):
        a = ring[j]; b = ring[(j + 1) % k]
        if flip:
            tris.append((centre_idx, b, a, tag))
        else:
            tris.append((centre_idx, a, b, tag))


def _add_vertex(verts, p) -> int:
    verts.append((float(p[0]), float(p[1]), float(p[2])))
    return len(verts) - 1


def cavity_mesh(candidate, k: int = 4) -> SurfaceMesh:
    """The inner acoustic duct surface (open at throat and mouth)."""
    cl = candidate.centreline
    n = len(cl.points)
    verts: list = []
    tris: list = []
    rings = []
    for i, sec in enumerate(candidate.sections):
        idx = [_add_vertex(verts, p) for p in _ring3d(cl, i, sec, k)]
        rings.append(idx)
    for i in range(n - 1):
        _add_ring_quads(verts, tris, rings[i], rings[i + 1], 4 * k, 1)
    m = SurfaceMesh()
    m.nodes = verts
    m.tris = tris
    m.physical = {1: "wall"}
    m.meta = {"kind": "cavity"}
    return m


def shell_mesh(candidate, wall_mm: float = 18.0, k: int = 4) -> SurfaceMesh:
    """A closed wall shell: inner duct + outer offset + rim rings (watertight)."""
    cl = candidate.centreline
    n = len(cl.points)
    wall = wall_mm * 1e-3
    verts: list = []
    tris: list = []
    inner, outer = [], []
    for i, sec in enumerate(candidate.sections):
        inner.append([_add_vertex(verts, p) for p in _ring3d(cl, i, sec, k, 0.0)])
        outer.append([_add_vertex(verts, p) for p in _ring3d(cl, i, sec, k, wall)])
    for i in range(n - 1):
        _add_ring_quads(verts, tris, inner[i], inner[i + 1], 4 * k, 1)         # inner wall
        _add_ring_quads(verts, tris, outer[i], outer[i + 1], 4 * k, 2, flip=True)  # outer wall
    # rim quads at throat and mouth (connect inner<->outer)
    for j in range(4 * k):
        a = inner[0][j]; b = inner[0][(j + 1) % (4 * k)]
        c = outer[0][(j + 1) % (4 * k)]; d = outer[0][j]
        tris.append((a, b, c, 3)); tris.append((a, c, d, 3))
        a = inner[-1][j]; b = inner[-1][(j + 1) % (4 * k)]
        c = outer[-1][(j + 1) % (4 * k)]; d = outer[-1][j]
        tris.append((a, c, b, 3)); tris.append((a, d, c, 3))
    m = SurfaceMesh()
    m.nodes = verts
    m.tris = tris
    m.physical = {1: "wall_inner", 2: "wall_outer", 3: "rim"}
    m.meta = {"kind": "shell"}
    return m


def _cap3d(verts, tris, ring, centre, tag: int, n_rings: int, flip: bool = False) -> None:
    """Close one end of the duct with concentric rings and a centre fan.

    A flat fan over the mouth would carry a half-diagonal edge far above the
    element budget, and the boundary has to stay watertight against the wall.
    """
    c = np.asarray(centre, dtype=float)
    prev = list(ring)

    def emit(tri):
        tris.append(tri + (tag,) if not flip else (tri[2], tri[1], tri[0], tag))

    for r in range(1, int(n_rings) + 1):
        s = 1.0 - r / (n_rings + 1.0)
        cur = [_add_vertex(verts, c + s * (np.asarray(verts[i]) - c)) for i in ring]
        for j in range(len(prev)):
            j2 = (j + 1) % len(prev)
            emit((prev[j], prev[j2], cur[j2]))
            emit((prev[j], cur[j2], cur[j]))
        prev = cur
    centre_index = _add_vertex(verts, c)
    for j in range(len(prev)):
        emit((centre_index, prev[j], prev[(j + 1) % len(prev)]))


def body_mesh(candidate, wall_mm: float = 18.0, k: int = 4,
              with_mouth_interface: bool = True, max_edge_m: float = None,
              stride: int = 1) -> SurfaceMesh:
    """The closed acoustic boundary of a fold: throat disk, inner wall, mouth disk.

    This is the air volume's surface, which is what BEM solves and what the
    realised-area slice reads.  It is the inner face of the thick wall the same
    rings build; ``wall_mm`` travels in the metadata and ``shell_mesh`` is the
    solid used for the printable body and the GLB.

    ``k`` is the points per side of the rectangular section.  With
    ``max_edge_m`` it is raised so a side segment resolves that edge, and the
    caps are ringed to the same budget.  ``stride`` keeps every n-th station:
    a 120-station fold is far denser than lambda/6 needs, and a BEM element
    count near 2 000 is what keeps the 24-frequency solve inside its budget.
    """
    cl = candidate.centreline
    sections = candidate.sections
    if len(sections) != len(cl.points):
        raise ValueError(f"{len(sections)} sections for {len(cl.points)} stations")
    if not sections:
        raise ValueError("a body mesh needs at least one section")
    stride = max(1, int(stride))
    stations = list(range(0, len(sections), stride))
    if stations[-1] != len(sections) - 1:
        stations.append(len(sections) - 1)
    kept = [sections[i] for i in stations]
    widest = max(max(float(s.width), float(s.height)) for s in kept)
    if max_edge_m:
        step = float(max_edge_m) * MESH_STEP_FRACTION
        k = max(int(k), int(math.ceil(widest / step)))
    else:
        step = 2.0 * widest / (4.0 * int(k))
    n_ring = 4 * int(k)

    verts: list = []
    tris: list = []
    rings = []
    for i in stations:
        rings.append([_add_vertex(verts, p) for p in _ring3d(cl, i, sections[i], int(k))])
    for i in range(len(rings) - 1):
        # flipped: the wall's outward normal leaves the air, not the wall
        _add_ring_quads(verts, tris, rings[i], rings[i + 1], n_ring, 2, flip=True)

    def cap(ring, station: int, tag: int, flip: bool):
        points = np.asarray([verts[i] for i in ring], dtype=float)
        reach = float(np.max(np.linalg.norm(points - cl.points[station], axis=1)))
        _cap3d(verts, tris, ring, cl.points[station], tag,
               max(1, int(math.ceil(reach / step))), flip=flip)

    cap(rings[0], stations[0], 1, flip=False)              # throat, normal -t
    if with_mouth_interface:
        cap(rings[-1], stations[-1], 3, flip=True)         # mouth, normal +t

    m = SurfaceMesh()
    m.nodes = verts
    m.tris = tris
    m.physical = {1: "throat", 2: "wall"}
    if with_mouth_interface:
        m.physical[3] = "mouth"
    m.meta = {"kind": "body", "wall_mm": float(wall_mm), "sides_per_ring": int(k),
              "stations": len(rings), "mesh_edge_m": float(max_edge_m or step)}
    return m


def exterior_body_mesh(candidate, acoustic_wall_mm: float = 80.0, k: int = 4,
                       max_edge_m: float = None, stride: int = 1) -> SurfaceMesh:
    """The open thick-wall body for the exterior BEM (owner decision, 2026-12-01).

    The horn bore is part of the exterior air: the boundary is the inner face,
    the outer face and the throat rim (all rigid ``wall``), the mouth is open (no
    surface), and the throat disk is the driven ``throat`` patch.  The acoustic
    wall is thicker than the built one so the two faces are not nearly
    coincident: the BEM near-singular integrals need about 0.3 x max_edge.
    """
    cl = candidate.centreline
    sections = candidate.sections
    stride = max(1, int(stride))
    stations = list(range(0, len(sections), stride))
    if stations[-1] != len(sections) - 1:
        stations.append(len(sections) - 1)
    kept = [sections[i] for i in stations]
    widest = max(max(float(s.width), float(s.height)) for s in kept)
    step = float(max_edge_m) * MESH_STEP_FRACTION if max_edge_m else 2.0 * widest / (4.0 * k)
    if max_edge_m:
        k = max(int(k), int(math.ceil(widest / step)))
    thickness = max(float(acoustic_wall_mm) * 1e-3,
                    (0.3 * float(max_edge_m)) if max_edge_m else 0.0)
    n_ring = 4 * int(k)
    verts: list = []
    tris: list = []
    inner, outer = [], []
    for i in stations:
        inner.append([_add_vertex(verts, p) for p in _ring3d(cl, i, sections[i], int(k), 0.0)])
        outer.append([_add_vertex(verts, p)
                      for p in _ring3d(cl, i, sections[i], int(k), thickness)])
    for i in range(len(inner) - 1):
        # out of the wall into the air: inner face inward, outer face outward
        _add_ring_quads(verts, tris, inner[i], inner[i + 1], n_ring, 2, flip=False)
        _add_ring_quads(verts, tris, outer[i], outer[i + 1], n_ring, 2, flip=True)
    # throat disk, the driven patch (normal +t, into the bore)
    _cap3d(verts, tris, inner[0], cl.points[stations[0]], 1, 1, flip=True)
    # the two rims that close the wall solid: the back plate around the driven
    # disk, and the lip at the mouth.  Without them the surface has a 80 mm wide
    # gap at each end, the exterior domain leaks into the wall, and the open end
    # radiates from an annulus instead of the bore (measured: the pipe
    # resonance sat 3 percent low until these two faces existed).
    _add_ring_quads(verts, tris, inner[0], outer[0], n_ring, 2, flip=False)
    _add_ring_quads(verts, tris, inner[-1], outer[-1], n_ring, 2, flip=False)
    m = SurfaceMesh()
    m.nodes = verts
    m.tris = tris
    m.physical = {1: "throat", 2: "wall"}
    m.meta = {"kind": "exterior-body", "wall_mm": float(acoustic_wall_mm),
              "acoustic_wall_m": float(thickness), "sides_per_ring": int(k),
              "stations": len(inner), "mesh_edge_m": float(max_edge_m or step),
              "mouth": "open"}
    return m


def edge_manifold_report(m: SurfaceMesh) -> dict:
    """Watertightness: every edge must be shared by exactly two triangles."""
    from collections import Counter
    edges = Counter()
    for n0, n1, n2, _tag in m.tris:
        for a, b in ((n0, n1), (n1, n2), (n2, n0)):
            edges[tuple(sorted((a, b)))] += 1
    boundary = sum(1 for v in edges.values() if v == 1)
    nonmanifold = sum(1 for v in edges.values() if v > 2)
    return {"edges": len(edges), "boundary_edges": boundary,
            "nonmanifold_edges": nonmanifold,
            "watertight": boundary == 0 and nonmanifold == 0}
