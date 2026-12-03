"""The cap oracle: a vibrating cap on a rigid sphere (HORN-155, ADR-0018).

A closed BEM body cannot contain Rayleigh's infinite baffle, but it can contain a
sphere exactly.  The replacement gate oracle is therefore the spherical cap of
Morse and Ingard 7.2: a rigid sphere of radius ``a`` driven with radial velocity
``v0`` on the cap and held still everywhere else.  The reference is the Legendre
series, read as the area-weighted mean surface pressure over the cap divided by
``v0``.

Run:  python3 -m pytest tests/test_cap_oracle.py -q
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import bem_validate as bv                                    # noqa: E402


def test_cap_series_converges():
    """The series settles to 1e-6 relative at every oracle ka and a few caps."""
    for theta0 in (30.0, 90.0, 180.0):
        for ka in bv.CAP_KA:
            frequency = ka * bv.C_AIR / (2.0 * math.pi * bv.CAP_RADIUS)
            out = bv.cap_series(frequency, radius=bv.CAP_RADIUS, theta0_deg=theta0)
            assert out["tail"] <= 1e-6, (ka, theta0, out["tail"])
            assert 0 < out["terms"] < bv.CAP_TERMS, (ka, theta0, out["terms"])
            assert math.isfinite(out["z"].real) and math.isfinite(out["z"].imag)

    # The slowest case (largest ka, smallest cap) is compared with a run whose own
    # tail is two decades smaller, so 1e-6 means the series and not the guard.
    frequency = bv.cap_frequency(bv.CAP_KA[-1])
    loose = bv.cap_impedance_series(frequency, tolerance=1e-6)
    tight = bv.cap_impedance_series(frequency, tolerance=1e-8)
    assert abs(tight) > 0.0
    assert abs(loose - tight) <= 1e-6 * abs(tight)


def test_cap_at_theta0_180_is_the_pulsating_sphere():
    """A cap that covers the whole sphere is the pulsating sphere, both ways.

    The series must collapse to ``i rho c h0/h0'`` (the n = 0 term alone), and the
    BEM drive code must put the same normal velocity on every face a pulsating
    sphere would: with every element in the cap, the patch drive is the uniform
    drive.  The solve itself is measured by the `piston-cap` case, not here.
    """
    for frequency in (60.0, 200.0):
        series = bv.cap_impedance_series(
            frequency, radius=bv.SPHERE_RADIUS, theta0_deg=180.0)
        analytic = bv.pulsating_sphere_impedance(frequency, radius=bv.SPHERE_RADIUS)
        assert series == pytest.approx(analytic, rel=1e-9)

    from hornflow.physics.solvers import bempp as adapter

    mesh = bv.cap_mesh(radius=bv.SPHERE_RADIUS, theta0_deg=180.0)
    _ids, area = adapter._throat_patch(mesh, "throat")
    assert area == pytest.approx(4.0 * math.pi * bv.SPHERE_RADIUS ** 2, rel=0.01)
    drive = adapter._exterior_drive(mesh, 91.0, bv.RHO_AIR, 1.0 * area, "throat")
    uniform = 1j * 2.0 * math.pi * 91.0 * bv.RHO_AIR
    assert drive == pytest.approx(np.full(len(mesh.tris), uniform))


def test_cap_elements_are_tagged():
    """Every face is on the cap or on the rigid rest, and the cap area is a cap."""
    mesh = bv.cap_mesh(radius=bv.SPHERE_RADIUS, theta0_deg=30.0)
    cap, wall = mesh.tag_of("throat"), mesh.tag_of("wall")
    limit = math.cos(math.radians(30.0))
    nodes = np.asarray(mesh.nodes, dtype=float)
    counts = {cap: 0, wall: 0}
    area = 0.0
    for n0, n1, n2, tag in mesh.tris:
        counts[tag] = counts.get(tag, 0) + 1
        centroid = nodes[[n0, n1, n2]].mean(axis=0)
        angle = centroid[2] / float(np.linalg.norm(centroid))
        if tag == cap:
            assert angle >= limit - 1e-9
            area += 0.5 * float(np.linalg.norm(
                np.cross(nodes[n1] - nodes[n0], nodes[n2] - nodes[n0])))
        else:
            assert angle < limit
    assert counts[cap] > 0 and counts[wall] > 0
    want = 2.0 * math.pi * bv.SPHERE_RADIUS ** 2 * (1.0 - limit)
    assert area == pytest.approx(want, rel=0.10)


def test_the_cap_check_reads_the_piston_band():
    """2 dB and 10 degrees per ka row, the band the owner kept for the replacement."""
    rows = bv.cap_check(
        bv.CAP_KA, solve=lambda frequency: bv.cap_impedance_series(frequency))
    assert [row["within"] for row in rows] == [True, True, True, True]
    for row in rows:
        assert row["db"] == pytest.approx(0.0, abs=1e-9)
        assert row["phase_deg"] == pytest.approx(0.0, abs=1e-9)

    off = bv.cap_check(bv.CAP_KA,
                       solve=lambda frequency: bv.cap_impedance_series(frequency) * 1.3)
    assert [row["within"] for row in off] == [False, False, False, False]
    assert abs(off[0]["db"]) > bv.CAP_DB
