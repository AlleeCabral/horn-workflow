"""bempp-cl adapter: the 3-D Helmholtz solve, in HornFlow's time convention.

bempp uses ``exp(-i w t)`` and the Green's function ``exp(+i k r)``; HornFlow uses
``exp(+j w t)`` and ``exp(-j k r)``.  The two describe the same physics, so a
bempp pressure or impedance is converted once, here, by taking its complex
conjugate.  The pulsating-sphere test pins that: a sign slip shows up as the
imaginary part flipping while the real part still matches.

This module imports ``bempp_cl`` lazily: the package is optional (ADR-0010), and
``hornflow`` must import without it.
"""

from __future__ import annotations

import hashlib
import math
import os

import numpy as np

from ...domain.evidence import EvidenceLabel
from .base import SimulationRun

SOLVER_NAME = "bempp-cl"
THROAT = "throat"
WALL = "wall"
MOUTH = "mouth"
# DP0: one unknown per element, and the drive lives on the elements that carry
# the throat tag.  With P1 the drive spread through every node on the rim
# (HORN-142, measured in ADR-0018).
SPACE = "DP"
DEGREE = 0
QUADRATURE_ORDER = 8
# The plan's budget is 24 frequencies, and the AKABAK reference grid is 24
# geometric points across the passband, so the 3-D grid is that grid: a run
# lines up with its cross-check instead of inventing a second one.
DEFAULT_FREQUENCIES = 24


def band_frequencies(params, count: int = DEFAULT_FREQUENCIES) -> np.ndarray:
    """The default 3-D grid: ``count`` geometric points across the passband."""
    return np.geomspace(float(params.target.f_low), float(params.target.f_high),
                        int(count))



def version() -> str:
    from bempp_cl import __version__ as bempp_version

    return str(bempp_version)


def _api():
    from bempp_cl import api

    return api


def grid_from_surface(mesh):
    """A bempp ``Grid`` from a ``SurfaceMesh`` (bempp wants 3 x n arrays)."""
    api = _api()
    nodes = np.asarray(mesh.nodes, dtype=float)
    tris = np.asarray([t[:3] for t in mesh.tris], dtype=np.int64)
    return api.Grid(nodes.T.copy(), tris.T.copy())


def mesh_fingerprint(mesh, frequency: float, c: float) -> dict:
    nodes = np.asarray(mesh.nodes, dtype=float)
    longest = 0.0
    for n0, n1, n2, _tag in mesh.tris:
        for a, b in ((n0, n1), (n1, n2), (n2, n0)):
            longest = max(longest, float(np.linalg.norm(nodes[a] - nodes[b])))
    payload = nodes.tobytes() + np.asarray([t[:3] for t in mesh.tris],
                                          dtype=np.int64).tobytes()
    return {"mesh_sha256": hashlib.sha256(payload).hexdigest(),
            "n_elements": len(mesh.tris),
            "max_edge_over_lambda": longest / (c / float(frequency))}


def require_sound_mesh(mesh) -> dict:
    """Refuse a surface the single-layer formulation cannot be applied to.

    A boundary edge leaks the exterior domain, an inward normal inverts the jump,
    and a non-manifold edge leaves the double-layer's jump undefined.  The throat
    is a solid plug, whose driven face and rigid back are separate disks, so a
    sound body has no exception of any kind (HORN-142).
    """
    from ...manufacturing.meshbuild import edge_manifold_report

    report = edge_manifold_report(mesh)
    problems = []
    if report.get("boundary_edges"):
        problems.append(f"{report['boundary_edges']} boundary edges")
    if report.get("nonmanifold_edges", 0):
        problems.append(f"{report['nonmanifold_edges']} non-manifold edges")
    nodes = np.asarray(mesh.nodes, dtype=float)
    volume = 0.0
    for n0, n1, n2, _tag in mesh.tris:
        volume += float(np.dot(nodes[n0], np.cross(nodes[n1], nodes[n2]))) / 6.0
    if volume <= 0.0:
        problems.append(f"signed volume {volume:.6g} is not outward")
    report["signed_volume_m3"] = volume
    if problems:
        raise ValueError("the mesh is not a closed, outward, manifold surface: "
                         + ", ".join(problems))
    return report


def _space(mesh):
    api = _api()
    grid = grid_from_surface(mesh)
    configure_quadrature()
    return api, grid, api.function_space(grid, SPACE, DEGREE)


