"""The bempp adapter: time convention, mesh plumbing and the cavity solve.

Run:  python3 -m pytest tests/test_bempp_adapter.py -q
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import mesh                                                  # noqa: E402
from hornflow.physics.solvers import bempp as adapter                      # noqa: E402
from hornflow.physics.solvers import registry                              # noqa: E402

C, RHO = 343.0, 1.205
pytestmark = pytest.mark.skipif(not registry.bempp_installed(),
                                reason="bempp-cl is not installed")


def _icosphere(subdivisions: int) -> np.ndarray:
    """A unit icosphere as vertices and outward-CCW triangles."""
    t = (1.0 + math.sqrt(5.0)) / 2.0
    verts = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t),
             (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    faces = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9),
             (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2),
             (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10),
             (8, 6, 7), (9, 8, 1)]
    for _ in range(subdivisions):
        cache: dict = {}
        new_faces = []

        def mid(a, b):
            key = (min(a, b), max(a, b))
            if key not in cache:
                verts.append(tuple((verts[a][i] + verts[b][i]) / 2.0 for i in range(3)))
                cache[key] = len(verts) - 1
            return cache[key]

        for a, b, c in faces:
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            new_faces += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        faces = new_faces
    v = np.asarray(verts, dtype=float)
    return v / np.linalg.norm(v, axis=1)[:, None], np.asarray(faces, dtype=int)


def _sphere(radius: float, subdivisions: int = 3) -> mesh.SurfaceMesh:
    unit, faces = _icosphere(subdivisions)
    nodes = unit * radius
    return mesh.SurfaceMesh(nodes=[tuple(p) for p in nodes],
                            tris=[(int(a), int(b), int(c), 1) for a, b, c in faces],
                            physical={1: "wall"})


def test_pulsating_sphere_matches_analytic():
    """Real and imaginary parts within 2 percent: this pins the conjugation."""
    radius = 0.3
    sphere = _sphere(radius)
    for frequency in (60.0, 200.0):
        k = 2.0 * math.pi * frequency / C
        points = np.array([[0.0, 0.0, radius + 1.0], [0.0, 0.0, radius + 2.0]])
        got = adapter.exterior_pressure(sphere, frequency=frequency, c=C, rho=RHO,
                                        normal_velocity=1.0, points=points)
        r = np.array([radius + 1.0, radius + 2.0])
        want = (RHO * C * (1j * k * radius) / (1.0 + 1j * k * radius)
                * (radius / r) * np.exp(-1j * k * (r - radius)))
        assert np.all(np.abs(got - want) <= 0.02 * np.abs(want)), (frequency, got, want)


def test_grid_and_fingerprint_follow_the_surface():
    sphere = _sphere(0.3, subdivisions=1)
    fp = adapter.mesh_fingerprint(sphere, 200.0, C)
    assert fp["n_elements"] == len(sphere.tris)
    assert len(fp["mesh_sha256"]) == 64
    assert 0.0 < fp["max_edge_over_lambda"] < 1.0


def test_the_linear_solve_is_dense_lu_up_to_eight_thousand_unknowns():
    """A small system gets the direct solve; a big one gets GMRES."""
    assert adapter.solve_strategy(642) == "dense LU"
    assert adapter.solve_strategy(8000) == "dense LU"
    assert adapter.solve_strategy(8001) == "GMRES"


def test_one_response_call_equals_the_two_single_purpose_ones():
    """The harness gets the impedance and the field from one solve; they must agree."""
    sphere = _sphere(0.3, subdivisions=2)
    points = np.array([[0.0, 0.0, 1.6]])
    z_together, p_together = adapter.exterior_response(
        sphere, frequency=60.0, c=C, rho=RHO, points=points, throat="wall")
    z_alone = adapter.exterior_throat_impedance(
        sphere, frequency=60.0, c=C, rho=RHO, throat="wall")
    p_alone = adapter.exterior_field(
        sphere, frequency=60.0, c=C, rho=RHO, points=points, throat="wall")
    assert z_together == pytest.approx(z_alone, rel=1e-9)
    assert p_together[0] == pytest.approx(p_alone[0], rel=1e-9)


def test_interior_cavity_solves_the_driven_sphere():
    """The cavity half of the interface: a closed sphere driven uniformly.

    This is the interior counterpart of the pulsating sphere and pins the jump
    relation.  The analytic interior pressure at the centre is
    ``i w rho U0 / (k j1(ka))``; the record is flagged so nobody reads it as a
    radiating-horn result.
    """
    radius = 0.3
    sphere = _sphere(radius, subdivisions=2)
    frequency = 60.0
    k = 2.0 * math.pi * frequency / C
    got = adapter.interior_throat_impedance(
        sphere, frequency=frequency, c=C, rho=RHO,
        throat="wall", probe=np.zeros((1, 3)))
    j1 = math.sin(k * radius) / (k * radius) ** 2 - math.cos(k * radius) / (k * radius)
    analytic = 1j * 2.0 * math.pi * frequency * RHO / (k * j1)
    assert abs(got) == pytest.approx(abs(analytic), rel=0.02), (got, analytic)
