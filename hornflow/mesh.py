"""Gmsh MSH 2.2 surface meshes, written and read back without external tools.

AKABAK/ABEC wants the old MSH version 2.2 (the Gmsh 4.x default is not read).
Writing it ourselves has two advantages: the workflow runs on Linux without Wine,
and the mesh topology is deterministic, so it can be tested here.

The horn is meshed as three (optionally four) surface groups:

    source     - disk capping the throat (this is what the LE driver drives)
    wall       - the horn's lateral surface, throat circle -> mouth outline
    interface  - the mouth plane, which splits the BEM subdomains
    baffle     - optional flat ring around the mouth (infinite-baffle models)

Cross sections morph from the throat circle to the rectangular mouth outline: a
superellipse with semi-axes a,b where a*b = area and a/b = the aspect ratio.
"""

from __future__ import annotations

import math
import numpy as np
from dataclasses import dataclass, field

MSH_VERSION = "2.2"
TRIANGLE = 2
# Spacing as a fraction of lambda/6.  A quad's diagonal is sqrt(2) times its
# side, and the aspect morph adds a tangential component on top, so both
# directions are spaced below the geometric ideal; measured 128 mm against a
# 114 mm promise at 0.707, inside it at 0.85.
MESH_STEP_FRACTION = 0.85 / math.sqrt(2.0)


@dataclass
class SurfaceMesh:
    """Nodes plus triangles, each triangle tagged with a physical group."""

    nodes: list = field(default_factory=list)          # [(x, y, z), ...] 0-based here
    tris: list = field(default_factory=list)           # [(n0, n1, n2, physical_tag), ...]
    physical: dict = field(default_factory=dict)       # tag -> name
    meta: dict = field(default_factory=dict)

    def tag_of(self, name: str) -> int:
        for tag, label in self.physical.items():
            if label == name:
                return tag
        raise KeyError(f"no physical group named {name!r}")

    def count(self, name: str) -> int:
        tag = self.tag_of(name)
        return sum(1 for t in self.tris if t[3] == tag)

    def bounds(self) -> tuple:
        a = np.asarray(self.nodes, dtype=float)
        return a.min(axis=0), a.max(axis=0)

    def area_by_group(self) -> dict:
        out: dict = {}
        for n0, n1, n2, tag in self.tris:
            p0, p1, p2 = (np.asarray(self.nodes[i], dtype=float) for i in (n0, n1, n2))
            out[self.physical[tag]] = out.get(self.physical[tag], 0.0) + 0.5 * float(
                np.linalg.norm(np.cross(p1 - p0, p2 - p0)))
        return out


# ---------------------------------------------------------------------------
#  geometry of one cross section
# ---------------------------------------------------------------------------
def superellipse_axes(area: float, aspect: float, exponent: float) -> tuple:
    """Semi-axes (a in x, b in y) of a superellipse with the given area and aspect.

    The area of |x/a|^p + |y/b|^p = 1 is  A = 4 a b Gamma(1+1/p)^2 / Gamma(1+2/p),
    so keeping the local area equal to the round horn's area needs those factors:
    p = 2 (ellipse) gives A = pi a b, p -> inf (rectangle) gives A = 4 a b.
    """
    k = math.exp(2.0 * math.lgamma(1.0 + 1.0 / exponent)
                 - math.lgamma(1.0 + 2.0 / exponent))
    a = math.sqrt(area * aspect / (4.0 * k))
    return a, a / aspect


def _uniform_arc(points: np.ndarray, closed: bool, n: int) -> np.ndarray:
    """Resample a polyline to equal arc length, keeping every endpoint.

    A superellipse sampled at equal polar angle is not sampled at equal spacing:
    with exponent 5, |sin(psi)| ** (2/5 - 1) blows up at the axes, so two
    neighbouring angles near the widest point are up to five times further apart
    than the average.  The mouth ring of the JBL horn then carried 0.58 m edges
    against a claimed 114 mm (audit B7).  Equal arc length is what the element
    size promise actually means.
    """
    p = np.asarray(points, dtype=float)
    ring = np.vstack([p, p[:1]]) if closed else p
    seg = np.linalg.norm(np.diff(ring, axis=0), axis=1)
    total = float(seg.sum())
    if total <= 0.0:
        return p.copy()
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    n = int(n)
    t = np.linspace(0.0, total, n, endpoint=not closed)
    return np.column_stack([np.interp(t, cum, ring[:, 0]),
                            np.interp(t, cum, ring[:, 1])])


