"""The spherical-cap oracle: 3-D against the Legendre series (HORN-161).

Split out of ``hornflow/bem_validate.py`` (HORN-194).
"""

from __future__ import annotations

import math

import numpy as np

from .common import C_AIR, RHO_AIR
from .sphere import SPHERE_RADIUS, SPHERE_SUBDIVISIONS, _icosphere

CAP_RADIUS = SPHERE_RADIUS          # [m], the sphere the cap sits on
CAP_THETA0_DEG = 30.0               # the cap half-angle the case drives
CAP_KA = (0.2, 0.5, 1.0, 2.0)       # the four ka rows of the replacement oracle
CAP_DB, CAP_PHASE_DEG = 2.0, 10.0   # the band the baffled piston row had
CAP_TERMS = 200000                  # a runaway guard, not a truncation plan


def cap_mesh(radius: float = SPHERE_RADIUS, theta0_deg: float = 30.0,
             subdivisions: int = SPHERE_SUBDIVISIONS):
    """The sphere oracle's surface with the cap elements tagged ``throat``.

    The cap is the set of faces whose own centroid lies inside the cone of
    half-angle ``theta0`` about ``+z``; a face that straddles the rim belongs to
    the side its centroid is on.  Everything else is the rigid ``wall``.  The
    mesh is the same icosphere the pulsating-sphere oracle uses.
    """
    from ..mesh import SurfaceMesh

    unit, faces = _icosphere(subdivisions)
    nodes = unit * float(radius)
    limit = math.cos(math.radians(float(theta0_deg)))
    tris = []
    for a, b, c in faces:
        centroid = unit[a] + unit[b] + unit[c]
        centroid = centroid / float(np.linalg.norm(centroid))
        tris.append((int(a), int(b), int(c), 1 if centroid[2] >= limit - 1e-12 else 2))
    m = SurfaceMesh(nodes=[tuple(p) for p in nodes], tris=tris,
                    physical={1: "throat", 2: "wall"})
    m.meta = {"kind": "spherical-cap", "radius_m": float(radius),
              "theta0_deg": float(theta0_deg), "subdivisions": int(subdivisions)}
    return m


def cap_frequency(ka: float, *, radius: float = CAP_RADIUS, c: float = C_AIR) -> float:
    """The frequency at which a sphere of ``radius`` sits on ``ka``."""
    return float(ka) * float(c) / (2.0 * math.pi * float(radius))


def cap_frequencies(kas=CAP_KA, *, radius: float = CAP_RADIUS,
                    c: float = C_AIR) -> list:
    """The case's frequency list: one frequency per ka row."""
    return [cap_frequency(ka, radius=radius, c=c) for ka in kas]


def _hankel_ratios(x: float):
    """Yield ``h_n(x) / h_n'(x)`` for n = 0, 1, 2, ... by an upward recurrence.

    ``scipy.special.spherical_yn`` overflows around order 150 at small ``x``, and
    the cap series needs orders in the thousands: the cap's Legendre coefficients
    decay only as ``n ** -3/2``.  The ratios themselves stay bounded, so they come
    from the recurrence ``u_n = h_n / h_{n-1}``, which is stable in the growing
    direction, instead of from the values.
    """
    from scipy.special import spherical_jn, spherical_yn

    def h(n):
        return spherical_jn(n, x) + 1j * spherical_yn(n, x)

    def dh(n):
        return spherical_jn(n, x, True) + 1j * spherical_yn(n, x, True)

    yield h(0) / dh(0)
    u = h(1) / h(0)
    yield 1.0 / (1.0 / u - 2.0 / x)
    n = 2
    while True:
        u = (2.0 * n - 1.0) / x - 1.0 / u
        yield 1.0 / (1.0 / u - (n + 1.0) / x)
        n += 1


