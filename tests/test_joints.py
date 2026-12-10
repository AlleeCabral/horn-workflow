"""Joints of the skeleton build: pressure, allowed gap, gasket (HORN-163).

Run:  python3 -m pytest tests/test_joints.py -q
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import config, response, theory                                  # noqa: E402
from hornflow.manufacturing import joints                                       # noqa: E402

BRIEF = ROOT / "params" / "horn_jbl_1200b.yaml"


@pytest.fixture(scope="module")
def run():
    params = config.load(BRIEF)
    return params, response.simulate(params)


def test_the_field_at_the_throat_is_the_throat_load(run):
    params, result = run
    f, p, u, _ = joints.field_at(params, 0.0, result)
    assert np.allclose(p / u, result.Zt, rtol=1e-12)


def test_the_field_at_the_mouth_meets_the_mouth_load(run):
    params, result = run
    design = result.design
    f, p, u, _ = joints.field_at(params, design.length, result)
    zm = theory.mouth_impedance(params.simulation.mouth_termination, design.rm, f,
                                design.c, design.rho)
    assert np.allclose(p / u, zm, rtol=1e-9)


def test_the_field_is_quoted_at_the_d2_level(run):
    params, result = run
    _, _, _, drive = joints.field_at(params, 0.0, result)
    assert drive.startswith(f"{params.simulation.gate_voltage:.1f} V rms")


def test_the_pressure_falls_from_the_throat_to_the_mouth(run):
    params, result = run
    xs = np.linspace(0.0, result.design.length, 5)
    ranked = joints.rank_joints(params, xs, result=result)
    assert [r.x_m for r in ranked] == pytest.approx(list(xs))
    assert ranked[0].peak_pa > 3.0 * ranked[-1].peak_pa
    assert 140.0 < ranked[0].level_db < 160.0


def test_a_joint_off_the_horn_is_refused(run):
    params, result = run
    with pytest.raises(ValueError):
        joints.field_at(params, result.design.length + 0.1, result)


def test_the_slit_leak_is_viscous_when_thin_and_an_orifice_when_wide():
    p, length, depth = 500.0, 1.0, 0.02
    thin = joints.leak_flow(p, 1e-5, length, depth)
    assert thin == pytest.approx(p * 1e-15 * length / (12 * joints.AIR_VISCOSITY * depth))
    wide = joints.leak_flow(p, 2e-3, length, depth)
    assert wide == pytest.approx(joints.ORIFICE_CD * 2e-3 * length * math.sqrt(2 * p / 1.205))


def test_the_allowed_gap_meets_the_leak_limit_exactly():
    z = np.array([2e5, 5e5 + 1e5j])
    gap = joints.allowed_gap_m(z, 0.8, 0.02)
    ratio = gap ** 3 * 0.8 * abs(z[1]) / (12 * joints.AIR_VISCOSITY * 0.02)
    assert ratio == pytest.approx(joints.LEAK_LIMIT)


def test_the_allowed_gap_does_not_depend_on_the_drive(run):
    params, result = run
    a = joints.joint_report(params, 0.3, perimeter_m=1.0, result=result)
    louder = config.load(BRIEF, {"simulation": {"amp_max_vrms": 12.0}})
    b = joints.joint_report(louder, 0.3, perimeter_m=1.0, result=result)
    assert b.peak_pa == pytest.approx(a.peak_pa / 2.0, rel=0.02)
    assert b.allowed_gap_mm == pytest.approx(a.allowed_gap_mm)


@pytest.mark.parametrize("flatness, cord", [(0.3, 3.0), (0.5, 4.0), (1.0, 8.0)])
def test_the_gasket_cord_covers_the_flatness(flatness, cord):
    g = joints.pick_gasket(flatness)
    assert g.cord_mm == cord
    assert g.travel_mm >= flatness
    assert g.groove_depth_mm < g.cord_mm < g.groove_width_mm


def test_no_cord_for_a_warped_part():
    with pytest.raises(ValueError, match="flatten"):
        joints.pick_gasket(3.0)


def test_the_latch_load_is_the_peak_pressure_on_one_tile(run):
    params, result = run
    r = joints.joint_report(params, 0.0, perimeter_m=1.0, tile_area_m2=0.2,
                            latches_per_tile=10, result=result)
    assert r.latch_load_n == pytest.approx(r.peak_pa * 0.2 / 10, abs=0.1)
