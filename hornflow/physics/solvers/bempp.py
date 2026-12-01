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

import numpy as np

from ...domain.evidence import EvidenceLabel
from .base import SimulationRun

SOLVER_NAME = "bempp-cl"
THROAT = "throat"
WALL = "wall"
MOUTH = "mouth"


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


def _space(mesh):
    api = _api()
    grid = grid_from_surface(mesh)
    return api, grid, api.function_space(grid, "P", 1)


def _tag_values(mesh, values: dict) -> np.ndarray:
    """A P1 coefficient per node: the value of the strongest tag it belongs to."""
    nodes = np.asarray(mesh.nodes, dtype=float)
    coeff = np.zeros(len(nodes), dtype=complex)
    for n0, n1, n2, tag in mesh.tris:
        name = mesh.physical.get(tag, str(tag))
        value = values.get(name, 0.0)
        if value != 0.0:
            for i in (n0, n1, n2):
                coeff[i] = value
    return coeff


def _solve_single_layer(mesh, k: float, boundary_value: np.ndarray, interior: bool):
    """Solve p = S sigma with the jump relation for the chosen domain."""
    api, _grid, space = _space(mesh)
    identity = api.operators.boundary.sparse.identity(space, space, space)
    adjoint = api.operators.boundary.helmholtz.adjoint_double_layer(space, space, space, k)
    operator = (0.5 * identity + adjoint) if interior else (-0.5 * identity + adjoint)
    rhs = api.GridFunction(space, coefficients=np.asarray(boundary_value, dtype=complex))
    sigma, _info = api.gmres(operator, rhs, tol=1e-8)
    return api, space, sigma


def _potential(space, sigma, points: np.ndarray, k: float) -> np.ndarray:
    api = _api()
    pts = np.asarray(points, dtype=float).reshape(-1, 3).T
    single = api.operators.potential.helmholtz.single_layer(space, pts, k)
    return np.asarray(single @ sigma).ravel()


def exterior_pressure(mesh, *, frequency: float, c: float, rho: float,
                      normal_velocity: float, points) -> np.ndarray:
    """Pressure at ``points`` for a radiating body, in HornFlow's convention.

    ``normal_velocity`` is the outward normal velocity on every boundary; a
    pulsating sphere is the analytic check.
    """
    k = 2.0 * math.pi * float(frequency) / float(c)
    # bempp convention: dp/dn = +i w rho v_n on the exterior side
    g = _tag_values(mesh, {name: 1j * 2.0 * math.pi * frequency * rho * normal_velocity
                           for name in mesh.physical.values()})
    api, space, sigma = _solve_single_layer(mesh, k, g, interior=False)
    return np.conjugate(_potential(space, sigma, np.asarray(points, dtype=float), k))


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
    g = _tag_values(mesh, values)
    api, space, sigma = _solve_single_layer(mesh, k, g, interior=True)
    if probe is None:
        tag = mesh.tag_of(throat)
        nodes = np.asarray(mesh.nodes, dtype=float)
        ids = sorted({i for t in mesh.tris if t[3] == tag for i in t[:3]})
        probe = nodes[ids].mean(axis=0, keepdims=True)
    p = _potential(space, sigma, np.asarray(probe, dtype=float), k)
    return complex(np.conjugate(p[0]) / float(velocity))


class BemppSolver:
    """The registered 3-D solver: bempp-cl, interior-rigid formulation."""

    name = SOLVER_NAME
    version = "0.4.2"
    fidelity = EvidenceLabel.BEM_SIMULATION.value

    def __init__(self, params):
        self.params = params

    def solve(self, *, master, candidate, frequencies=None,
              formulation: str = "interior-rigid", observation_points=None,
              **_kw) -> SimulationRun:
        from ...manufacturing.meshbuild import body_mesh
        from ... import response

        sim = self.params.simulation
        f = np.asarray(frequencies if frequencies is not None
                       else sim.frequencies(), dtype=float)
        edge = sim.c / float(np.max(f)) / 6.0
        # about 24 stations: enough for lambda/6, small enough for 24 frequencies
        stride = max(1, len(candidate.sections) // 24)
        mesh = body_mesh(candidate, wall_mm=18.0, k=4, max_edge_m=edge, stride=stride)
        fingerprint = mesh_fingerprint(mesh, float(np.max(f)), sim.c)
        zt = np.array([interior_throat_impedance(mesh, frequency=float(fi), c=sim.c,
                                                 rho=sim.rho) for fi in f], dtype=complex)
        # the driver network loaded by the 3-D throat impedance
        coupled = response.simulate(self.params, throat_impedance=zt)
        return SimulationRun(
            candidate_id=candidate.fold_id, architecture_id=master.architecture_id,
            solver=self.name, solver_version=version(), fidelity=self.fidelity,
            frequency_hz=f, drive_voltage_v=sim.voltage,
            spl_db=np.asarray(coupled.spl, dtype=float),
            impedance_real_ohm=np.real(coupled.Ze), impedance_imag_ohm=np.imag(coupled.Ze),
            excursion_rms_m=np.abs(coupled.excursion),
            phase_deg=np.degrees(np.angle(coupled.Ze)),
            z_throat=zt, p_obs=None, formulation=formulation,
            radiation_condition="rigid mouth (interface coupling not solved)",
            observation_points=list(observation_points or []),
            c=sim.c, rho=sim.rho,
            settings_hash=hashlib.sha256(
                f"{sim.c}|{sim.rho}|{sim.mouth_termination}|{formulation}".encode()).hexdigest(),
            **fingerprint,
            warnings=["SPL and excursion come from the 1-D driver network loaded by the "
                      "3-D throat impedance; the 3-D field at the observation points is "
                      "not solved by the interior-rigid formulation"],
            validity_flags={"z_throat": "3-D bempp", "spl": "1-D transfer, not 3-D"})

