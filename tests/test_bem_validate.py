"""The 3.6 harness: the ratio, the decibels, and the two tables.

The solver is injected, so the arithmetic is tested without bempp; the numbers in
the ADR come from the same functions with the real solver.

Run:  python3 -m pytest tests/test_bem_validate.py -q
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import bem_validate                                           # noqa: E402


def test_the_ratio_is_the_magnitudes_and_the_decibels_are_twenty_log10():
    assert bem_validate.ratio(3.0 + 4.0j, 1.0 + 0.0j) == pytest.approx(5.0)
    assert bem_validate.decibels(10.0) == pytest.approx(20.0)
    with pytest.raises(ValueError):
        bem_validate.decibels(0.0)


def test_convergence_reports_elements_seconds_and_the_ratio_per_level():
    calls = []

    def measure(frequency, sides, wall):
        calls.append((frequency, sides, wall))
        return 100 * sides, 0.5 * sides, 2.0 + 0.0j

    rows = bem_validate.convergence(60.0, [4, 8, 16], measure=measure,
                                    reference=1.0 + 0.0j)

    assert [row["elements"] for row in rows] == [400, 800, 1600]
    assert [row["seconds"] for row in rows] == [2.0, 4.0, 8.0]
    assert [row["ratio"] for row in rows] == [2.0, 2.0, 2.0]
    assert calls[0] == (60.0, 4, 80.0)


def test_the_verdict_reads_the_best_row_against_d1():
    assert "inside the" in bem_validate.verdict([{"db": 3.0}, {"db": 1.5}])
    assert "outside the" in bem_validate.verdict([{"db": 3.0}, {"db": 2.4}])


def test_the_reference_curve_is_the_akabak_export():
    freq, spl = bem_validate.reference("Rad1_23Sept26", "Mic1")

    assert len(freq) == 24
    assert freq[0] == pytest.approx(60.0)
    assert spl[0] == pytest.approx(87.73, abs=0.01)


def test_the_solver_check_puts_the_three_channels_on_the_akabak_grid():
    def measure(frequency):
        return 5104, 1.0, 5000.0 + 0.0j, 2.0e-6 + 0.0j      # |Z| and 1 Pa per m3/s

    def finish(z_throat, p_per_volume_velocity):
        return {"spl_db": np.full(len(z_throat), 87.0),
                "excursion": np.full(len(z_throat), 0.0007)}

    result = bem_validate.solver_check(measure=measure, finish=finish)

    assert len(result["rows"]["z_db"]) == 24
    assert set(result["rows"]) == {"z_db", "spl_db", "excursion_db"}
    assert set(result["worst"]) == {"z_db", "spl_db", "excursion_db"}
    assert set(result["controls"]) == set(bem_validate.CONTROLS)


def test_the_solver_check_passes_at_two_decibels_and_fails_beyond_it():
    inside = {"z_db": 1.2, "spl_db": -1.8, "excursion_db": 0.4}
    outside = {"z_db": 1.2, "spl_db": 2.4, "excursion_db": 0.4}

    assert bem_validate.solver_verdict(inside)["passed"]
    assert not bem_validate.solver_verdict(outside)["passed"]


def test_a_wrong_reference_must_fail_the_negative_controls():
    worst = {"z_db": 0.0, "spl_db": 36.9, "excursion_db": 36.9}
    control = bem_validate.control_verdict("Jbl1200B_horn_19Sept26", worst)

    assert control["failed"]                      # the check must reject it
    assert not bem_validate.control_verdict(
        "Jbl1200B_horn_19Sept26", {"spl_db": 0.3, "excursion_db": 0.2})["failed"]


def test_the_pipe_resonances_carry_the_open_end_correction():
    first, second, third = bem_validate.pipe_resonances(count=3)

    radius = math.sqrt(bem_validate.PIPE_AREA / math.pi)
    effective = bem_validate.PIPE_LENGTH + 0.6 * radius

    assert first == pytest.approx(343.0 / (4.0 * effective))
    assert second == pytest.approx(3.0 * first)
    assert third == pytest.approx(5.0 * first)
    assert first == pytest.approx(54.4, abs=0.2)


def test_the_uniform_pipe_peak_is_within_three_percent():
    """The oracle: a plain closed-open tube must resonate where the analytic says.

    Three solves around the peak on the coarse mesh.  The reference is the
    finite-lip (Dalmont) prediction, 53.96 Hz, and the band is 3 percent; on the
    welded-membrane body the peak sat at 55.86 Hz, above the band (ADR-0018).
    """
    expected = bem_validate.pipe_oracle(levels=())["expected_hz"]

    result = bem_validate.pipe_peak(54.5, 55.5, 0.5, k=3, stations=16)

    assert abs(result["peak"] - expected) <= 0.03 * expected, result


def test_the_pipe_oracle_reports_each_level_against_the_finite_lip_prediction(monkeypatch):
    """20 x 32 and 32 x 64, each with its own peak, error and verdict."""
    calls = []

    def fake_peak(start, stop, step, *, k=3, stations=16, solve=None, mesh=None):
        calls.append((start, stop, step, k, stations))
        return {"peak": 53.96 * (1.0 + 0.002 * len(calls)), "at_grid": 53.96,
                "magnitude": 1.0, "points": [], "elements": 100 * k,
                "sides_per_ring": 4 * k, "stations": stations}

    monkeypatch.setattr(bem_validate, "pipe_peak", fake_peak)

    result = bem_validate.pipe_oracle()

    assert result["expected_hz"] == pytest.approx(53.96, abs=0.02)
    assert [(row["sides_per_ring"], row["stations"]) for row in result["levels"]] == \
        [(20, 32), (32, 64)]
    assert all(row["within"] for row in result["levels"]), result
    assert result["pass"] is True
    assert [call[3:] for call in calls] == [(5, 32), (8, 64)]


def test_the_mic_point_is_the_akabak_point():
    """Rad1_23Sept26 puts Mic1 at (0, 0, 2.499 m); the mouth end is at 1.499 m."""
    point = bem_validate._mic_point()

    assert point[0] == pytest.approx(0.0, abs=1e-9)
    assert point[1] == pytest.approx(0.0, abs=1e-9)
    assert point[2] == pytest.approx(2.499, abs=1e-3)


def test_the_pipe_length_ignores_the_driven_cap_behind_the_throat():
    """The bore is measured from the driven face, not from the cap's back."""
    body = bem_validate.pipe_mesh(k=2, stations=4)
    cavity = bem_validate.pipe_cavity_mesh(k=2, stations=4)

    assert bem_validate.pipe_length_from_mesh(body) == pytest.approx(1.499, abs=1e-3)
    assert bem_validate.pipe_length_from_mesh(cavity) == pytest.approx(1.499, abs=1e-6)