def section_outline(design, z: float, n_around: int, morph: float = 1.5,
                    psi: np.ndarray = None) -> np.ndarray:
    """Outline of the horn at distance z from the throat [m] -> (n, 2) array.

    The cross section is a superellipse whose area equals the round horn's local
    area at every station, morphing from a circle (throat) to a soft-cornered
    rectangle with the requested aspect ratio (mouth).

    `psi` overrides the polar sampling: a full ring is the default, while a
    symmetric (half/quarter) model passes an arc that ends exactly on the plane
    of symmetry - see `symmetry_arc`.  Either way the outline is resampled to
    equal arc length, so `n_around` points are `perimeter / n_around` apart.
    """
    t = 0.0 if design.length <= 0 else min(max(z / design.length, 0.0), 1.0)
    area = math.pi * float(np.atleast_1d(design.radius(z))[0]) ** 2
    if str(getattr(design, "mouth_shape", "round")) == "rectangular":
        aspect = 1.0 + (design.mouth_aspect - 1.0) * t ** morph
        exponent = 2.0 + 3.0 * t ** morph                 # 2 = circle, 5 = soft rectangle
    else:
        aspect, exponent = 1.0, 2.0                       # round mouth stays round
    a, b = superellipse_axes(area, aspect, exponent)
    if psi is None:
        start, end, closed, target = 0.0, 2.0 * math.pi, True, int(n_around)
    else:
        psi = np.asarray(psi, dtype=float)
        start, end = float(psi[0]), float(psi[-1])
        closed = (end - start) > 1.5 * math.pi            # a full ring, not an arc
        if closed:
            end = start + 2.0 * math.pi
        target = len(psi)
    # dense sampling first, then equal arc length over it
    dense = np.linspace(start, end, max(8 * target, 64), endpoint=not closed)
    cos, sin = np.cos(dense), np.sin(dense)
    x = a * np.sign(cos) * np.abs(cos) ** (2.0 / exponent)
    y = b * np.sign(sin) * np.abs(sin) ** (2.0 / exponent)
    return _uniform_arc(np.column_stack([x, y]), closed=closed, n=target)


def suggest_mesh(design, mesh_frequency: float, c: float = 343.0,
                 max_elements: float = 6000.0) -> dict:
    """Mesh density for a target mesh frequency: every edge <= lambda/6.

    A quad is split into two triangles, so its diagonal is what has to fit inside
    lambda/6.  Both directions are therefore spaced at lambda/(6 sqrt 2); the
    old half-wavelength station spacing left a 1.12 x lambda/6 diagonal and the
    audit measured 0.58 m edges where 114 mm was claimed (B7).
    """
    lam = c / float(mesh_frequency)
    h = lam / 6.0
    step = h * MESH_STEP_FRACTION
    outer = section_outline(design, design.length, 64)
    perimeter = float(np.sum(np.linalg.norm(np.diff(np.vstack([outer, outer[:1]]), axis=0),
                                           axis=1)))
    n_around = int(max(24, round(perimeter / step)))
    _, step_len = _material_path(design, n_around)
    slant = float(step_len.sum())
    n_stations = int(max(6, round(slant / step)))
    est = n_around * n_stations * 2
    if est > max_elements:                                # keep the model tractable
        scale = math.sqrt(max_elements / est)
        n_around = max(16, int(n_around * scale))
        n_stations = max(5, int(n_stations * scale))
        est = n_around * n_stations * 2
    return {"mesh_frequency_hz": float(mesh_frequency), "element_size_mm": h * 1e3,
            "lambda_over_6_mm": h * 1e3, "step_mm": step * 1e3,
            "n_around": n_around, "n_stations": n_stations,
            "estimated_triangles": est, "mouth_perimeter_mm": perimeter * 1e3}


