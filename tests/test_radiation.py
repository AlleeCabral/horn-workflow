"""The radiation seam: Webster by default, any model injected without drift.

Run:  python3 -m pytest tests/test_radiation.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import config, response, theory                           # noqa: E402
from hornflow.physics import radiation                                  # noqa: E402

EXAMPLE = ROOT / "params" / "horn_jbl_1200b.yaml"


def _params():
    return config.load(EXAMPLE)


def test_default_path_is_bit_identical():
    """No injection means the arithmetic the baseline pinned, to the last bit."""
    params = _params()
    a = response.simulate(params)
    b = response.simulate(params, throat_impedance=None, transfer=None)
    for key in ("Zt", "Ze", "current", "velocity", "excursion", "U_mouth",
                "p_axis", "spl"):
        assert np.array_equal(getattr(a, key), getattr(b, key)), key


def test_webster_model_is_the_default_throat_impedance():
    params = _params()
    design = theory.solve_design(params.horn, params.target,
                                 c=params.simulation.c, rho=params.simulation.rho)
    f = params.simulation.frequencies()
    model = radiation.WebsterRadiation(
        design, c=params.simulation.c, rho=params.simulation.rho,
        termination=params.simulation.mouth_termination,
        segments=params.simulation.segments,
        observation_distance=params.simulation.observation_distance,
        opening=params.simulation.opening)
    assert isinstance(model, radiation.RadiationModel)
    want = theory.finite_throat_impedance(design, f, params.simulation.mouth_termination,
                                          params.simulation.segments)
    assert np.array_equal(model.throat_impedance(f), want)


def test_a_constant_radiation_model_moves_ze_as_the_two_port_says():
    """A flat throat impedance feeds the same driver network the theory does."""
    params = _params()
    sim, driver = params.simulation, params.driver
    f = sim.frequencies()
    w = 2.0 * np.pi * f
    zc = 4.0 * sim.rho * sim.c / theory.solve_design(
        params.horn, params.target, c=sim.c, rho=sim.rho).St
    got = response.simulate(params, throat_impedance=lambda ff: np.full(np.shape(ff),
                                                                       zc, dtype=complex))
    sd2 = driver.Sd ** 2
    zm = (driver.Rms + 1j * w * driver.Mms + 1.0 / (1j * w * driver.Cms)
          + (zc + response.rear_impedance(driver, f, sim.c, sim.rho)) * sd2)
    want = response.voice_coil_impedance(driver, f) + driver.Bl ** 2 / zm
    assert got.Ze == pytest.approx(want, rel=1e-12)
    plain = response.simulate(params)
    assert not np.allclose(got.Ze, plain.Ze), "the injection must actually change Ze"


def test_an_injected_transfer_scales_the_pressure():
    params = _params()
    gained = response.simulate(params, transfer=lambda ff: np.full(np.shape(ff), 2.5 + 1j))
    plain = response.simulate(params)
    assert gained.p_axis == pytest.approx((2.5 + 1j) * plain.U_mouth, rel=1e-12)


def test_the_webster_model_answers_at_any_point():
    params = _params()
    design = theory.solve_design(params.horn, params.target,
                                 c=params.simulation.c, rho=params.simulation.rho)
    f = params.simulation.frequencies()
    model = radiation.WebsterRadiation(design, c=params.simulation.c,
                                       rho=params.simulation.rho,
                                       observation_distance=1.0, opening=2.0)
    points = np.array([[0.0, 0.0, design.length + 1.0], [0.0, 0.0, design.length + 2.0]])
    pressure = model.pressure_per_volume_velocity(f, points)
    assert pressure.shape == (len(f), 2)
    ratio = np.abs(pressure[:, 0] / pressure[:, 1])
    assert ratio == pytest.approx(np.full(len(f), 2.0), rel=1e-12)


def test_each_halving_of_the_opening_adds_six_db():
    """The solid angle sets the pressure: half space -> quarter -> eighth, 6.02 dB each."""
    params = _params()
    design = theory.solve_design(params.horn, params.target,
                                 c=params.simulation.c, rho=params.simulation.rho)
    f = params.simulation.frequencies()
    level = {}
    for opening in (2.0, 1.0, 0.5):
        model = radiation.WebsterRadiation(design, c=params.simulation.c,
                                           rho=params.simulation.rho,
                                           opening=opening)
        pressure = np.abs(model.pressure_per_volume_velocity(f))
        level[opening] = 20.0 * np.log10(pressure)
    step = 20.0 * np.log10(2.0)                    # 6.02 dB
    assert level[1.0] - level[2.0] == pytest.approx(np.full(len(f), step), abs=1e-9)
    assert level[0.5] - level[1.0] == pytest.approx(np.full(len(f), step), abs=1e-9)

