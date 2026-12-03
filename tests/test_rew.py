"""The REW text reader: units, separators, decimal commas and required context.

Run:  python3 -m pytest tests/test_rew.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow.measure import rew                                             # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures" / "measure"


def test_reads_a_rew_spl_export():
    measurement = rew.read_rew_txt(
        FIXTURES / "rew_spl.txt", distance_m=2.0, drive_vrms=2.83, on_ground=True)

    assert measurement.kind == "spl"
    assert measurement.distance_m == 2.0
    assert measurement.drive_vrms == 2.83
    assert measurement.on_ground is True
    assert measurement.source_name == "rew_spl.txt"
    assert np.allclose(measurement.freq_hz, [20.0, 50.0, 100.0])
    assert np.allclose(measurement.spl_db, [85.0, 95.0, 105.0])
    assert np.allclose(measurement.phase_deg, [-12.0, -5.0, 0.0])


def test_reads_a_decimal_comma_file():
    measurement = rew.read_rew_txt(
        FIXTURES / "rew_decimal_comma.txt", distance_m=1.0, drive_vrms=1.0,
        on_ground=False)

    assert measurement.kind == "spl"
    assert np.allclose(measurement.freq_hz, [20.0, 50.0, 100.0])
    assert np.allclose(measurement.spl_db, [85.1, 95.1, 105.1])


def test_reads_an_impedance_export():
    measurement = rew.read_rew_txt(FIXTURES / "rew_impedance.txt")

    assert measurement.kind == "impedance"
    assert measurement.distance_m is None
    assert measurement.drive_vrms is None
    assert measurement.on_ground is None
    assert np.allclose(measurement.freq_hz, [20.0, 50.0, 100.0])
    assert np.allclose(measurement.spl_db, [3.2, 4.1, 5.0])


def test_refuses_a_file_without_units():
    with pytest.raises(ValueError) as info:
        rew.read_rew_txt(FIXTURES / "rew_no_units.txt", distance_m=1.0,
                         drive_vrms=1.0, on_ground=True)

    message = str(info.value)
    assert "line 2" in message
    assert "unit" in message


def test_refuses_a_missing_distance():
    with pytest.raises(ValueError) as info:
        rew.read_rew_txt(FIXTURES / "rew_spl.txt", drive_vrms=2.83,
                         on_ground=True)

    assert "distance_m" in str(info.value)