def configure_quadrature(order: int = None) -> None:
    """Set the regular quadrature order every assembly in this process uses.

    bempp keeps the order in one global; its default is 4, and a driven face whose
    element size is a fraction of the end-correction length needs more
    (HORN-142, ADR-0018).  ``_space`` sets it on every solve, so a caller that
    changes it cannot leave a run recorded at an order it did not use.
    """
    api = _api()
    api.GLOBAL_PARAMETERS.quadrature.regular = (QUADRATURE_ORDER if order is None
                                               else int(order))


def _element_values(mesh, values: dict) -> np.ndarray:
    """A DP0 coefficient per element: the value of the element's own tag.

    A P1 coefficient lives on the nodes, so a driven patch leaks into every
    element that touches one of its nodes; DP0 keeps the drive on the elements
    that carry the tag.
    """
    coeff = np.zeros(len(mesh.tris), dtype=complex)
    for index, (_n0, _n1, _n2, tag) in enumerate(mesh.tris):
        name = mesh.physical.get(tag, str(tag))
        coeff[index] = values.get(name, 0.0)
    return coeff


LU_MAX_UNKNOWNS = 20000
# A dense complex matrix costs 16 bytes per entry and the solve holds about two
# copies, so an unknown buys 40 bytes of memory: mem / 40 = 0.4 * mem / 16, the
# share of the machine the factorisation may take.
BYTES_PER_UNKNOWN = 40


def machine_memory() -> int:
    """The memory this machine reports, in bytes; 0 when the system will not say."""
    try:
        return int(os.sysconf("SC_PAGE_SIZE")) * int(os.sysconf("SC_PHYS_PAGES"))
    except (AttributeError, OSError, ValueError):
        return 0


