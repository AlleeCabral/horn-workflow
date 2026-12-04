"""The -3 dB point and the sweep report must mean what they say (audit P3, P11).

The old cutoff was the first grid point below "band mean minus 3 dB", which is
almost always the lowest frequency in the grid: every sensitivity row reported
20 Hz.  These tests pin the real crossing and the mixed-axis report.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow.metrics import minus3db_cutoff                      # noqa: E402


def test_cutoff_of_a_highpass_is_inside_the_grid():
    f = np.geomspace(20, 500, 400)
    spl = 100 + 10 * np.log10(1 / (1 + (60 / f) ** 8))
    fc = minus3db_cutoff(f, spl, 80, 250)
    assert fc is not None and 55 < fc < 65


def test_cutoff_none_when_never_drops():
    f = np.geomspace(20, 500, 50)
    assert minus3db_cutoff(f, np.full_like(f, 90.0), 80, 250) is None


def test_cutoff_interpolates_in_log_frequency():
    f = np.array([10.0, 100.0, 1000.0])
    spl = np.array([80.0, 100.0, 100.0])
    fc = minus3db_cutoff(f, spl, 100, 1000)
    assert fc is not None and 60 < fc < 80


def test_band_metrics_reports_the_real_cutoff():
    from hornflow.architecture.box_models import band_metrics

    f = np.geomspace(20, 500, 400)
    spl = 100 + 10 * np.log10(1 / (1 + (60 / f) ** 8))
    m = band_metrics(f, spl, 80, 250)
    assert 55 < m["cutoff_minus3db_hz"] < 65


def test_cutoff_reports_nan_input_instead_of_none():
    """No usable sample is NaN, not the same answer as 'never drops' (P3)."""
    f = np.geomspace(20, 500, 50)
    fc = minus3db_cutoff(f, np.full_like(f, np.nan), 80, 250)
    assert fc is not None and np.isnan(fc)


def test_one_nan_does_not_hide_a_real_cutoff():
    """A NaN inside the band must not turn the whole band mean into NaN (P3)."""
    f = np.geomspace(20, 500, 400)
    spl = 100 + 10 * np.log10(1 / (1 + (60 / f) ** 8))
    spl[200] = np.nan                       # well inside the band, above the crossing
    fc = minus3db_cutoff(f, spl, 80, 250)
    assert fc is not None and 55 < fc < 65


def test_a_mixed_axis_does_not_crash_the_effect_summary(tmp_path):
    """`auto` and a number on one axis must not raise (audit P11).

    The plan asked for a `write_report` call; a `SweepRow` that the report can
    summarise needs a full solver result, so this pins the fault line instead:
    the report called `_effect` for every axis, and `sorted` raised TypeError on
    the mixed values before anything was written.
    """
    from hornflow import sweep

    rows = [sweep.SweepRow(label="auto", overrides={"horn.length": "auto"}, ok=True,
                           metrics={"spl_variation_db": 3.0}),
            sweep.SweepRow(label="1200", overrides={"horn.length": 1200}, ok=True,
                           metrics={"spl_variation_db": 4.0})]
    assert isinstance(sweep._effect(rows, "horn.length"), str)
    # and a purely numeric axis still says which way it moves the variation
    numeric = [sweep.SweepRow(label="1200", overrides={"horn.length": 1200}, ok=True,
                              metrics={"spl_variation_db": 4.0}),
               sweep.SweepRow(label="1800", overrides={"horn.length": 1800}, ok=True,
                              metrics={"spl_variation_db": 3.0})]
    assert "length" in sweep._effect(numeric, "horn.length")


def test_a_numeric_axis_is_sorted_by_value_not_as_text():
    """900/1200/1500 must read 900 -> 1500, not 1200 -> 900 (audit P11)."""
    from hornflow import sweep

    rows = [sweep.SweepRow(label=str(v), overrides={"horn.length": v}, ok=True,
                           metrics={"spl_variation_db": var})
            for v, var in ((900, 9.0), (1200, 7.0), (1500, 5.0))]
    text = sweep._effect(rows, "horn.length")
    assert "900 -> 1500" in text
    assert "larger length gives a flatter" in text


if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([__file__, "-q"]))


def test_the_band_helpers_are_one_definition_everyone_calls():
    """T9: the response class, the mouth options and the mouth check agree.

    One mean, one ripple, one interpolation, in hornflow/metrics.py.
    """
    from hornflow import metrics
    from hornflow.manufacturing.portable import mouth_size

    f = [50.0, 60.0, 100.0, 200.0, 250.0]
    spl = [80.0, 90.0, 100.0, 95.0, 70.0]

    assert round(metrics.band_mean(f, spl, 60.0, 200.0), 6) == 95.0
    assert round(metrics.band_ripple(f, spl, 60.0, 200.0), 6) == 10.0
    assert metrics.band_mean(f, spl, 300.0, 400.0) != metrics.band_mean(f, spl, 60.0, 200.0)
    assert round(metrics.spl_at(f, spl, 100.0), 6) == 100.0
    # the class and the mouth module now answer with the same functions
    assert round(mouth_size.ripple_db(f, spl, 60.0, 200.0), 6) == 10.0


def test_low_limit_is_the_lowest_frequency_within_the_tolerance():
    """6.1: the card's "Low limit" is the band mean minus the tolerance."""
    from hornflow.metrics import low_limit

    f = [40.0, 50.0, 60.0, 100.0, 200.0]
    spl = [70.0, 85.0, 95.0, 100.0, 95.0]

    assert low_limit(f, spl, 60.0, 200.0) == 60.0
    assert low_limit(f, spl, 60.0, 200.0, tolerance_db=1.0) == 100.0
    assert low_limit([10.0, 20.0], [90.0], 60.0, 200.0) is None