def test_stage_a_is_the_two_driver_free_channels():
    def measure(frequency):
        return 5104, 1.0, 5000.0 + 0.0j, 51.6 + 0.0j

    result = bem_validate.stage_a([60.0], measure=measure)
    row = result["rows"][0]

    # AKABAK at 60 Hz: |RadImp1| = 5157 and p/q = 20 uPa * 10^(87.73/20) * sqrt(2) / 0.0133
    assert row["z_ref"] == pytest.approx(5157.4, rel=1e-3)
    assert row["pq_ref"] == pytest.approx(51.6, rel=2e-2)
    assert row["z_db"] == pytest.approx(20.0 * math.log10(5000.0 / 5157.4), abs=1e-3)
    assert set(result["worst"]) == {"z_db", "pq_db"}


def test_the_excursion_channel_converts_rms_to_akabak_peak():
    freq = np.array([60.0])
    data = {"z": np.array([5000.0 + 0.0j]), "spl_db": np.array([87.73]),
            "excursion": np.array([0.000669 / math.sqrt(2.0)])}

    rows = bem_validate.channels(freq, data, bem_validate.REFERENCE)

    assert rows["excursion_db"][0][1] == pytest.approx(0.0, abs=0.02)


def test_wall_sensitivity_reports_both_differences():
    def pair(frequency, sides, wall):
        return 100, 0.0, complex(wall, 0.0), 1.0 + 0.0j   # |Z| follows the wall

    rows = bem_validate.wall_sensitivity([60.0], pair=pair)

    assert rows[0]["frequency"] == 60.0
    assert rows[0]["impedance_db"] == pytest.approx(20.0 * math.log10(120.0 / 80.0))
    assert rows[0]["spl_db"] == pytest.approx(0.0)