def lu_max_unknowns(mem_bytes: int) -> int:
    """Dense LU up to the unknown count this machine can hold, capped at 20 000.

    floor(sqrt(0.4 * mem / 16)), never above ``LU_MAX_UNKNOWNS``: a 16 GB runner
    reaches the cap at 20 724 unknowns and an 8 GB laptop holds 14 654.
    """
    return min(LU_MAX_UNKNOWNS, math.isqrt(max(0, int(mem_bytes)) // BYTES_PER_UNKNOWN))


def solve_strategy(unknowns: int, mem_bytes: int | None = None) -> str:
    """Dense LU while the factorisation fits this machine, GMRES above it.

    LU is direct: no tolerance, no stagnation, the same answer every run, and it
    is the faster of the two near a resonance, where GMRES stalls.  Its cost is
    O(n^3) in time and O(n^2) in memory, so the threshold is the machine's own
    memory and not a constant: a laptop and a 16 GB runner do not stop in the
    same place.  DP0 has one unknown per element, so the count is the element
    count.
    """
    limit = lu_max_unknowns(machine_memory() if mem_bytes is None else mem_bytes)
    return "dense LU" if int(unknowns) <= limit else "GMRES"


LAST_SOLVE: dict = {}


def last_solve() -> dict:
    """What the most recent solve chose, so a job can record its own provenance."""
    return dict(LAST_SOLVE)


def _log(text: str) -> None:
    """One unbuffered line per solve: a 25 minute run has to say what it is doing."""
    print(f"bempp: {text}", flush=True)


def _solve_linear(api, operator, rhs, space):
    """The one place the linear solve is chosen, so a run records which it got."""
    unknowns = int(space.global_dof_count)
    strategy = solve_strategy(unknowns)
    LAST_SOLVE.update({"unknowns": unknowns, "method": strategy,
                       "space": f"{SPACE}{DEGREE}", "quadrature": QUADRATURE_ORDER,
                       "lu_max_unknowns": lu_max_unknowns(machine_memory())})
    _log(f"{unknowns} unknowns, {strategy} ({SPACE}{DEGREE}, "
         f"quadrature {QUADRATURE_ORDER})")
    if strategy == "dense LU":
        return api.linalg.lu(operator, rhs)
    sigma, _info = api.gmres(operator, rhs, tol=1e-8)
    return sigma


def _solve_single_layer(mesh, k: float, boundary_value: np.ndarray, interior: bool):
    """Solve p = S sigma with the jump relation for the chosen domain."""
    if len(boundary_value) != len(mesh.tris):
        raise ValueError(f"the drive has {len(boundary_value)} values for "
                         f"{len(mesh.tris)} elements")
    api, _grid, space = _space(mesh)
    if int(space.global_dof_count) != len(mesh.tris):
        # the element coefficients are matched to the mesh's own element order,
        # so a space that dropped or reordered elements would misplace the drive
        raise ValueError(f"the {SPACE}{DEGREE} space has "
                         f"{int(space.global_dof_count)} unknowns for "
                         f"{len(mesh.tris)} elements")
    identity = api.operators.boundary.sparse.identity(space, space, space)
    adjoint = api.operators.boundary.helmholtz.adjoint_double_layer(space, space, space, k)
    operator = (0.5 * identity + adjoint) if interior else (-0.5 * identity + adjoint)
    rhs = api.GridFunction(space, coefficients=np.asarray(boundary_value, dtype=complex))
    sigma = _solve_linear(api, operator, rhs, space)
    LAST_SOLVE["formulation"] = "single layer (interior)" if interior else "single layer"
    return api, space, sigma


def _potential(space, sigma, points: np.ndarray, k: float) -> np.ndarray:
    api = _api()
    pts = np.asarray(points, dtype=float).reshape(-1, 3).T
    single = api.operators.potential.helmholtz.single_layer(space, pts, k)
    return np.asarray(single @ sigma).ravel()


def _space_dp1(mesh):
    """The discontinuous-P1 space the hypersingular operator requires."""
    api = _api()
    grid = grid_from_surface(mesh)
    configure_quadrature()
    return api, grid, api.function_space(grid, "DP", 1)


def _dp1_element_values(space, boundary_value) -> np.ndarray:
    """Element constants as a discontinuous-P1 coefficient vector."""
    coeff = np.zeros(int(space.global_dof_count), dtype=complex)
    for index, value in enumerate(np.asarray(boundary_value, dtype=complex)):
        for dof in space.cell_dofs(int(index)):
            coeff[int(dof)] = value
    return coeff


def _solve_burton_miller(mesh, k: float, boundary_value: np.ndarray):
    """The Burton-Miller combined field for the exterior Neumann problem.

    The single-layer equation ``(-1/2 I + D') sigma = g`` is not unique at the body's
    interior eigenfrequencies.  Burton-Miller adds ``eta`` times the hypersingular
    equation, with the boundary pressure as the one unknown:

        [(1/2 I + D) + eta H] p = S g + eta (3/2 I - D') g,   eta = i / k

    The two traces are p_b = S g - (-1/2 I + D) p_b and g = (-1/2 I + D') g + H p_b,
    since the exterior Dirichlet trace of the double layer is (-1/2 I + D) and its
    normal derivative is -H; the combination below is the first plus eta times the
    second, which is unique at every frequency.  ``eta`` carries a length so that the
    hypersingular trace and the pressure have the same units.  The hypersingular
    operator exists for the discontinuous-P1 space only, so this path solves in DP1:
    three unknowns per element instead of DP0's one, and the drive, constant per
    element, is expanded onto the element's three dofs.
    """
    if len(boundary_value) != len(mesh.tris):
        raise ValueError(f"the drive has {len(boundary_value)} values for "
                         f"{len(mesh.tris)} elements")
    api, _grid, space = _space_dp1(mesh)
    identity = api.operators.boundary.sparse.identity(space, space, space)
    double = api.operators.boundary.helmholtz.double_layer(space, space, space, k)
    adjoint = api.operators.boundary.helmholtz.adjoint_double_layer(space, space, space, k)
    single = api.operators.boundary.helmholtz.single_layer(space, space, space, k)
    hypersingular = api.operators.boundary.helmholtz.hypersingular(space, space, space, k)
    eta = 1j / float(k)
    operator = (0.5 * identity + double) + eta * hypersingular
    g = api.GridFunction(space, coefficients=_dp1_element_values(space, boundary_value))
    rhs = single @ g + eta * ((1.5 * identity - adjoint) @ g)
    pressure = _solve_linear(api, operator, rhs, space)
    LAST_SOLVE["formulation"] = "burton-miller"
    return api, space, pressure, g


def exterior_throat_impedance_burton_miller(mesh, *, frequency: float, c: float, rho: float,
                                            volume_velocity: float = 1.0,
                                            throat: str = THROAT) -> complex:
    """Mean throat pressure over the volume velocity, from the combined field."""
    ids, _area = _throat_patch(mesh, throat)
    nodes = np.asarray(mesh.nodes, dtype=float)
    z, _p = exterior_response_burton_miller(mesh, frequency=frequency, c=c, rho=rho,
                                           points=nodes[ids],
                                           volume_velocity=volume_velocity, throat=throat)
    return z


def exterior_pressure_burton_miller(mesh, *, frequency: float, c: float, rho: float,
                                    normal_velocity: float, points) -> np.ndarray:
    """Pressure at ``points`` from the combined field, for the sphere oracle."""
    k = 2.0 * math.pi * float(frequency) / float(c)
    g = _element_values(mesh, {name: 1j * 2.0 * math.pi * frequency * rho * normal_velocity
                               for name in mesh.physical.values()})
    api, space, pressure, g_fun = _solve_burton_miller(mesh, k, g)
    field = _representation(api, space, pressure, g_fun, k,
                            np.asarray(points, dtype=float).reshape(-1, 3))
    return np.conjugate(field)


def _representation(api, space, pressure, g, k: float, points) -> np.ndarray:
    """``p(x) = S g - D p``: the exterior field of the combined-field solution."""
    pts = np.asarray(points, dtype=float).reshape(-1, 3).T
    single = api.operators.potential.helmholtz.single_layer(space, pts, k)
    double = api.operators.potential.helmholtz.double_layer(space, pts, k)
    return np.asarray(single @ g - double @ pressure).ravel()


def exterior_response_burton_miller(mesh, *, frequency: float, c: float, rho: float,
                                    points, volume_velocity: float = 1.0,
                                    throat: str = THROAT) -> tuple:
    """Throat impedance and pressure from the Burton-Miller combined field.

    Same drive, same points and the same conjugation as ``exterior_response``, so the
    two formulations are read against each other without a second convention.
    """
    k = 2.0 * math.pi * float(frequency) / float(c)
    g_values = _exterior_drive(mesh, frequency, rho, volume_velocity, throat)
    api, space, pressure, g = _solve_burton_miller(mesh, k, g_values)
    ids, _area = _throat_patch(mesh, throat)
    nodes = np.asarray(mesh.nodes, dtype=float)
    p_throat = _representation(api, space, pressure, g, k, nodes[ids])
    p_points = _representation(api, space, pressure, g, k,
                               np.asarray(points, dtype=float).reshape(-1, 3))
    z = complex(np.conjugate(np.mean(p_throat))) / float(volume_velocity)
    return z, np.conjugate(p_points) / float(volume_velocity)


def exterior_pressure(mesh, *, frequency: float, c: float, rho: float,
                      normal_velocity: float, points) -> np.ndarray:
    """Pressure at ``points`` for a radiating body, in HornFlow's convention.

    ``normal_velocity`` is the outward normal velocity on every boundary; a
    pulsating sphere is the analytic check.
    """
    k = 2.0 * math.pi * float(frequency) / float(c)
    # bempp convention: dp/dn = +i w rho v_n on the exterior side
    g = _element_values(mesh, {name: 1j * 2.0 * math.pi * frequency * rho * normal_velocity
                           for name in mesh.physical.values()})
    api, space, sigma = _solve_single_layer(mesh, k, g, interior=False)
    return np.conjugate(_potential(space, sigma, np.asarray(points, dtype=float), k))


def _throat_patch(mesh, throat: str) -> tuple:
    tag = mesh.tag_of(throat)
    nodes = np.asarray(mesh.nodes, dtype=float)
    ids = sorted({i for t in mesh.tris if t[3] == tag for i in t[:3]})
    area = 0.0
    for n0, n1, n2, t in mesh.tris:
        if t != tag:
            continue
        area += 0.5 * float(np.linalg.norm(
            np.cross(nodes[n1] - nodes[n0], nodes[n2] - nodes[n0])))
    return ids, max(area, 1e-12)


def _exterior_drive(mesh, frequency: float, rho: float, volume_velocity: float,
                    throat: str) -> np.ndarray:
    """Neumann data for unit volume velocity on each throat patch.

    A ground image carries the same source as the body, not half of it, so the
    area that normalises the drive is the area of one patch: ``ground_images``.
    """
    ids, area = _throat_patch(mesh, throat)
    images = max(1, int(mesh.meta.get("ground_images", 1)))
    normal_velocity = float(volume_velocity) / (area / images)
    values = {name: 0.0 for name in mesh.physical.values()}
    # bempp convention: dp/dn = +i w rho v_n; the patch normal points into the air
    values[throat] = 1j * 2.0 * math.pi * frequency * rho * normal_velocity
    return _element_values(mesh, values)



def exterior_response(mesh, *, frequency: float, c: float, rho: float,
                      points, volume_velocity: float = 1.0,
                      throat: str = THROAT) -> tuple:
    """Throat impedance and pressure at ``points`` from the SAME boundary solve.

    The validation harness needs both at every frequency; solving twice would
    double hours of compute for identical numbers.
    """
    k = 2.0 * math.pi * float(frequency) / float(c)
    g = _exterior_drive(mesh, frequency, rho, volume_velocity, throat)
    _api_, space, sigma = _solve_single_layer(mesh, k, g, interior=False)
    ids, _area = _throat_patch(mesh, throat)
    nodes = np.asarray(mesh.nodes, dtype=float)
    p_throat = _potential(space, sigma, nodes[ids], k)
    p_points = _potential(space, sigma, np.asarray(points, dtype=float).reshape(-1, 3), k)
    z = complex(np.conjugate(np.mean(p_throat))) / float(volume_velocity)
    return z, np.conjugate(p_points) / float(volume_velocity)



def exterior_throat_impedance(mesh, *, frequency: float, c: float, rho: float,
                              volume_velocity: float = 1.0,
                              throat: str = THROAT) -> complex:
    """Mean throat pressure / volume velocity of the open thick-wall body.

    The bore is part of the exterior domain; the throat disk is the driven
    Neumann patch and the mouth is open.  Returned in HornFlow's convention.
    """
    ids, _area = _throat_patch(mesh, throat)
    nodes = np.asarray(mesh.nodes, dtype=float)
    z, _p = exterior_response(mesh, frequency=frequency, c=c, rho=rho, points=nodes[ids],
                              volume_velocity=volume_velocity, throat=throat)
    return z


def exterior_field(mesh, *, frequency: float, c: float, rho: float,
                   volume_velocity: float = 1.0, points, throat: str = THROAT) -> np.ndarray:
    """Pressure per unit throat volume velocity at ``points`` (HornFlow)."""
    _z, p = exterior_response(mesh, frequency=frequency, c=c, rho=rho, points=points,
                              volume_velocity=volume_velocity, throat=throat)
    return p


def interior_throat_impedance(mesh, *, frequency: float, c: float, rho: float,
                              velocity: float = 1.0, throat: str = THROAT,
                              probe: np.ndarray = None) -> complex:
    """Throat impedance of the closed cavity, in HornFlow's convention.

    The throat is driven with unit volume velocity; the wall and mouth are rigid
    (this is the cavity half of the interface problem, not the radiating horn).
    """
    k = 2.0 * math.pi * float(frequency) / float(c)
    # the outward normal at the throat points out of the cavity, so the velocity
    # into the cavity is -v; bempp: dp/dn = +i w rho (outward v) = -i w rho v
    values = {name: 0.0 for name in mesh.physical.values()}
    values[throat] = -1j * 2.0 * math.pi * frequency * rho * float(velocity)
    g = _element_values(mesh, values)
    api, space, sigma = _solve_single_layer(mesh, k, g, interior=True)
    if probe is None:
        tag = mesh.tag_of(throat)
        nodes = np.asarray(mesh.nodes, dtype=float)
        ids = sorted({i for t in mesh.tris if t[3] == tag for i in t[:3]})
        probe = nodes[ids].mean(axis=0, keepdims=True)
    p = _potential(space, sigma, np.asarray(probe, dtype=float), k)
    return complex(np.conjugate(p[0]) / float(velocity))


class BemppSolver:
    """The registered 3-D solver: bempp-cl, exterior formulation."""

    name = SOLVER_NAME
    version = "0.4.2"
    fidelity = EvidenceLabel.BEM_SIMULATION.value

    def __init__(self, params):
        self.params = params

    def solve(self, *, master, candidate, frequencies=None, ground: bool = False,
              formulation: str = "exterior-open", observation_points=None,
              acoustic_wall_mm: float = 80.0, body=None, **_kw) -> SimulationRun:
        from ...domain import orientation
        from ...manufacturing.meshbuild import exterior_body_mesh
        from ... import mesh, response, theory

        sim = self.params.simulation
        f = np.asarray(frequencies if frequencies is not None
                       else band_frequencies(self.params), dtype=float)
        # 3.8's comparison mesh: a lambda/6 body of this geometry is 16 224
        # triangles and 8 065 unknowns, one such solve already exceeds the
        # plan's 10-minute budget, and the pair would not run at all.  Both
        # cases share this mesh, so their difference is one mesh's difference.
        # The body is built in the fold's playing pose: mouth axis horizontal,
        # fold plane vertical, resting on its lowest point (domain.orientation).
        # A caller that already built it passes it in (`body`), so the stage
        # builds one body mesh instead of one per solve and per block.
        up_axis = orientation.up_axis_for(self.params)
        posed = orientation.playing_candidate(candidate, up_axis)
        if body is None:
            body = exterior_body_mesh(posed, acoustic_wall_mm=acoustic_wall_mm, k=4,
                                      stride=2)
        body_sha = mesh_fingerprint(body, float(np.max(f)), sim.c)["mesh_sha256"]
        solved = mesh.ground_image_mesh(body) if ground else body
        fingerprint = mesh_fingerprint(solved, float(np.max(f)), sim.c)
        mouth = np.asarray(posed.centreline.points[-1], dtype=float)
        out = np.asarray(posed.centreline.tangents[-1], dtype=float)
        # The mic is always the first probe, so ``spl_db`` is the level at the
        # configured distance whatever points the caller asked for; ``p_obs``
        # still holds exactly the caller's points (should-fix 9).
        mic = (mouth + out * float(sim.observation_distance))[None, :]
        observed = (np.asarray(observation_points, dtype=float).reshape(-1, 3)
                    if observation_points is not None else None)
        points = mic if observed is None else np.vstack([mic, observed])
        zt = np.empty(len(f), dtype=complex)
        probe = np.empty((len(f), len(points)), dtype=complex)
        for i, fi in enumerate(f):
            # one solve per frequency answers the throat and the whole field
            zt[i], probe[i] = exterior_response(
                solved, frequency=float(fi), c=sim.c, rho=sim.rho, points=points)
        # the driver network loaded by the 3-D throat impedance: the network has
        # its own 400-point grid, so the 24 measured impedances are interpolated
        # onto it and the outputs read back on the measured frequencies
        def z_at(freq) -> np.ndarray:
            freq = np.asarray(freq, dtype=float)
            return np.interp(freq, f, zt.real) + 1j * np.interp(freq, f, zt.imag)

        coupled = response.simulate(self.params, throat_impedance=z_at)
        grid = np.asarray(sim.frequencies(), dtype=float)
        u_drive = coupled.velocity * self.params.driver.Sd
        u_throat = (np.interp(f, grid, u_drive.real)
                    + 1j * np.interp(f, grid, u_drive.imag))
        p_per_u = probe if observed is None else probe[:, 1:]
        p_obs = p_per_u * u_throat[:, None]
        mic_p = p_obs[:, 0] if observed is None else probe[:, 0] * u_throat
        spl = 20.0 * np.log10(np.maximum(np.abs(mic_p), 1e-12) / theory.P_REF)
        return SimulationRun(
            candidate_id=candidate.fold_id, architecture_id=master.architecture_id,
            solver=self.name, solver_version=version(), fidelity=self.fidelity,
            frequency_hz=f, drive_voltage_v=sim.voltage, spl_db=spl,
            impedance_real_ohm=np.real(coupled.Ze), impedance_imag_ohm=np.imag(coupled.Ze),
            excursion_rms_m=np.abs(coupled.excursion),
            phase_deg=np.degrees(np.angle(coupled.Ze)),
            z_throat=zt, p_obs=p_obs, formulation=formulation,
            radiation_condition=(
                f"ground, image mesh in the plane {solved.meta['ground_plane']}"
                if ground else "free-standing, open mouth (exterior domain)"),
            observation_points=[list(map(float, q))
                                for q in (observed if observed is not None else points)],
            c=sim.c, rho=sim.rho,
            settings_hash=hashlib.sha256(
                f"{sim.c}|{sim.rho}|{acoustic_wall_mm}|{formulation}|"
                f"{'ground' if ground else 'free'}|{SPACE}{DEGREE}|q{QUADRATURE_ORDER}"
                .encode()).hexdigest(),
            **fingerprint,
            validity_flags={"z_throat": "3-D bempp mean throat pressure",
                            "spl": "3-D field at the observation point",
                            "3-D": "not validated (HORN-142)",
                            "acoustic_wall_mm": float(acoustic_wall_mm),
                            "space": f"{SPACE}{DEGREE}",
                            "quadrature_regular": int(QUADRATURE_ORDER),
                            "unknowns": int(len(solved.tris)),
                            "body_mesh_sha256": body_sha,
                            "pose": orientation.pose_record(candidate, up_axis),
                            "ground_plane_m": solved.meta.get("ground_plane_m")})


