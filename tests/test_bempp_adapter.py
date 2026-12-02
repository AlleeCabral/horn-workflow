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


def test_lu_limit_on_a_16_gb_runner():
    """16 GB reaches the 20 000 cap (the raw limit there is 20 724)."""
    assert adapter.lu_max_unknowns(16 * 2**30) == 20000


def test_lu_limit_on_an_8_gb_laptop():
    """floor(sqrt(0.4 * 8 GB / 16)) is 14 654, not the runner's cap."""
    assert adapter.lu_max_unknowns(8 * 2**30) == 14654


def test_strategy_switches_above_the_limit():
    """The threshold is the machine's memory, so two machines stop in two places."""
    runner = 16 * 2**30
    laptop = 8 * 2**30
    assert adapter.solve_strategy(20000, mem_bytes=runner) == "dense LU"
    assert adapter.solve_strategy(20001, mem_bytes=runner) == "GMRES"
    assert adapter.solve_strategy(14654, mem_bytes=laptop) == "dense LU"
    assert adapter.solve_strategy(14655, mem_bytes=laptop) == "GMRES"


def test_every_solve_records_its_unknowns_and_its_method():
    """A number nobody can trace to a linear method is not a result."""
    sphere = _sphere(0.3, subdivisions=1)
    adapter.exterior_pressure(sphere, frequency=60.0, c=C, rho=RHO, normal_velocity=1.0,
                              points=np.array([[0.0, 0.0, 1.6]]))
    record = adapter.last_solve()
    assert record["unknowns"] == len(sphere.tris)
    assert record["method"] in ("dense LU", "GMRES")
    assert record["space"] == "DP0"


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


def _throated(radius: float, subdivisions: int = 2) -> mesh.SurfaceMesh:
    """A pulsating sphere whose one group is driven: the ground test's source."""
    sphere = _sphere(radius, subdivisions)
    return mesh.SurfaceMesh(nodes=sphere.nodes, tris=sphere.tris,
                            physical={1: "throat"})


def test_the_ground_image_carries_the_same_source_as_the_body():
    """The image is one more source of the same strength, never half of one.

    The throat area doubles with the mirror, so a drive normalised by the total
    area would give each patch half a unit of volume velocity and cancel the
    ground gain exactly (measured 2026-12-02: 6.02 dB short).
    """
    body = _throated(0.3)
    image = mesh.ground_image_mesh(body)
    alone = adapter._exterior_drive(body, 60.0, RHO, 1.0, "throat")
    paired = adapter._exterior_drive(image, 60.0, RHO, 1.0, "throat")
    assert float(np.abs(paired).max()) == pytest.approx(float(np.abs(alone).max()))
    assert image.meta["ground_images"] == 2


def test_the_ground_image_radiates_like_its_mirror():
    """One solve of body plus mirror: the pressure roughly doubles at low ka.

    Free-standing against a tangent ground plane, 60 Hz (ka = 0.33): the image
    sits 0.9 m lower in x, so the pair adds coherently and the point one metre
    above the sphere reads about +4 dB, not the +6 dB of a plane through it.
    """
    body = _throated(0.3)
    image = mesh.ground_image_mesh(body)
    points = np.array([[1.3, 0.0, 0.0]])
    z_free, p_free = adapter.exterior_response(body, frequency=60.0, c=C, rho=RHO,
                                              points=points, throat="throat")
    z_ground, p_ground = adapter.exterior_response(image, frequency=60.0, c=C, rho=RHO,
                                                  points=points, throat="throat")
    spl_gain = 20.0 * math.log10(abs(p_ground[0]) / abs(p_free[0]))
    z_gain = 20.0 * math.log10(abs(z_ground) / abs(z_free))
    assert 3.0 < spl_gain < 6.5, spl_gain
    assert 1.0 < z_gain < 6.5, z_gain


def test_the_default_grid_is_the_24_point_passband():
    """The plan's speed budget is 24 frequencies, on the reference's own grid."""
    from hornflow import config

    params = config.load(ROOT / "params" / "horn_jbl_1200b.yaml")
    f = adapter.band_frequencies(params)
    assert len(f) == adapter.DEFAULT_FREQUENCIES == 24
    assert f[0] == pytest.approx(float(params.target.f_low))
    assert f[-1] == pytest.approx(float(params.target.f_high))


def test_the_solver_records_both_ground_and_free_standing_on_one_body_mesh():
    """3.8: both cases, one mesh, and the ground case says so in its record."""
    from hornflow import config, fold
    from hornflow.architecture.front_loaded import build_master

    params = config.load(ROOT / "params" / "horn_jbl_1200b.yaml")
    _, master = build_master(params, "folded_horn")
    candidate = fold.StraightFold().generate(master, {"wall_mm": 18.0})[0]
    solver = adapter.BemppSolver(params)
    free = solver.solve(master=master, candidate=candidate, frequencies=[60.0])
    ground = solver.solve(master=master, candidate=candidate, frequencies=[60.0],
                          ground=True)
    assert free.radiation_condition.startswith("free-standing")
    assert "ground, image mesh in the plane x = " in ground.radiation_condition
    assert ground.validity_flags["ground_plane_m"] is not None
    assert ground.n_elements == 2 * free.n_elements
    assert ground.mesh_sha256 != free.mesh_sha256
    assert (ground.validity_flags["body_mesh_sha256"]
            == free.validity_flags["body_mesh_sha256"])
    assert ground.spl_db[0] > free.spl_db[0] + 1.0



