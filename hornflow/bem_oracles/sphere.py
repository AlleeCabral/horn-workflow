"""The pulsating-sphere oracle: 3-D against the analytic field (ADR-0018).

Split out of ``hornflow/bem_validate.py`` (HORN-194).
"""

from __future__ import annotations

import math

import numpy as np

from .common import C_AIR, RHO_AIR

SPHERE_RADIUS = 0.3              # [m], the pulsating-sphere oracle
SPHERE_SUBDIVISIONS = 3         # 1 280 triangles, the level the 2 percent is read on


def _icosphere(subdivisions: int) -> tuple:
    """A unit icosphere: vertices and outward-CCW triangles."""
    t = (1.0 + math.sqrt(5.0)) / 2.0
    verts = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t),
             (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    faces = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9),
             (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2),
             (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10),
             (8, 6, 7), (9, 8, 1)]
    for _ in range(int(subdivisions)):
        cache: dict = {}
        refined = []

        def mid(a, b):
            key = (min(a, b), max(a, b))
            if key not in cache:
                verts.append(tuple((verts[a][i] + verts[b][i]) / 2.0 for i in range(3)))
                cache[key] = len(verts) - 1
            return cache[key]

        for a, b, c in faces:
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            refined += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        faces = refined
    unit = np.asarray(verts, dtype=float)
    return unit / np.linalg.norm(unit, axis=1)[:, None], np.asarray(faces, dtype=int)


def sphere_mesh(radius: float = SPHERE_RADIUS, subdivisions: int = SPHERE_SUBDIVISIONS,
                driven: bool = False):
    """The sphere oracle's surface: an icosphere, every face in one group.

    ``driven`` tags the group ``throat``, which is the source of the two-monopole
    image; the pulsating-sphere oracle drives every boundary face instead.
    """
    from ..mesh import SurfaceMesh

    unit, faces = _icosphere(subdivisions)
    nodes = unit * float(radius)
    m = SurfaceMesh(nodes=[tuple(p) for p in nodes],
                    tris=[(int(a), int(b), int(c), 1) for a, b, c in faces],
                    physical={1: "throat" if driven else "wall"})
    m.meta = {"kind": "icosphere", "radius_m": float(radius),
              "subdivisions": int(subdivisions)}
    return m


def pulsating_sphere_impedance(frequency: float, *, radius: float = SPHERE_RADIUS,
                               c: float = C_AIR, rho: float = RHO_AIR) -> complex:
    """The analytic surface pressure over radial velocity of a pulsating sphere.

    In HornFlow's ``exp(+j w t)`` convention it is
    ``rho c (x^2 + j x) / (1 + x^2)`` with ``x = k a``: the n = 0 term of the cap
    series, and the check that the series and the BEM drive agree on a cap that
    covers the whole sphere.
    """
    x = 2.0 * math.pi * float(frequency) * float(radius) / float(c)
    return complex(float(rho) * float(c) * (x * x + 1j * x) / (1.0 + x * x))


def sphere_pressure(frequency: float, *, radius: float = SPHERE_RADIUS,
                    subdivisions: int = SPHERE_SUBDIVISIONS, solve=None) -> dict:
    """The pulsating sphere against its analytic field, at radius + 1 m and + 2 m.

    The adapter conjugates once, so real and imaginary parts agreeing here pin the
    time convention and the jump relation; ``percent`` is the worst of the two ranges.
    """
    from ..physics.solvers import bempp as adapter

    r = np.array([radius + 1.0, radius + 2.0])
    points = np.array([[0.0, 0.0, value] for value in r])
    built = sphere_mesh(radius, subdivisions)
    got = (solve or (lambda mesh, f: adapter.exterior_pressure(
        mesh, frequency=f, c=C_AIR, rho=RHO_AIR, normal_velocity=1.0,
        points=points)))(built, float(frequency))
    k = 2.0 * math.pi * float(frequency) / C_AIR
    want = (RHO_AIR * C_AIR * (1j * k * radius) / (1.0 + 1j * k * radius)
            * (radius / r) * np.exp(-1j * k * (r - radius)))
    return {"measured": np.asarray(got, dtype=complex), "analytic": want,
            "percent": float(100.0 * np.max(np.abs(got - want) / np.abs(want))),
            "elements": len(built.tris)}