# ---------------------------------------------------------------------------
#  the mesh itself
# ---------------------------------------------------------------------------
def symmetry_arc(symmetry, n_around: int) -> tuple:
    """Polar sampling and closure for an optional plane of symmetry.

    AKABAK names a plane of symmetry by its normal: `Symmetry=x` is the plane
    x = 0 (the yz-plane), so only the part with x >= 0 has to be meshed;
    `Symmetry=xy` keeps the quadrant x >= 0, y >= 0.  The cut faces carry no
    boundary elements - AKABAK mirrors the entries and completes the model
    ("there should be no Boundary Elements in the plane of symmetry").

    Returns (psi, closed).  `psi` spans exactly the kept sector, so its first and
    last sample lie on the plane(s) of symmetry, and `closed` is False: the two
    ends of the arc must not be joined by a face (that would sit in the plane).
    """
    sym = str(symmetry).strip().lower() if symmetry else "none"
    n = int(n_around)
    if sym in ("none", "", "0", "null"):
        return np.linspace(0.0, 2.0 * math.pi, n, endpoint=False), True
    half_pi = 0.5 * math.pi
    if sym == "x":                     # normal x -> keep x >= 0: phi in [-90, 90]
        return np.linspace(-half_pi, half_pi, max(4, n // 2) + 1), False
    if sym == "y":                     # normal y -> keep y >= 0: phi in [0, 180]
        return np.linspace(0.0, math.pi, max(4, n // 2) + 1), False
    if sym == "xy":                    # normals x and y -> quadrant x, y >= 0
        return np.linspace(0.0, half_pi, max(3, n // 4) + 1), False
    raise ValueError(f"symmetry must be None, 'x', 'y' or 'xy' (a plane at z=0 is "
                     f"not usable for a horn standing on the floor): {symmetry!r}")


def _material_path(design, n_around: int, samples: int = 120) -> tuple:
    """Probe stations and the worst material point's step per probe interval.

    Equal arc-length rings index material points by perimeter fraction, so a
    point at fraction k travels a path that the round radius does not describe:
    the aspect morph slides it along the outline.  The worst of the ``n_around``
    paths is what the wall's station spacing has to resolve.
    """
    probe = np.linspace(0.0, design.length, int(samples))
    rings = np.array([np.column_stack([section_outline(design, z, n_around),
                                       np.full(n_around, z)]) for z in probe])
    return probe, np.linalg.norm(np.diff(rings, axis=0), axis=2).max(axis=1)


def _graded_stations(design, n_around: int, n_stations: int, length: float) -> np.ndarray:
    """Stations spaced by equal material path, not equal z.

    An exponential flare grows six times faster at the mouth than at the throat,
    so equal z spacing concentrates the longest wall edges where the horn is
    widest; the audit's 0.58 m edge against a 114 mm claim (B7).
    """
    probe, step_len = _material_path(design, n_around)
    cum = np.concatenate([[0.0], np.cumsum(step_len)])
    if cum[-1] <= 0.0:
        return np.linspace(0.0, length, n_stations + 1)
    zs = np.interp(np.linspace(0.0, cum[-1], n_stations + 1), cum, probe)
    zs[0], zs[-1] = 0.0, length
    return zs


def _add_cap(add, m: SurfaceMesh, outer_ids, cx: float, cy: float, z: float,
             tag: int, n_rings: int, closed: bool, flip: bool = False) -> None:
    """A disk cap from concentric rings, closed by a fan at the centre.

    The ring resolution follows the element budget too: a single fan over the
    JBL mouth would carry 0.2 m edges inside a mesh that promises 114 mm.
    `flip` reverses the winding for a cap whose outward normal is -z.
    """
    prev = list(outer_ids)
    segments = len(prev) if closed else len(prev) - 1

    def emit(a, b, c):
        m.tris.append((a, b, c, tag) if not flip else (c, b, a, tag))

    for r in range(1, int(n_rings) + 1):
        s = 1.0 - r / (n_rings + 1.0)
        ring = [add((cx + (m.nodes[i][0] - cx) * s, cy + (m.nodes[i][1] - cy) * s), z)
                for i in outer_ids]
        for k in range(segments):
            k2 = (k + 1) % len(prev)
            emit(prev[k], prev[k2], ring[k2])
            emit(prev[k], ring[k2], ring[k])
        prev = ring
    centre = add((cx, cy), z)
    for k in range(segments):
        k2 = (k + 1) % len(prev)
        emit(centre, prev[k], prev[k2])


def horn_mesh(design, n_around: int = 40, n_stations: int = 10, baffle_margin: float = 0.0,
              with_source: bool = True, with_interface: bool = True,
              symmetry: str = None, max_edge_m: float = None) -> SurfaceMesh:
    """Build the BEM surface mesh (BEM needs a *closed* interior subdomain).

    baffle_margin > 0 adds a flat ring around the mouth (for infinite-baffle
    models); 0 leaves the horn free standing.

    symmetry = None/'x'/'y'/'xy' meshes only the kept sector, for a project whose
    `Global -> Dim, Sym and BEM -> Symmetry` is set the same way.  The sector is
    cut out of the same geometry, so the group names, tags, units and the z
    origin (mouth at z = design.length) are unchanged; the areas come out as the
    corresponding fraction and AKABAK mirrors them back.

    ``max_edge_m`` caps the cap and baffle ring spacing; without it the spacing
    follows the mouth ring, which is right when the caller sized that ring.
    """
    m = SurfaceMesh()
    names = [(1, "source"), (2, "wall"), (3, "interface"), (4, "baffle")]
    for tag, name in names[:2 + int(with_interface) + int(baffle_margin > 0)]:
        m.physical[tag] = name

    symmetry = str(symmetry).strip().lower() if symmetry else None
    if symmetry and baffle_margin > 0.0:
        raise ValueError("a baffle ring cannot be combined with a symmetric model: the "
                         "outward offset of the ring would leave the plane of symmetry - "
                         "generate the symmetric mesh with baffle_margin=0")
    psi, closed = symmetry_arc(symmetry, n_around)
    seg = len(psi) if closed else len(psi) - 1          # faces around one ring
    zs = _graded_stations(design, n_around, int(n_stations), design.length)
    rings = [section_outline(design, z, n_around, psi=psi) for z in zs]
    if not closed:
        # the arc ends must sit exactly on the plane of symmetry; the superellipse
        # exponent makes cos(90 deg) = 6e-17 become (1e-16)^(2/exponent) = 2.5e-7 m
        for ring in rings:
            for k in (0, -1):
                if abs(ring[k][0]) < 1e-4:
                    ring[k][0] = 0.0
                if abs(ring[k][1]) < 1e-4:
                    ring[k][1] = 0.0

    def add(p, z):
        m.nodes.append((float(p[0]), float(p[1]), float(z)))
        return len(m.nodes) - 1

    # wall: quads between consecutive rings, split into triangles
    ring_ids = [[add(p, z) for p in ring] for ring, z in zip(rings, zs)]
    wall_tag = m.tag_of("wall")
    for i in range(int(n_stations)):
        lo, hi = ring_ids[i], ring_ids[i + 1]
        for k in range(seg):
            k2 = (k + 1) % len(lo)
            m.tris.append((lo[k], lo[k2], hi[k2], wall_tag))
            m.tris.append((lo[k], hi[k2], hi[k], wall_tag))

    # the spacing the cap and baffle rings must not exceed
    mouth = np.asarray(rings[-1], dtype=float)
    ring = np.vstack([mouth, mouth[:1]]) if closed else mouth
    step = (float(max_edge_m) * MESH_STEP_FRACTION if max_edge_m
            else float(np.mean(np.linalg.norm(np.diff(ring, axis=0), axis=1))))
    step = max(step, 1e-6)

    # source: disk capping the throat (a sector of it in a symmetric model)
    if with_source:
        first = ring_ids[0]
        reach = float(np.max(np.linalg.norm(np.asarray(rings[0], dtype=float), axis=1)))
        _add_cap(add, m, first, 0.0, 0.0, 0.0, m.tag_of("source"),
                 max(1, int(math.ceil(reach / step))), closed, flip=True)

    # interface: mouth cap, as concentric rings (keeps the triangles well shaped)
    if with_interface:
        last = ring_ids[-1]
        cx = sum(m.nodes[i][0] for i in last) / len(last)
        cy = sum(m.nodes[i][1] for i in last) / len(last)
        if not closed:
            # shrink towards the origin, not the (off-plane) sector centroid, so
            # the cut edges stay flush with the planes of symmetry
            cx = cy = 0.0
        reach = float(np.max(np.linalg.norm(mouth - np.array([cx, cy]), axis=1)))
        _add_cap(add, m, last, cx, cy, design.length, m.tag_of("interface"),
                 max(2, int(math.ceil(reach / step))), closed, flip=False)

    # optional baffle ring around the mouth, subdivided so its edges honour the budget
    if baffle_margin > 0.0:
        baf_tag = m.tag_of("baffle")
        outer = section_outline(design, design.length, n_around, psi=psi)
        # expand the mouth outline outwards by baffle_margin (same parameterisation)
        scale = (np.abs(outer) + baffle_margin) * np.sign(outer)
        last = ring_ids[-1]
        mouth_pts = np.asarray([m.nodes[i][:2] for i in last], dtype=float)
        move = float(np.max(np.linalg.norm(scale - mouth_pts, axis=1)))
        n_sub = max(1, int(math.ceil(move / step)))
        prev = last
        for r in range(1, n_sub + 1):
            t = r / n_sub
            sub = [add(mouth_pts[k] + t * (scale[k] - mouth_pts[k]), design.length)
                   for k in range(len(last))]
            for k in range(seg):
                k2 = (k + 1) % len(prev)
                m.tris.append((prev[k], sub[k], sub[k2], baf_tag))
                m.tris.append((prev[k], sub[k2], prev[k2], baf_tag))
            prev = sub

    m.meta = {"n_around": int(n_around), "n_stations": int(n_stations),
              "length_mm": design.length * 1e3,
              "mouth_w_mm": design.mouth_width * 1e3,
              "mouth_h_mm": design.mouth_height * 1e3,
              "baffle_margin_mm": baffle_margin * 1e3,
              "symmetry": symmetry}
    return m


def mesh_report(m: SurfaceMesh) -> dict:
    """Topology, orientation, volume and element size of one surface mesh.

    BEM cannot see most of these failures: an open surface or a flipped face
    changes the answer silently.  The audit measured 42 of 294 interface
    triangles reversed, a 0.579 m3 volume against 0.680 m3 analytic, and 0.58 m
    edges against a 114 mm promise (B7); this report is what makes each of those
    a test instead of a paragraph.

    ``closed`` means every edge is shared by exactly two triangles; a baffle ring
    or a symmetry cut is deliberately open, so only a full body is expected to
    pass.  ``outward`` is the sign of the divergence-theorem volume.
    """
    nodes = np.asarray(m.nodes, dtype=float)
    undirected: dict = {}
    directed: dict = {}
    volume = 0.0
    longest = 0.0
    longest_group = None
    groups: dict = {}
    for n0, n1, n2, tag in m.tris:
        p0, p1, p2 = nodes[n0], nodes[n1], nodes[n2]
        volume += float(np.dot(p0, np.cross(p1, p2))) / 6.0
        name = m.physical.get(tag, str(tag))
        area = 0.5 * float(np.linalg.norm(np.cross(p1 - p0, p2 - p0)))
        entry = groups.setdefault(name, {"triangles": 0, "area_m2": 0.0})
        entry["triangles"] += 1
        entry["area_m2"] += area
        for a, b in ((n0, n1), (n1, n2), (n2, n0)):
            key = (a, b) if a < b else (b, a)
            undirected[key] = undirected.get(key, 0) + 1
            directed[(a, b)] = directed.get((a, b), 0) + 1
            length = float(np.linalg.norm(nodes[a] - nodes[b]))
            if length > longest:
                longest, longest_group = length, name
    boundary = sum(1 for count in undirected.values() if count == 1)
    nonmanifold = sum(1 for count in undirected.values() if count > 2)
    # a consistent closed surface traverses each edge once in each direction;
    # a repeated direction is a face wound against its neighbour
    reversed_faces = sum(count - 1 for count in directed.values() if count > 1)
    return {
        "closed": boundary == 0 and nonmanifold == 0,
        "boundary_edges": boundary,
        "nonmanifold_edges": nonmanifold,
        "reversed_faces": reversed_faces,
        "consistent_orientation": reversed_faces == 0,
        "outward": volume > 0.0,
        "volume_m3": volume,
        "max_edge_m": longest,
        "max_edge_group": longest_group,
        "triangles": len(m.tris),
        "groups": groups,
    }


def ground_image_mesh(m: SurfaceMesh, axis: int = 0, at: float = None) -> SurfaceMesh:
    """The body plus its mirror image in the ground plane (decision D7a).

    **The orientation.**  The mesh must already be in its *playing pose*: mouth
    axis horizontal, fold plane vertical, resting on its lowest point.  That pose
    is derived from the fold by ``domain.orientation.playing_candidate``, so this
    function assumes nothing about which fold it is given; the U fold was the only
    one whose drawing happened to be in it (Phase 3 review, blocking 1).  ``x`` is
    up, ``z`` the mouth axis in the drawing, and ``y`` the width; the ground is the
    horizontal plane through the lowest point of the air body,
    ``x = min(nodes[:, 0])`` (for the JBL U fold 1.218 m below the throat plane,
    which is the outer lip of the mouth).  The throat plane ``z = 0`` is not the
    ground: both ends of a fold lie in it, and mirroring there would put a second
    horn in front of the mouth.

    A rigid plane at ``at`` reflects sound the way an image source of equal
    strength does, so solving the pair in free space gives the half-space answer
    without a half-space Green's function.  The mirror reverses the winding,
    because a reflection turns an outward normal inward, and keeps the physical
    groups so the driven patch stays driven.

    **A body that rests on a face.**  The chosen J fold stands on the flat bottom
    of one of its sections, so a whole face of the body lies *in* the plane and the
    mirror puts a second copy on the same three points of every one of its
    triangles.  The double layer's kernel is 1/|r|, so that pair is 1/0 in the
    assembly and the LU refuses the matrix with "array must not contain infs or
    NaNs" at every frequency (HORN-251).  The face in the ground is not part of the
    air's boundary, and its two copies cancel in the volume, so it is dropped from
    both sides; the nodes of the dropped face are shared, which closes the pair
    along the contact rim.  ``meta["ground_contact_faces"]`` records how many
    triangles were dropped.  A body that touches the ground along a line instead
    leaves an edge with four triangles and is refused, because one closed surface
    cannot be two air regions.

    ``meta["ground_images"] = 2`` is what tells the adapter the throat area it
    sees covers two sources of the same strength (only the real throat carries
    the drive; the image moves with the same velocity), and
    ``meta["ground_plane_m"]`` records the plane's coordinate.
    """
    nodes = np.asarray(m.nodes, dtype=float)
    plane = float(nodes[:, axis].min() if at is None else at)
    # A node in the plane is its own mirror image; the mesh is built from floats
    # and the plane is one of its own coordinates, so the tolerance is a nanometre.
    on_plane = np.abs(nodes[:, axis] - plane) <= 1e-9
    contact = [bool(on_plane[n0] and on_plane[n1] and on_plane[n2])
               for n0, n1, n2, _tag in m.tris]
    kept = [tri for tri, hit in zip(m.tris, contact) if not hit]
    # Only the contact face's own nodes are shared: a body that touches the ground
    # at a point or a line keeps its two separate closed copies, and sharing that
    # line's nodes would give its edges four triangles.
    shared = {int(i) for tri, hit in zip(m.tris, contact) if hit for i in tri[:3]}
    extra = [int(i) for i in range(len(nodes)) if int(i) not in shared]
    mirror = nodes[extra].copy()
    mirror[:, axis] = 2.0 * plane - mirror[:, axis]
    mirrored = {i: len(nodes) + position for position, i in enumerate(extra)}

    def image(i: int) -> int:
        return int(i) if int(i) in shared else mirrored[int(i)]

    out = SurfaceMesh()
    out.nodes = [tuple(q) for q in nodes] + [tuple(q) for q in mirror]
    out.tris = list(kept)
    out.tris += [(image(a), image(c), image(b), tag) for a, b, c, tag in kept]
    out.physical = dict(m.physical)
    out.meta = dict(m.meta)
    out.meta.update({"kind": "ground-image", "ground_images": 2,
                     "ground_plane_m": plane, "ground_axis": int(axis),
                     "ground_plane": f"{'xyz'[int(axis)]} = {plane:.3f} m",
                     "image_of": float(nodes[:, axis].min()),
                     "ground_contact_faces": int(sum(contact))})
    if any(contact):
        counts: dict = {}
        for n0, n1, n2, _tag in out.tris:
            for a, b in ((n0, n1), (n1, n2), (n2, n0)):
                key = (a, b) if a < b else (b, a)
                counts[key] = counts.get(key, 0) + 1
        over = [key for key, count in counts.items() if count > 2]
        if over:
            raise ValueError(
                f"the body touches the ground along a line, not a face: {len(over)} "
                "edges carry more than two triangles once the contact face is "
                "dropped, so the pair is not one closed surface")
    return out


# ---------------------------------------------------------------------------
#  MSH 2.2 file I/O
# ---------------------------------------------------------------------------
def write_msh22(mesh: SurfaceMesh, path) -> "Path":
    """Write the mesh as Gmsh MSH 2.2 - the version AKABAK/ABEC reads."""
    from pathlib import Path

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    out = ["$MeshFormat", f"{MSH_VERSION} 0 8", "$EndMeshFormat"]
    out += ["$PhysicalNames", str(len(mesh.physical))]
    for tag, name in sorted(mesh.physical.items()):
        out.append(f'2 {tag} "{name}"')
    out.append("$EndPhysicalNames")
    out += ["$Nodes", str(len(mesh.nodes))]
    for i, (x, y, z) in enumerate(mesh.nodes, start=1):
        out.append(f"{i} {x:.6e} {y:.6e} {z:.6e}")
    out.append("$EndNodes")
    out += ["$Elements", str(len(mesh.tris))]
    for i, (n0, n1, n2, tag) in enumerate(mesh.tris, start=1):
        out.append(f"{i} {TRIANGLE} 2 {int(tag)} 0 {n0 + 1} {n1 + 1} {n2 + 1}")
    out.append("$EndElements")
    path.write_text("\n".join(out) + "\n", encoding="ascii")
    return path


def read_msh22(path) -> dict:
    """Read back an MSH 2.2 file (used for verification and by the tests)."""
    from pathlib import Path

    lines = Path(path).read_text(encoding="ascii").splitlines()
    info: dict = {"version": "", "physical": {}, "nodes": [], "tris": [], "counts": {}}
    i, n = 0, len(lines)
    while i < n:
        key = lines[i].strip()
        if key == "$MeshFormat":
            info["version"] = lines[i + 1].split()[0]
            i += 3
            continue
        if key == "$PhysicalNames":
            cnt = int(lines[i + 1])
            for k in range(cnt):
                parts = lines[i + 2 + k].split(maxsplit=2)
                info["physical"][int(parts[1])] = parts[2].strip().strip('"')
            i += cnt + 3
            continue
        if key == "$Nodes":
            cnt = int(lines[i + 1])
            for k in range(cnt):
                parts = lines[i + 2 + k].split()
                info["nodes"].append(tuple(float(v) for v in parts[1:4]))
            i += cnt + 3
            continue
        if key == "$Elements":
            cnt = int(lines[i + 1])
            for k in range(cnt):
                parts = lines[i + 2 + k].split()
                etype, ntags = int(parts[1]), int(parts[2])
                tags = [int(v) for v in parts[3:3 + ntags]]
                nodes = [int(v) - 1 for v in parts[3 + ntags:]]
                if etype == TRIANGLE and len(nodes) == 3:
                    info["tris"].append((nodes[0], nodes[1], nodes[2], tags[0] if tags else 0))
            i += cnt + 3
            continue
        i += 1
    for tag, name in info["physical"].items():
        info["counts"][name] = sum(1 for t in info["tris"] if t[3] == tag)
    return info


# ---------------------------------------------------------------------------
#  optional: Gmsh script + meshing (for CAD/STEP and for people who prefer it)
# ---------------------------------------------------------------------------
def write_geo(design, path, n_around: int = 40, n_stations: int = 10,
              mesh_frequency: float = 500.0, c: float = 343.0) -> "Path":
    """A Gmsh .geo script for the same geometry (only useful if Gmsh is installed).

    Uses the OpenCASCADE factory: the caps are created first (so they own tags 1 and
    2) and the horn surface is a ThruSections loft through the section loops. The
    built-in kernel cannot loft a loop with more than 4 edges, which is why OCC is
    required here.
    """
    from pathlib import Path

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    zs = np.linspace(0.0, design.length, int(n_stations) + 1)
    rings = [section_outline(design, z, int(n_around)) for z in zs]
    out = ["// horn-workflow: generated geometry (section loft, throat circle -> mouth)",
           'SetFactory("OpenCASCADE");',
           "Mesh.MshFileVersion = 2.2;",
           f"Mesh.CharacteristicLengthMax = {c / mesh_frequency / 6 * 1e3:.1f};",
           "Mesh.Algorithm = 6;"]
    pid, ring_ids, loops = 1, [], []
    for ring, z in zip(rings, zs):
        ids = []
        for (x, y) in ring:
            out.append(f"Point({pid}) = {{{x:.6f}, {y:.6f}, {z:.6f}, 0}};")
            ids.append(pid)
            pid += 1
        ring_ids.append(ids)
    for i, ids in enumerate(ring_ids):
        cids = []
        for k in range(len(ids)):
            out.append(f"Line({pid}) = {{{ids[k]}, {ids[(k + 1) % len(ids)]}}};")
            cids.append(pid)
            pid += 1
        out.append(f"Curve Loop({i + 1}) = {{{', '.join(str(v) for v in cids)}}};")
        loops.append(i + 1)
    # caps first: they must own the low surface tags, the loft adds its own after
    out.append(f"Plane Surface(1) = {{{loops[0]}}};")          # throat -> source
    out.append(f"Plane Surface(2) = {{{loops[-1]}}};")         # mouth  -> interface
    out.append(f"out[] = ThruSections{{{', '.join(str(v) for v in loops)}}};")
    out += ['Physical Surface("source") = {1};',
            'Physical Surface("interface") = {2};',
            'Physical Surface("wall") = {out[]};',
            "Mesh.SaveAll = 0;"]
    path.write_text("\n".join(out) + "\n", encoding="ascii")
    return path


def run_gmsh(geo, out_dir) -> dict:
    """Mesh with Gmsh if it is installed; otherwise say how to get it."""
    import shutil
    import subprocess
    from pathlib import Path

    exe = shutil.which("gmsh")
    out_dir = Path(out_dir)
    if exe is None:
        return {"ok": False, "reason": "gmsh not installed - run: sudo apt install gmsh"}
    out_dir.mkdir(parents=True, exist_ok=True)
    res = {"ok": True, "msh": None, "stl": None, "log": ""}
    for fmt, target in (("msh2", out_dir / "horn_from_geo.msh"),
                        ("stl", out_dir / "horn_from_geo.stl")):
        try:
            proc = subprocess.run([exe, str(geo), "-2", "-format", fmt, "-o", str(target),
                                   "-v", "2"], capture_output=True, text=True, timeout=900)
        except Exception as exc:                  # pragma: no cover - environment dependent
            return {"ok": False, "reason": f"gmsh failed: {exc}"}
        res["log"] += (proc.stdout or "")[-1500:] + (proc.stderr or "")[-1500:]
        if proc.returncode != 0:
            return {"ok": False, "reason": f"gmsh returned {proc.returncode} for {fmt}"}
        res["msh" if fmt.startswith("msh") else "stl"] = target
    return res


