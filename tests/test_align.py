"""Alignment: bring a measurement to the model's distance and drive level.

Run:  python3 -m pytest tests/test_align.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow.measure.align import align                                    # noqa: E402
from hornflow.measure.rew import Measurement                               # noqa: E402


def _measurement(distance=2.0, drive=1.0, on_ground=False):
    return Measurement(
        freq_hz=np.array([50.0, 100.0, 200.0]),
        spl_db=np.array([100.0, 100.0, 100.0]),
        phase_deg=None, kind="spl", distance_m=distance, drive_vrms=drive,
        on_ground=on_ground, source_name="measurement.txt")


def test_distance_rule():
    aligned = align(_measurement(distance=2.0, drive=1.0),
                    model_distance_m=1.0, model_vrms=1.0,
                    mouth_diagonal_m=0.5)

    assert np.allclose(aligned.spl_db, 106.0206, atol=1e-3)
    assert any("6.02" in rule for rule in aligned.rules)


def test_drive_rule():
    aligned = align(_measurement(distance=1.0, drive=1.0),
                    model_distance_m=1.0, model_vrms=2.83,
                    mouth_diagonal_m=0.5)

    assert np.allclose(aligned.spl_db, 109.035, atol=1e-3)
    assert any("9.04" in rule for rule in aligned.rules)


def test_near_field_warning():
    aligned = align(_measurement(distance=1.5), model_distance_m=1.0,
                    model_vrms=1.0, mouth_diagonal_m=1.0)

    assert any("near field" in warning for warning in aligned.warnings)
    assert any("2 m" in warning for warning in aligned.warnings)


def test_rules_are_recorded():
    aligned = align(_measurement(distance=2.0, drive=1.0),
                    model_distance_m=1.0, model_vrms=2.83,
                    mouth_diagonal_m=0.5)

    assert len(aligned.rules) == 2
    assert "distance" in aligned.rules[0]
    assert "drive" in aligned.rules[1]
    assert aligned.on_ground is False


def test_align_refuses_an_impedance_measurement():
    measurement = Measurement(
        freq_hz=np.array([50.0]), spl_db=np.array([4.0]), phase_deg=None,
        kind="impedance", distance_m=None, drive_vrms=None, on_ground=None,
        source_name="z.txt")

    with pytest.raises(ValueError):
        align(measurement, model_distance_m=1.0, model_vrms=1.0,
              mouth_diagonal_m=0.5)
