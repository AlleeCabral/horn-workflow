"""The baffled-piston oracle: 3-D against Rayleigh (HORN-142, ADR-0018).

Split out of ``hornflow/bem_validate.py`` (HORN-194).
"""

from __future__ import annotations

import numpy as np

from .common import C_AIR, RHO_AIR

PISTON_RADIUS = 0.13            # [m], the JBL throat radius
PISTON_THICKNESS = 0.006        # [m], thin enough that the rim is not a duct
PISTON_SEGMENTS = 48


def piston_mesh(radius: float = PISTON_RADIUS, thickness: float = PISTON_THICKNESS,
                segments: int = PISTON_SEGMENTS):
    """A thin disk driven as one rigid plate: a piston in a rigid baffle.

    The two faces carry opposite normal velocities (the plate moves in one
    direction), so the mid-plane of the disk is a nodal surface for the normal
    velocity and acts as the rigid infinite baffle.  Driving them outward like a
    breathing lens instead would fill the 6 mm gap and measure the gap, not the
    piston; that is what the first run of this oracle did (HORN-142, 2026-12-03).

    Tag 1 is the driven face at z = t (outward +z), tag 3 the other face (outward
    -z, velocity -v), tag 2 the rim (a translation leaves it tangential, so 0).
    """
    from ..mesh import SurfaceMesh

    n = int(segments)
    angle = np.linspace(0.0, 2.0 * np.pi, n, endpoint=False)
    ring = np.column_stack([radius * np.cos(angle), radius * np.sin(angle)])
    nodes = [(float(x), float(y), 0.0) for x, y in ring]
    nodes += [(float(x), float(y), float(thickness)) for x, y in ring]
    nodes += [(0.0, 0.0, 0.0), (0.0, 0.0, float(thickness))]
    low, high = 2 * n, 2 * n + 1
    tris = []
    for i in range(n):
        j = (i + 1) % n
        tris.append((low, i, j, 3))                      # face at z = 0, outward -z
        tris.append((high, n + j, n + i, 1))             # face at z = t, outward +z
        tris.append((i, n + i, n + j, 2))                # rim
        tris.append((i, n + j, j, 2))
    m = SurfaceMesh()
    m.nodes, m.tris = nodes, tris
    m.physical = {1: "throat", 2: "wall", 3: "back"}
    m.meta = {"kind": "piston-in-baffle", "radius_m": float(radius),
              "thickness_m": float(thickness), "segments": n}
    return m


def piston_impedance_analytic(frequency: float, *, radius: float = PISTON_RADIUS,
                              c: float = C_AIR, rho: float = RHO_AIR) -> complex:
    """Rayleigh: Z = rho c S (R1 + j X1), with R1 = 1 - 2 J1(x)/x, X1 = 2 H1(x)/x."""
    from scipy.special import j1, struve

    k = 2.0 * np.pi * float(frequency) / float(c)
    x = 2.0 * k * float(radius)
    area = np.pi * float(radius) ** 2
    resistance = 1.0 - 2.0 * j1(x) / x
    reactance = 2.0 * struve(1, x) / x
    return complex(float(rho) * float(c) * area * complex(resistance, reactance))


def piston_impedance(frequency: float, *, solve=None) -> complex:
    """The baffled piston impedance, one face of the translating plate."""
    from ..physics.solvers import bempp as adapter

    if solve is not None:
        return complex(solve(float(frequency)))
    return complex(adapter.exterior_translating_impedance(
        piston_mesh(), frequency=float(frequency), c=C_AIR, rho=RHO_AIR,
        plus="throat", minus="back"))


def piston_check(frequencies=(84.0, 210.0, 420.0), *, solve=None) -> list:
    """|Z| and phase against the analytic piston, ka 0.2, 0.5 and 1.0."""
    rows = []
    for frequency in frequencies:
        got = piston_impedance(float(frequency), solve=solve)
        want = piston_impedance_analytic(float(frequency))
        diff_db = 20.0 * np.log10(abs(got) / abs(want))
        phase = float(np.degrees(np.angle(got)) - np.degrees(np.angle(want)))
        rows.append({"frequency": float(frequency), "z_bem": abs(got), "z_analytic": abs(want),
                     "db": float(diff_db), "phase_deg": phase,
                     "within": bool(abs(diff_db) <= 2.0 and abs(phase) <= 10.0)})
    return rows