def test_band_dip_names_the_deepest_point_in_the_band():
    """6.1: one notch, its level and its depth below the band mean."""
    from hornflow.metrics import band_dip

    f = [50.0, 60.0, 100.0, 200.0, 250.0]
    spl = [80.0, 90.0, 78.0, 82.0, 70.0]

    dip = band_dip(f, spl, 60.0, 200.0)

    assert dip["dip_hz"] == 100.0
    assert dip["dip_db"] == 78.0
    assert round(dip["dip_depth_db"], 6) == round((90.0 + 78.0 + 82.0) / 3 - 78.0, 6)
    assert band_dip(f, spl, 300.0, 400.0) == {"dip_hz": None, "dip_db": None,
                                              "dip_depth_db": None}


def test_the_mouth_card_reads_the_metrics_module():
    """The summary the card prints is the metrics' own numbers, not a copy."""
    from hornflow import metrics
    from hornflow.manufacturing.portable import mouth_ground

    f = [50.0, 60.0, 100.0, 200.0, 250.0]
    spl = [80.0, 90.0, 78.0, 82.0, 70.0]

    summary = mouth_ground.curve_summary(f, spl)

    assert summary["mean_db"] == round(metrics.band_mean(f, spl, *mouth_ground.BAND_HZ), 2)
    assert summary["ripple_db"] == round(metrics.band_ripple(f, spl, *mouth_ground.BAND_HZ), 2)
    assert summary["low_limit_hz"] == metrics.low_limit(f, spl, *mouth_ground.BAND_HZ)
    assert summary["dip_depth_db"] == round(
        metrics.band_dip(f, spl, *mouth_ground.BAND_HZ)["dip_depth_db"], 2)


def test_no_other_module_defines_a_band_metric():
    """6.1: a second definition is how two screens drift apart."""
    import re

    names = ("band_mean", "band_ripple", "minus3db_cutoff", "spl_at",
             "low_limit", "band_dip")
    offenders = []
    for path in (ROOT / "hornflow").rglob("*.py"):
        if path.name == "metrics.py":
            continue
        text = path.read_text(encoding="utf-8")
        offenders += ["%s: %s" % (path.relative_to(ROOT), name) for name in names
                      if re.search(r"^def %s\b" % name, text, re.M)]
    assert offenders == []
