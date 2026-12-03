"""What a smaller mouth costs, on a copy of the brief (D14, Task 3).

Run:  python3 -m pytest tests/test_portable_mouth_size.py -q
"""

from __future__ import annotations

import copy
import dataclasses
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import config                                                   # noqa: E402
from hornflow.manufacturing.portable import mouth_size                         # noqa: E402

PARAMS = config.load(ROOT / "params" / "horn_jbl_1200b.yaml")


def test_brief_row_has_zero_delta():
    options = mouth_size.mouth_options(PARAMS)

    assert [option.area_m2 for option in options] == pytest.approx([1.6, 1.2, 0.9])
    brief = next(option for option in options if option.area_m2 == pytest.approx(1.6))
    assert brief.delta_db_vs_brief == pytest.approx(0.0)


def test_flare_falls_when_the_mouth_shrinks():
    """Same length and throat: m = ln(Sm/St)/L, so a smaller mouth lowers fc.

    The plan expected the flare to rise.  For the brief's exponential profile the
    geometry says the opposite, and the spec asks for the cost, not a sign.
    """
    options = mouth_size.mouth_options(PARAMS)

    assert options[0].flare_fc_hz > options[1].flare_fc_hz > options[2].flare_fc_hz


def test_smaller_mouth_raises_low_bass_in_the_1d_model():
    """The lower flare loads the driver more, so the 1-D mean at 60-70 Hz rises.

    A smaller mouth radiates less well, but at the same 2.83 V the 1-D model puts
    the level about 1 dB higher; the mouth's size reaches the result through its
    impedance, not as a simple loss.  The table reports what the model says.
    """
    options = mouth_size.mouth_options(PARAMS)

    assert options[2].mean_db_60_70 > options[0].mean_db_60_70


def test_ripple_is_read_from_the_full_curve():
    frequencies = np.array([60.0, 65.0, 70.0, 80.0, 100.0, 150.0, 200.0])
    spl = np.array([100.0, 100.0, 80.0, 100.0, 100.0, 100.0, 100.0])

    assert mouth_size.ripple_db(frequencies, spl) == pytest.approx(20.0)


def test_ground_and_free_rows_both_present():
    options = mouth_size.mouth_options(PARAMS)

    for option in options:
        assert option.spl_db and option.ground_spl_db
        assert option.ripple_db_60_200 >= 0.0
        assert option.ground_ripple_db_60_200 >= 0.0
        assert option.mean_db_60_200 != pytest.approx(option.ground_mean_db_60_200)


def test_auto_length_is_taken_from_the_master():
    auto = dataclasses.replace(PARAMS, horn=dataclasses.replace(
        PARAMS.horn, length=None))

    options = mouth_size.mouth_options(auto, length_m=PARAMS.horn.length)

    assert options[0].flare_fc_hz == pytest.approx(62.0, abs=0.1)


def test_brief_is_not_changed():
    before = (PARAMS.target.fc, PARAMS.horn.mouth_area, copy.deepcopy(PARAMS.raw))

    mouth_size.mouth_options(PARAMS)

    assert PARAMS.target.fc == before[0]
    assert PARAMS.horn.mouth_area == before[1]
    assert PARAMS.raw == before[2]


def test_values_in_86_to_118_hz_carry_the_1d_note():
    options = mouth_size.mouth_options(PARAMS)

    for option in options:
        assert option.evidence == "ONE_D_SIMULATION"
        assert "86 to 118 Hz" in option.note
