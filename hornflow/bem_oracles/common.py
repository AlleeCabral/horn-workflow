"""What every oracle shares: the constants, the 1-D reference, one graded solve.

Split out of ``hornflow/bem_validate.py`` (HORN-194).  The oracles import from here
and never from each other, so a change to one oracle cannot reach another; the
facade in ``bem_validate`` re-exports all of it so every existing import still works.
"""

from __future__ import annotations

import math
import time
from pathlib import Path

import numpy as np

EXAMPLE = Path(__file__).resolve().parents[2] / "params" / "horn_jbl_1200b.yaml"
REFERENCE_DIR = (Path(__file__).resolve().parents[2] / "tests" / "fixtures"
                 / "bem_export")
LIMITS = {"f_passband_max": 200.0, "wall_mm": 18.0, "min_bend_radius_m": 0.0}
WALLS_MM = (80.0, 120.0)
D1_LOW_DB, D1_HIGH_DB = 1.0, 2.0
D1_SOLVER_DB = 2.0
C_AIR = 343.0
RHO_AIR = 1.205
REFERENCE = "Rad1_23Sept26"
CONTROLS = ("Jbl1200B_horn_19Sept26", "Rad1_22Sept26")
CHANNEL_CURVE = {"z_db": "RadImp1", "spl_db": "Mic1", "excursion_db": "LE1"}
CHANNELS = tuple(CHANNEL_CURVE)
DESIGN_CURVES = {"Rad1_23Sept26": ("RadImp1", "Mic1", "LE1"),
                 "Jbl1200B_horn_19Sept26": ("RadImp1", "Mic1", "LE1"),
                 "Rad1_22Sept26": ("LE1",)}

def decibels(value: float) -> float:
    """20 log10, undefined at zero."""
    if value <= 0.0:
        raise ValueError("a ratio of zero or less has no decibel value")
    return 20.0 * math.log10(value)


def ratio(measured: complex, reference: complex) -> float:
    """|measured| / |reference|, the like-for-like magnitude ratio."""
    return abs(complex(measured)) / abs(complex(reference))


def _straight_candidate():
    from .. import config, fold
    from ..architecture.front_loaded import build_master

    params = config.load(EXAMPLE)
    _, master = build_master(params, "folded_horn")
    return params, fold.StraightFold().generate(master, LIMITS)[0]


def _reference(frequency: float) -> complex:
    """The 1-D Webster throat impedance of the same design at the frequency."""
    from .. import theory

    params, _candidate = _straight_candidate()
    sim = params.simulation
    design = theory.solve_design(params.horn, params.target, c=sim.c, rho=sim.rho)
    z = theory.finite_throat_impedance(design, np.array([float(frequency)]),
                                       sim.mouth_termination, sim.segments)
    return complex(z[0])


def _mesh(sides: int, wall_mm: float):
    from ..manufacturing import meshbuild

    _params, candidate = _straight_candidate()
    return meshbuild.exterior_body_mesh(candidate, acoustic_wall_mm=float(wall_mm),
                                        k=int(sides))


def _measure(frequency: float, sides: int, wall_mm: float):
    """(elements, seconds, throat impedance) for one graded mesh."""
    from ..physics.solvers import bempp as adapter

    params, _candidate = _straight_candidate()
    mesh = _mesh(sides, wall_mm)
    started = time.perf_counter()
    z = adapter.exterior_throat_impedance(mesh, frequency=float(frequency),
                                          c=params.simulation.c,
                                          rho=params.simulation.rho)
    return len(mesh.tris), time.perf_counter() - started, complex(z)


def _mic_point() -> np.ndarray:
    """The AKABAK Mic1 point: one observation distance on axis past the mouth."""
    params, candidate = _straight_candidate()
    end = np.asarray(candidate.centreline.points[-1], dtype=float)
    out = end - np.asarray(candidate.centreline.points[-2], dtype=float)
    out = out / np.linalg.norm(out)
    return end + out * float(params.simulation.observation_distance)


