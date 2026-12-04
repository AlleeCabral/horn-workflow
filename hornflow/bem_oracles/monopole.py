"""The two-monopole image oracle: the ground plane as an image body (ADR-0018).

Split out of ``hornflow/bem_validate.py`` (HORN-194).
"""

from __future__ import annotations

import math

import numpy as np

from .common import C_AIR, RHO_AIR
from .sphere import sphere_mesh

MONOPOLE_RADIUS = 0.3           # [m], the sphere and its mirror in the plane
MONOPOLE_HEIGHT = 0.5           # [m], the sphere's centre above the ground plane
MONOPOLE_SUBDIVISIONS = 2


def _monopole(radius: float, frequency: float, points) -> np.ndarray:
    """The exact outside field of a uniformly driven sphere: a monopole of its strength."""
    k = 2.0 * math.pi * float(frequency) / C_AIR
    amp = (RHO_AIR * C_AIR * 1j * k * np.exp(1j * k * radius)
           / (1.0 + 1j * k * radius))
    r = np.linalg.norm(np.asarray(points, dtype=float), axis=1)
    return amp * np.exp(-1j * k * r) / (4.0 * math.pi * r)


def monopole_image(frequency: float, *, radius: float = MONOPOLE_RADIUS,
                   height: float = MONOPOLE_HEIGHT,
                   subdivisions: int = MONOPOLE_SUBDIVISIONS, solve=None) -> dict:
    """The ground-image oracle: a driven sphere and its mirror against the two monopoles.

    The image plane, the per-patch drive and the reflection are all in the mesh, so a
    share of the drive or the wrong axis misses this by decibels, not percent.
    """
    from .. import mesh as meshmod
    from ..physics.solvers import bempp as adapter
    from ..mesh import SurfaceMesh

    body = sphere_mesh(radius, subdivisions, driven=True)
    lifted = np.asarray(body.nodes, dtype=float) + np.array([float(height), 0.0, 0.0])
    body = SurfaceMesh(nodes=[tuple(q) for q in lifted], tris=list(body.tris),
                       physical=dict(body.physical))
    image = meshmod.ground_image_mesh(body, axis=0, at=0.0)
    points = np.array([[float(height) + 1.0, 0.0, 0.0]])
    got = (solve or (lambda mesh, f: adapter.exterior_response(
        mesh, frequency=f, c=C_AIR, rho=RHO_AIR, points=points,
        throat="throat")[1]))(image, float(frequency))
    want = sum(_monopole(radius, frequency, points - np.array([centre, 0.0, 0.0]))
               for centre in (height, -height))
    db = float(20.0 * np.log10(abs(complex(got[0])) / abs(complex(want[0]))))
    return {"measured": complex(got[0]), "analytic": complex(want[0]), "db": db,
            "elements": len(image.tris), "ground_plane_m": image.meta["ground_plane_m"]}
