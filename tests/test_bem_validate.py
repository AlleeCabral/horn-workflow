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


def test_wall_sensitivity_reports_both_differences():
    def pair(frequency, sides, wall):
        return 100, 0.0, complex(wall, 0.0), 1.0 + 0.0j   # |Z| follows the wall

    rows = bem_validate.wall_sensitivity([60.0], pair=pair)

    assert rows[0]["frequency"] == 60.0
    assert rows[0]["impedance_db"] == pytest.approx(20.0 * math.log10(120.0 / 80.0))
    assert rows[0]["spl_db"] == pytest.approx(0.0)