def _measure_pair(frequency: float, sides: int = 4, wall_mm: float = WALLS_MM[0]):
    """(elements, seconds, throat impedance, pressure at the mic) from ONE solve."""
    from ..physics.solvers import bempp as adapter

    params, _candidate = _straight_candidate()
    mesh = _mesh(sides, wall_mm)
    started = time.perf_counter()
    z, p = adapter.exterior_response(mesh, frequency=float(frequency),
                                     c=params.simulation.c, rho=params.simulation.rho,
                                     points=_mic_point())
    return len(mesh.tris), time.perf_counter() - started, complex(z), complex(p[0])


def finish_at(frequencies, z, p_per_volume_velocity, *, half_space: bool = False):
    """Load the 1-D driver network with a measured throat impedance: SPL and excursion.

    ``response.simulate`` holds the driver two-port on its own frequency grid, so the
    measured impedances are interpolated onto that grid (real and imaginary parts
    separately), the network is solved once, and the outputs are read back on
    ``frequencies``.  The grid is dense (400 points), so the interpolation only fills
    the gaps between two measured points.  ``half_space`` is the configuration's own
    mounting: off is free-standing 4 pi, which is what the D1 comparison needs, and on is
    the 2 pi the 3.8 ground case compares with.  (The keyword keeps its old name for
    the oracle scripts; the model itself carries the solid angle.)
    """
    from .. import response, theory

    from dataclasses import replace

    params, _candidate = _straight_candidate()
    params = replace(params, simulation=replace(
        params.simulation,
        solid_angle_sr=(2.0 if half_space else 4.0) * math.pi))
    grid = np.asarray(params.simulation.frequencies(), dtype=float)
    measured = np.asarray(frequencies, dtype=float)
    z = np.asarray(z, dtype=complex)
    on_grid = np.interp(grid, measured, z.real) + 1j * np.interp(grid, measured, z.imag)
    coupled = response.simulate(params, throat_impedance=on_grid)
    volume_velocity = np.interp(measured, grid, (coupled.velocity * params.driver.Sd).real) \
        + 1j * np.interp(measured, grid, (coupled.velocity * params.driver.Sd).imag)
    p_obs = np.asarray(p_per_volume_velocity, dtype=complex) * volume_velocity
    spl = 20.0 * np.log10(np.maximum(np.abs(p_obs), 1e-12) / theory.P_REF)
    excursion = np.interp(measured, grid, np.abs(coupled.excursion))
    return {"spl_db": spl, "excursion": excursion}


def _finish(z, p_per_volume_velocity):
    """The D1 harness's own call: the 24 reference frequencies, 1-D against 3-D."""
    return finish_at(reference(REFERENCE, "Mic1")[0], z, p_per_volume_velocity)


def _one_d_series(freq) -> tuple:
    """(throat impedance, complex mic pressure per throat volume velocity) from Webster.

    Free-standing: `half_space` off, so the piston transfer uses 4 pi, the same
    mounting the AKABAK reference and the headless solve use.
    """
    from dataclasses import replace

    from .. import theory

    params, _candidate = _straight_candidate()
    sim = replace(params.simulation, solid_angle_sr=4.0 * math.pi)
    design = theory.solve_design(params.horn, params.target, c=sim.c, rho=sim.rho)
    freq = np.asarray(freq, dtype=float)
    z = theory.finite_throat_impedance(design, freq, sim.mouth_termination, sim.segments)
    w = 2.0 * np.pi * freq
    r = float(sim.observation_distance)
    k = theory.k_of(freq, sim.c)
    transfer = 1j * w * sim.rho * np.exp(-1j * k * r) / (4.0 * np.pi * r)
    ratio = theory.mouth_volume_velocity(design, freq, np.ones_like(freq),
                                        sim.mouth_termination, sim.segments)
    return np.asarray(z, dtype=complex), np.asarray(transfer * ratio, dtype=complex)


def one_dimensional_pressure(freq) -> np.ndarray:
    """The 1-D pressure at the mic per unit throat volume velocity, with its phase.

    The magnitude is the level a case compares; the phase is what a signal needs,
    because a delay is a phase.
    """
    return _one_d_series(freq)[1]


def _one_dimensional(freq) -> tuple:
    """(throat impedance, pressure per throat volume velocity) from Webster."""
    z, pressure = _one_d_series(freq)
    return z, np.abs(pressure)


def peak_frequency(freq, values) -> float:
    """The frequency of the largest magnitude."""
    values = np.abs(np.asarray(values))
    return float(np.asarray(freq)[int(np.argmax(values))])
