"""The 3.8 signal case: the 3-D answer carries the signal's delay, not a sweep's zero phase.

No solve runs here.  The points are the 1-D pressure at the mic plus a known delay and a
known level, which is exactly what the case's judge reads, and the collect path is driven
with those files the way a run's matrix writes them.

Run:  python3 -m pytest tests/test_bem_signal.py -q
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "events"))

import bem_job                                                           # noqa: E402

SHA = "c0ffee00" + "a" * 32
CASE = "signal-3.8"


def _one_d(frequency: float) -> complex:
    """The 1-D pressure at the mic per unit throat volume velocity, with its phase."""
    from hornflow import bem_validate as bv

    return complex(bv.one_dimensional_pressure([float(frequency)])[0])


def _points(*, delay_ms: float = 0.0, level_db: float = 3.0) -> list:
    """The 1-D answer per frequency, delayed by ``delay_ms`` and lifted by ``level_db``."""
    points = []
    for frequency in bem_job.case_frequencies(CASE):
        one_d = _one_d(frequency)
        p = (one_d * 10.0 ** (level_db / 20.0)
             * np.exp(-2j * np.pi * frequency * delay_ms * 1e-3))
        points.append({"case": CASE, "frequency": frequency,
                       "p_re": float(p.real), "p_im": float(p.imag),
                       "pq_1d_re": float(one_d.real), "pq_1d_im": float(one_d.imag),
                       "elements": 5152, "seconds": 1.0, "measured_sha": SHA,
                       "unknowns": 2580, "method": "dense LU"})
    return points


def _judge(**kw):
    """The case's judge, the way collect calls it."""
    return bem_job.JUDGE[CASE](CASE, _points(**kw))


def test_the_signal_case_is_the_band_and_the_registry_answers_for_it():
    assert bem_job.case_frequencies(CASE) == bem_job.case_frequencies("model-check")
    assert CASE in bem_job.CASES and CASE in bem_job.JUDGE and CASE in bem_job.POINT_TABLE
    assert CASE not in bem_job.RECORD_CASES


def test_a_delay_inside_half_a_millisecond_passes():
    verdict, result, rows = _judge(delay_ms=0.3)

    assert verdict == "pass"
    assert result["worst_delay_ms"] == pytest.approx(0.3, abs=1e-6)
    assert result["worst_level_db"] == pytest.approx(3.0, abs=1e-6)
    assert result["band_ms"] == 0.5
    assert result["limit_db"] == 3.0
    assert result["failing_frequencies"] == []
    assert result["reason"] is None
    assert len(rows) == 24


def test_a_delay_over_half_a_millisecond_fails_and_names_every_frequency():
    verdict, result, _rows = _judge(delay_ms=2.0)

    assert verdict == "fail"
    assert result["worst_delay_ms"] == pytest.approx(2.0, abs=1e-6)
    assert len(result["failing_frequencies"]) == 24


def test_a_delay_of_six_tenths_of_a_millisecond_fails():
    verdict, result, _rows = _judge(delay_ms=0.6)

    assert verdict == "fail"
    assert result["worst_delay_ms"] == pytest.approx(0.6, abs=1e-6)
    assert len(result["failing_frequencies"]) == 24


def test_a_level_of_three_tenths_of_a_decibel_passes():
    """D1's model check: within 3 dB is consistent, and nothing says too close."""
    verdict, result, _rows = _judge(delay_ms=0.0, level_db=0.3)

    assert verdict == "pass"
    assert result["worst_level_db"] == pytest.approx(0.3, abs=1e-6)
    assert result["identical"] is False
    assert result["failing_frequencies"] == []


def test_a_level_of_four_decibels_fails():
    verdict, result, _rows = _judge(delay_ms=0.0, level_db=4.0)

    assert verdict == "fail"
    assert result["worst_level_db"] == pytest.approx(4.0, abs=1e-6)
    assert len(result["failing_frequencies"]) == 24


def test_an_adapter_that_copies_the_one_d_answer_fails_with_its_own_reason():
    """Every point identical is a miswired adapter, not a measurement."""
    verdict, result, _rows = _judge(delay_ms=0.0, level_db=0.0)

    assert verdict == "fail"
    assert result["identical"] is True
    assert "miswired" in result["reason"]
    assert result["failing_frequencies"] == [pytest.approx(f, abs=1e-9)
                                             for f in bem_job.case_frequencies(CASE)]


def test_the_result_carries_the_one_d_delays_min_median_max():
    """The figures a document quotes come from the result, not from a hand sum."""
    _verdict, result, _rows = _judge(delay_ms=0.3)

    delays = result["delay_1d_ms"]
    assert delays["min"] == pytest.approx(6.159, abs=5e-3)
    assert delays["median"] == pytest.approx(7.942, abs=5e-3)
    assert delays["max"] == pytest.approx(15.201, abs=5e-3)
    assert delays["min"] < delays["median"] < delays["max"]
    assert delays["max_frequency"] == pytest.approx(82.14, abs=0.05)


def test_the_modelled_delay_is_the_path_and_the_mouth_told_apart():
    from bem_cases.common import _jbl_params

    _verdict, result, _rows = _judge(delay_ms=0.3)

    delay = result["delay_ms"]
    c = float(_jbl_params().simulation.c)
    assert delay["path_ms"] > 0.0
    assert delay["mouth_ms"] == pytest.approx(delay["observation_m"] / c * 1e3, abs=1e-3)
    # Rounded parts against a rounded sum: two decimals of slack is the rounding.
    assert delay["total_ms"] == pytest.approx(delay["path_ms"] + delay["mouth_ms"],
                                              abs=2e-3)


def test_the_group_delay_helper_reads_a_series_and_a_numpy_array():
    from hornflow.app.curves import group_delay_ms

    delay_ms = 2.5
    f = np.array([60.0, 100.0, 140.0, 200.0])
    p = np.exp(-2j * np.pi * f * delay_ms * 1e-3)
    assert group_delay_ms(f, p) == pytest.approx([delay_ms] * 4, abs=1e-9)
    assert group_delay_ms([], []) == []


def test_the_point_writes_the_pair_the_judge_reads():
    """The one seam a case owns: what its point stores is what its judge reads."""
    from bem_cases import signal

    class Adapter:
        """The one call a point makes: one solve, one impedance, one pressure."""

        def exterior_response(self, mesh, *, frequency, c, rho, points, **_kw):
            return complex(3.0e5, 0.0), np.array([complex(3.0e2, -7.5e1)])

    record = signal.point(CASE, 60.0, Adapter())
    one_d = _one_d(60.0)

    assert record["z"] == complex(3.0e5, 0.0)
    assert record["p"] == complex(3.0e2, -7.5e1)
    assert record["elements"] > 0
    assert record["extra"]["pq_1d_re"] == pytest.approx(one_d.real)
    assert record["extra"]["pq_1d_im"] == pytest.approx(one_d.imag)
    # The file the solve job uploads is this record plus the job's own provenance.
    assert json.dumps(record, default=str)


def test_collect_judges_the_signal_case_from_the_point_files(tmp_path):
    for point in _points(delay_ms=0.3):
        target = tmp_path / CASE / f"{point['frequency']:.3f}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(point), encoding="utf-8")

    assert bem_job.main("collect", tmp_path, case=CASE, env={}) == 0

    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["verdict"] == "pass"
    assert summary["points"] == 24
    assert summary["result"]["worst_delay_ms"] == pytest.approx(0.3, abs=1e-6)
