"""Measured against modelled: deviation, third-octave rows and the diary entry.

Run:  python3 -m pytest tests/test_compare.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow.app import diary                                              # noqa: E402
from hornflow.domain.state import DesignState                              # noqa: E402
from hornflow.io.state_store import save_state                             # noqa: E402
from hornflow.measure.align import Aligned                                 # noqa: E402
from hornflow.measure.compare import compare, store_comparison             # noqa: E402

FREQUENCIES = np.array([50.0, 63.0, 80.0, 100.0, 125.0, 160.0, 200.0, 250.0])


def _aligned(spl, *, on_ground=False):
    return Aligned(
        freq_hz=FREQUENCIES.copy(), spl_db=np.asarray(spl, dtype=float),
        rules=["distance 2 m to 1 m: +6.02 dB"],
        warnings=["near field: level and shape are not comparable below 2 m"],
        on_ground=on_ground, source_name="measurement.txt",
        distance_m=1.0, drive_vrms=2.83)


def _curves(spl):
    return {"f_hz": FREQUENCIES.copy(), "spl_db": np.asarray(spl, dtype=float)}


def test_identical_curves_give_zero_deviation():
    aligned = _aligned(np.full(len(FREQUENCIES), 100.0))
    model = {"free": _curves(np.full(len(FREQUENCIES), 100.0)),
             "ground": _curves(np.full(len(FREQUENCIES), 106.0))}

    comparison = compare(aligned, model)

    assert np.allclose(comparison.deviation_db, 0.0, atol=1e-9)
    assert comparison.worst_db == pytest.approx(0.0)
    assert comparison.label == "MEASURED"
    assert all(row["mean_db"] == pytest.approx(0.0)
               for row in comparison.third_octave)
    assert len(comparison.third_octave) == 8


def test_ground_measurement_uses_the_ground_model():
    aligned = _aligned(np.full(len(FREQUENCIES), 106.0), on_ground=True)
    model = {"free": _curves(np.full(len(FREQUENCIES), 100.0)),
             "ground": _curves(np.full(len(FREQUENCIES), 106.0))}

    comparison = compare(aligned, model)

    assert np.allclose(comparison.deviation_db, 0.0, atol=1e-9)


def test_three_d_rows_carry_the_badge():
    aligned = _aligned(np.full(len(FREQUENCIES), 100.0))
    model = {"free": _curves(np.full(len(FREQUENCIES), 100.0)),
             "ground": _curves(np.full(len(FREQUENCIES), 106.0)),
             "three_d": {**_curves(np.full(len(FREQUENCIES), 100.0)),
                         "badge": "3-D BEM, not validated"}}

    comparison = compare(aligned, model)

    assert comparison.three_d is not None
    assert comparison.three_d["badge"] == "3-D BEM, not validated"
    assert all(row["badge"] == "3-D BEM, not validated"
               for row in comparison.three_d["rows"])


def test_comparison_is_stored_in_the_diary(tmp_path):
    run_dir = tmp_path / "run_20261204T000000+0000_test"
    run_dir.mkdir()
    save_state(DesignState(), run_dir / "state.json")
    aligned = _aligned(np.full(len(FREQUENCIES), 100.0))
    comparison = compare(aligned, {"free": _curves(np.full(len(FREQUENCIES), 100.0)),
                                   "ground": _curves(np.full(len(FREQUENCIES), 106.0))})

    entry = store_comparison(run_dir, comparison)

    rows = diary.measurements(run_dir)
    assert rows == [entry]
    assert rows[0]["source_name"] == "measurement.txt"
    assert rows[0]["rules"] == aligned.rules
    assert rows[0]["warnings"] == aligned.warnings
    assert rows[0]["label"] == "MEASURED"
