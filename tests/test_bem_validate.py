"""The 3.6 harness: the ratio, the decibels, and the two tables.

The solver is injected, so the arithmetic is tested without bempp; the numbers in
the ADR come from the same functions with the real solver.

Run:  python3 -m pytest tests/test_bem_validate.py -q
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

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


def test_wall_sensitivity_reports_both_differences():
    def measure(frequency, sides, wall):
        return 100, 0.0, complex(wall, 0.0)          # |Z| follows the wall

    def field(frequency, sides, wall):
        return 1.0 + 0.0j                            # the SPL does not move

    rows = bem_validate.wall_sensitivity([60.0], measure=measure, field=field)

    assert rows[0]["frequency"] == 60.0
    assert rows[0]["impedance_db"] == pytest.approx(20.0 * math.log10(120.0 / 80.0))
    assert rows[0]["spl_db"] == pytest.approx(0.0)
