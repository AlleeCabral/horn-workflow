"""Joint step acoustics: an area step at each frame, against the smooth horn (HORN-165).

Run:  python3 -m pytest tests/test_steps.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import config, response, theory                                  # noqa: E402
from hornflow.manufacturing import steps as st                                  # noqa: E402

JOINTS = (0.375, 0.75, 1.125)


@pytest.fixture(scope="module")
def run():
    params = config.load(ROOT / "params" / "horn_jbl_1200b.yaml")
    return params, response.simulate(params)


def test_no_step_is_the_smooth_horn(run):
    params, result = run
    d = result.design
    A, B, C, D = st.stepped_abcd(d, result.f, [], params.simulation.segments)
    ref = theory.horn_abcd(d, result.f, params.simulation.segments)
    for mine, theirs in zip((A, B, C, D), ref):
        assert np.allclose(mine, theirs, rtol=1e-10, atol=1e-14)
    assert st.step_effect(params, [], result).worst_db == 0.0


def test_a_zero_lip_changes_nothing(run):
    params, result = run
    e = st.step_effect(params, [st.Step(x, 0.03, 0.0) for x in JOINTS], result)
    assert e.worst_db < 1e-6


def test_a_larger_lip_changes_more(run):
    params, result = run
    worst = [st.step_effect(params, [st.Step(x, 0.03, lip) for x in JOINTS], result).worst_db
             for lip in (1.0, 5.0, 10.0)]
    assert worst[0] < worst[1] < worst[2]


def test_a_longer_step_changes_more(run):
    params, result = run
    short = st.step_effect(params, [st.Step(0.75, 0.03, 5.0)], result).worst_db
    long = st.step_effect(params, [st.Step(0.75, 0.30, 5.0)], result).worst_db
    assert long > short


def test_frame_steps_are_small_in_the_passband(run):
    # 10 mm lips at three 30 mm frames: under 0.1 dB, so the joint's job is to seal
    params, result = run
    e = st.step_effect(params, [st.Step(x, 0.03, 10.0) for x in JOINTS], result)
    assert e.label == "ONE_D_SIMULATION"
    assert 0.0 < e.worst_db < 0.1
    assert params.target.f_low <= e.worst_hz <= params.target.f_high


def test_the_allowed_lip_is_found_against_the_limit(run):
    params, result = run
    lip = st.allowed_lip_mm(params, JOINTS, limit_db=0.02, result=result)
    assert 0.5 <= lip < 20.0
    worst = st.step_effect(params, [st.Step(x, 0.03, lip) for x in JOINTS], result).worst_db
    assert worst <= 0.02


def test_a_step_off_the_horn_or_closing_the_duct_is_refused(run):
    params, result = run
    with pytest.raises(ValueError, match="on the horn"):
        st.step_effect(params, [st.Step(result.design.length, 0.03, 1.0)], result)
    with pytest.raises(ValueError, match="closes the duct"):
        st.step_effect(params, [st.Step(0.1, 0.03, 200.0)], result)
