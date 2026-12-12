"""HORN-208: the stored mouth area is the mouth's real width x height.

The sensitivity run stores two numbers that looked contradictory: a mouth area
that moved by x1.67 and x0.60 while the lever's factors read 1.15 and 0.85.  The
area is the one that matches the mouth the design builds (width x height), so the
test holds the stored area to it and the record states the area factor beside the
factor it really applies (target.fc).

Run:  python3 -m pytest tests/test_sensitivity_area.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow.app.views import build as build_view                        # noqa: E402
from hornflow.optimize import sensitivity                                 # noqa: E402

PARAMS = ROOT / "params" / "horn_jbl_1200b.yaml"
MOUTH_LEVER = [("mouth_area", "target.fc", 1.15, 0.85, "Hz")]


@pytest.fixture(scope="module")
def mouth_run():
    return sensitivity.run_sensitivity(str(PARAMS), levers=MOUTH_LEVER)[0]


def _area_cm2(width_mm, height_mm) -> float:
    return (float(width_mm) * float(height_mm)) / 100.0      # mm2 -> cm2


def test_every_case_stores_the_mouth_the_design_really_builds(mouth_run):
    cases = [mouth_run["base"], mouth_run["stricter"]["metrics"],
             mouth_run["relaxed"]["metrics"]]

    for case in cases:
        # Both figures are stored rounded (0.1 cm2, 0.1 mm a side), so the pair
        # agrees to within the rounding of the two sides, not to the last digit.
        real = _area_cm2(case["mouth_width_mm"], case["mouth_height_mm"])
        assert case["mouth_area_cm2"] == pytest.approx(real, abs=1.0), case


def test_the_record_states_the_area_factor_beside_the_factor_it_applies(mouth_run):
    base = float(mouth_run["base"]["mouth_area_cm2"])
    for side, factor in (("stricter", 1.15), ("relaxed", 0.85)):
        case = mouth_run[side]
        observed = float(case["metrics"]["mouth_area_cm2"]) / base
        assert case["factor_of"] == "target.fc"
        assert case["factor"] == factor
        # The area did not move by the fc factor: the record says so.
        assert case["area_factor"] == pytest.approx(observed, abs=1e-3)
        assert case["area_factor"] != pytest.approx(factor, abs=0.05)


def test_the_diary_row_prints_the_area_with_its_own_factor(mouth_run):
    values = build_view._sensitivity_values(mouth_run)
    follows = values["follows"]

    assert follows["stricter_factor"] == mouth_run["stricter"]["area_factor"]
    assert follows["relaxed_factor"] == mouth_run["relaxed"]["area_factor"]
    real = _area_cm2(mouth_run["base"]["mouth_width_mm"],
                     mouth_run["base"]["mouth_height_mm"]) / 1e4
    assert follows["base"] == pytest.approx(real, abs=1e-4)