def cap_series(frequency: float, *, radius: float = CAP_RADIUS,
               theta0_deg: float = CAP_THETA0_DEG, c: float = C_AIR,
               rho: float = RHO_AIR, tolerance: float = 1e-6,
               max_terms: int = CAP_TERMS, block: int = 128) -> dict:
    """The cap impedance's Legendre series, and how far it was carried.

    Morse and Ingard 7.2.  For a rigid sphere of radius ``a`` driven with radial
    velocity ``v0`` inside the cone ``theta < theta0`` and held still outside it,
    the pressure is ``sum_n A_n h_n(k r) P_n(cos theta)`` with
    ``A_n = i rho c B_n / h_n'(ka)`` and ``B_n = v0 (2n + 1) / 2 * I_n``, where
    ``I_n = int_{cos theta0}^{1} P_n(x) dx`` is the mode overlap with the cap.
    The area-weighted mean of the surface pressure over the cap is what the BEM
    oracle measures, so

        Z = i rho c / (1 - cos theta0) sum_n (2n + 1) / 2 I_n^2 h_n / h_n',

    returned in HornFlow's convention.  ``I_n = (P_{n-1}(c0) - P_{n+1}(c0)) / (2n + 1)``
    makes the cap's discontinuity at the rim cost only ``n ** -3/2`` per mode, so
    the sum converges as ``n ** -2`` and the terms oscillate: a single small term
    is not evidence of convergence.  The loop therefore watches a block of
    ``block`` terms and stops when the tail that block implies,
    ``|block sum| n / (2 block)``, is below ``tolerance`` of the sum; ``tail``
    reports that estimate.
    """
    x = 2.0 * math.pi * float(frequency) * float(radius) / float(c)
    if x <= 0.0:
        raise ValueError("the cap oracle needs a positive ka")
    c0 = math.cos(math.radians(float(theta0_deg)))
    if not -1.0 <= c0 < 1.0:
        raise ValueError("theta0 must be in (0, 180] degrees")
    ratios = _hankel_ratios(x)
    total = 0j
    window = 0j
    tail = 0.0
    terms = 0
    previous, current = 1.0, c0
    for n in range(int(max_terms)):
        if n == 0:
            integral = 1.0 - c0
        else:
            following = ((2.0 * n + 1.0) * c0 * current - n * previous) / (n + 1.0)
            integral = (previous - following) / (2.0 * n + 1.0)
            previous, current = current, following
        term = (2.0 * n + 1.0) / 2.0 * integral * integral * next(ratios)
        total += term
        window += term
        terms = n + 1
        if terms % int(block) == 0:
            if terms >= 2 * int(block) and abs(total) > 0.0:
                tail = abs(window) * (terms - 1.0) / (2.0 * int(block)) / abs(total)
                if tail <= float(tolerance):
                    break
            window = 0j
    else:
        raise ValueError(f"the cap series did not reach {tolerance:g} in "
                         f"{max_terms} terms")
    z = np.conjugate(1j * float(rho) * float(c) / (1.0 - c0) * total)
    return {"z": complex(z), "terms": terms, "tail": float(tail)}


def cap_impedance_series(frequency: float, *, radius: float = CAP_RADIUS,
                         theta0_deg: float = CAP_THETA0_DEG, c: float = C_AIR,
                         rho: float = RHO_AIR, tolerance: float = 1e-6,
                         max_terms: int = CAP_TERMS) -> complex:
    """The cap's radiation impedance from the Legendre series (Morse and Ingard)."""
    return cap_series(frequency, radius=radius, theta0_deg=theta0_deg, c=c, rho=rho,
                      tolerance=tolerance, max_terms=max_terms)["z"]


def cap_impedance(frequency: float, *, radius: float = CAP_RADIUS,
                  theta0_deg: float = CAP_THETA0_DEG, solve=None) -> complex:
    """The cap impedance from the BEM drive: the cap patch, the rest rigid."""
    from ..physics.solvers import bempp as adapter

    if solve is not None:
        return complex(solve(float(frequency)))
    return complex(adapter.exterior_patch_impedance(
        cap_mesh(radius, theta0_deg), frequency=float(frequency), c=C_AIR, rho=RHO_AIR,
        patch="throat"))


def cap_check(kas=CAP_KA, *, radius: float = CAP_RADIUS,
              theta0_deg: float = CAP_THETA0_DEG, solve=None) -> list:
    """|Z| and phase against the series at each ka: the replacement gate's rows."""
    rows = []
    for ka in kas:
        frequency = cap_frequency(ka, radius=radius)
        got = cap_impedance(frequency, radius=radius, theta0_deg=theta0_deg, solve=solve)
        want = cap_impedance_series(frequency, radius=radius, theta0_deg=theta0_deg)
        diff_db = 20.0 * math.log10(abs(got) / abs(want))
        phase = float(np.degrees(np.angle(got)) - np.degrees(np.angle(want)))
        rows.append({"ka": float(ka), "frequency": frequency,
                     "z_bem": abs(got), "z_analytic": abs(want),
                     "db": float(diff_db), "phase_deg": phase,
                     "within": bool(abs(diff_db) <= CAP_DB
                                    and abs(phase) <= CAP_PHASE_DEG)})
    return rows