def test_the_mic_stays_the_level_point_when_observation_points_are_given(monkeypatch):
    """should-fix 9: the grid points must not move ``spl_db`` off the mic.

    The stage passes the field-map and event points to the same solve; the level
    at the configured distance is still measured at the mic, and ``p_obs`` still
    holds exactly the points the caller asked for.
    """
    from hornflow import config, fold
    from hornflow.architecture.front_loaded import build_master
    from hornflow.domain import orientation

    params = config.load(ROOT / "params" / "horn_jbl_1200b.yaml")
    _, master = build_master(params, "folded_horn")
    candidate = fold.StraightFold().generate(master, {"wall_mm": 18.0})[0]
    seen = {}

    def fake(solved, *, frequency, c, rho, points):
        seen["points"] = np.asarray(points, dtype=float)
        p = np.full(len(points), 0.1 + 0j)
        p[0] = 1.0 + 0j                     # the mic reads ten times the grid
        return 1.0 + 0j, p

    monkeypatch.setattr(adapter, "exterior_response", fake)
    posed = orientation.playing_candidate(candidate)
    mouth = np.asarray(posed.centreline.points[-1], dtype=float)
    out = np.asarray(posed.centreline.tangents[-1], dtype=float)
    obs = (mouth + out * 5.0)[None, :]
    run = adapter.BemppSolver(params).solve(
        master=master, candidate=candidate, frequencies=[60.0],
        observation_points=obs)
    assert seen["points"].shape == (2, 3)
    assert np.allclose(seen["points"][0],
                       mouth + out * params.simulation.observation_distance)
    assert np.allclose(seen["points"][1], obs[0])
    assert run.p_obs.shape == (1, 1)
    assert np.allclose(run.observation_points, obs)
    level_at_grid = 20.0 * np.log10(abs(run.p_obs[0, 0]) / 20.0e-6)
    assert run.spl_db[0] - level_at_grid == pytest.approx(20.0, abs=1e-9)


def _monopole_pair(frequency, radius, height, points):
    """The two analytic monopoles: the driven sphere and its mirror.

    The exact outside field of a uniformly driven sphere is a monopole of the
    sphere's own strength, so the pair is that monopole summed over the real
    centre and its reflection.
    """
    k = 2.0 * math.pi * frequency / C
    amp = (RHO * C * 1j * k * np.exp(1j * k * radius)
           / (1.0 + 1j * k * radius))
    total = np.zeros(len(points), dtype=complex)
    for centre_x in (height, -height):
        r = np.linalg.norm(np.asarray(points, dtype=float)
                           - np.array([centre_x, 0.0, 0.0]), axis=1)
        total += amp * np.exp(-1j * k * r) / (4.0 * math.pi * r)
    return total


def test_the_ground_image_matches_two_analytic_monopoles():
    """The exact oracle for the image plane: 3.8's mirror is physically right.

    A pulsating sphere of radius 0.3 m with its centre 0.5 m above the plane is
    one source and its image; the mic sits 1 m from the centre.  Both the plane
    the code picks (x = 0 here, because the sphere is lifted to x = 0.5) and the
    per-patch drive are pinned: a share of the drive, or the wrong axis, misses
    this by decibels, not percent.
    """
    radius, height = 0.3, 0.5
    body = _throated(radius)
    lifted = np.asarray(body.nodes, dtype=float) + np.array([height, 0.0, 0.0])
    body = mesh.SurfaceMesh(nodes=[tuple(q) for q in lifted], tris=body.tris,
                            physical=dict(body.physical))
    image = mesh.ground_image_mesh(body, axis=0, at=0.0)
    assert image.meta["ground_plane_m"] == 0.0
    points = np.array([[height + 1.0, 0.0, 0.0]])
    for frequency in (60.0, 120.0):
        _z, p = adapter.exterior_response(image, frequency=frequency, c=C, rho=RHO,
                                          points=points, throat="throat")
        want = _monopole_pair(frequency, radius, height, points)
        got_db = 20.0 * math.log10(abs(p[0]))
        want_db = 20.0 * math.log10(abs(want[0]))
        assert abs(got_db - want_db) <= 1.0, (frequency, got_db, want_db)


def test_the_burton_miller_field_matches_the_pulsating_sphere():
    """The combined field is exact for the sphere, so a wrong eta or H sign shows here."""
    radius = 0.3
    sphere = _sphere(radius)
    points = np.array([[0.0, 0.0, radius + 1.0], [0.0, 0.0, radius + 2.0]])
    got = adapter.exterior_pressure_burton_miller(
        sphere, frequency=60.0, c=C, rho=RHO, normal_velocity=1.0, points=points)
    k = 2.0 * math.pi * 60.0 / C
    r = np.array([radius + 1.0, radius + 2.0])
    want = (RHO * C * (1j * k * radius) / (1.0 + 1j * k * radius)
            * (radius / r) * np.exp(-1j * k * (r - radius)))
    assert np.all(np.abs(got - want) <= 0.05 * np.abs(want)), (got, want)
    assert adapter.last_solve()["formulation"] == "burton-miller"
