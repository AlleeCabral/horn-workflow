"""Curves for the Results tab, and the labelled headline (Phase 1 Task 2).

The view model is the only place a curve is assembled; the browser draws what it
is given.  These tests pin the two things that matter: the curve is the run that
was actually simulated (same grid, same values, scaled only by the ratio of the
gate voltage to the simulation voltage), and every headline number carries its
evidence label.

Run standalone:   python3 tests/test_curves.py
Run under pytest: python3 -m pytest tests/test_curves.py -q
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow.app import view as V                                        # noqa: E402
from hornflow.app.curves import curves_from_run, headline                 # noqa: E402
from hornflow.io.state_store import load_state_file, run_params            # noqa: E402
from hornflow.workflow import gates as gate_mod                           # noqa: E402

from conftest import _actions                                             # noqa: E402


def _run_and_params(pipeline_run):
    state = load_state_file(pipeline_run / "state.json")
    return state, state.to_dict()["simulation_runs"][0], run_params(pipeline_run, state)


def _stored_analysis(state, params):
    """The gate analysis of a run read back from disk.

    A loaded state holds the runs as dicts; the gate analysis works on the run
    objects the solver produced, so the stored dicts are wrapped for it.  This is
    only how a test reaches the analysis - in production the pipeline stores the
    analysis itself in ``validation["excursion"]`` and nothing recomputes it.
    """
    from types import SimpleNamespace

    runs = [SimpleNamespace(**run) for run in state.simulation_runs]
    return gate_mod.excursion_analysis(params, runs)


def test_curves_match_the_stored_run(pipeline_run):
    _state, run, params = _run_and_params(pipeline_run)
    c = curves_from_run(run, params)
    assert len(c["f_hz"]) == len(run["frequency_hz"])
    assert c["xmax_one_way_peak_mm"] == pytest.approx(11.35, rel=1e-3)
    assert c["evidence"] == "ONE_DIMENSIONAL_SIMULATION"
    assert all(v is None or math.isfinite(v) for v in c["spl_db"])
    assert len(c["impedance_ohm"]) == len(c["f_hz"])
    assert len(c["group_delay_ms"]) == len(c["f_hz"])


def test_curves_are_at_the_gate_voltage_not_the_simulation_voltage(pipeline_run):
    state, run, params = _run_and_params(pipeline_run)
    analysis = _stored_analysis(state, params)
    c = curves_from_run(run, params, analysis=analysis)
    assert c["drive_vrms"] == pytest.approx(analysis["drive_vrms"])
    assert c["drive_vrms"] != pytest.approx(run["drive_voltage_v"])
    assert c["band_hz"] == analysis["band_hz"] == [60.0, 200.0]
    # the peak travel is the stored one scaled by gate/simulation and rms -> peak
    assert max(c["excursion_peak_mm"]) == pytest.approx(
        analysis["full_range_peak_mm"], rel=1e-3)


def test_missing_simulation_conditions_are_not_invented(pipeline_run):
    _state, run, params = _run_and_params(pipeline_run)
    run = dict(run)
    run.pop("drive_voltage_v")
    curves = curves_from_run(run, params, analysis={"drive_vrms": 24})
    assert curves["drive_vrms"] is None
    assert curves["distance_m"] is None
    assert curves["spl_db"][0] == pytest.approx(run["spl_db"][0], rel=1e-3)


def test_the_recommended_highpass_lowers_the_travel(pipeline_run):
    state, run, params = _run_and_params(pipeline_run)
    analysis = _stored_analysis(state, params)
    c = curves_from_run(run, params, analysis=analysis)
    assert c["excursion_peak_hp_mm"] is not None
    assert max(c["excursion_peak_hp_mm"]) <= max(c["excursion_peak_mm"])
    assert min(c["excursion_peak_hp_mm"]) >= 0.0


def test_no_highpass_and_no_recommendation_leaves_the_hp_curve_none(pipeline_run):
    _state, run, params = _run_and_params(pipeline_run)
    c = curves_from_run(run, params, analysis={"highpass": None,
                                               "highpass_recommendation": []})
    assert c["excursion_peak_hp_mm"] is None


def test_curves_round_to_four_significant_digits_and_drop_nan(pipeline_run):
    _state, run, params = _run_and_params(pipeline_run)
    run = dict(run)
    run["spl_db"] = [float("nan")] + list(run["spl_db"])[1:]
    c = curves_from_run(run, params)
    assert c["spl_db"][0] is None
    assert all(v is None or v == float(f"{v:.4g}") for v in c["spl_db"])


def test_view_carries_curves_and_labelled_headline(project):
    v = _actions(project).view()
    assert v["view_schema"] == "1.3"
    assert v["curves"]["band_hz"] == [60.0, 200.0]
    assert v["curves"]["evidence"] == "ONE_DIMENSIONAL_SIMULATION"
    assert all(set(h) >= {"label", "value", "unit", "evidence", "badge"}
               for h in v["headline"])
    assert len(v["headline"]) <= 4
    assert v["headline"][-1]["label"].startswith("3-D check")


def test_headline_names_the_weakest_source(pipeline_run):
    state, _run, _params = _run_and_params(pipeline_run)
    items = headline(state.to_dict(), state.to_dict()["validation"]["excursion"])
    badges = [item["badge"] for item in items]
    assert "1-D model" in badges
    # the 3-D check has no value and no badge until a BEM import runs: a check that
    # did not happen is not evidence (whole-phase review, item 5)
    assert items[-1]["value"] is None
    assert items[-1]["badge"] is None and items[-1]["evidence"] is None
    assert items[-1]["text"] == "Not run yet"
    assert items[-1]["label"].startswith("3-D check")


def test_every_level_headline_names_its_drive_and_its_distance(pipeline_run):
    """The same run reads 123.1 dB here and 104.5 dB in the Diary: say why.

    Results is at the gate voltage, the Diary at the simulation voltage, and both
    at the model's own distance.  A bare number is the whole-phase review's item 4.
    """
    state, _run, _params = _run_and_params(pipeline_run)
    items = headline(state.to_dict(), state.to_dict()["validation"]["excursion"])
    levels = [item for item in items
              if item.get("unit") == "dB" and item.get("value") is not None]

    assert len(levels) >= 2
    for item in levels:
        assert "V rms" in item["detail"], item
        assert "1 m" in item["detail"], item


def test_the_diary_level_names_its_drive_and_its_distance(pipeline_run):
    """The stored mean names the simulation, not the gate-scaled chart."""
    from hornflow.app import diary

    state = load_state_file(pipeline_run / "state.json")
    raw = state.to_dict()
    head = diary._headline(raw)

    assert head["spl_mean_db"] is not None
    drive = raw["simulation_runs"][0]["drive_voltage_v"]
    assert head["spl_mean_label"] == f"at {float(drive):g} V rms, 1 m"


def test_a_first_run_view_has_no_curves():
    v = V.first_run_view()
    assert v["curves"] is None and v["headline"] == []


def test_the_level_curve_is_scaled_to_the_gate_voltage(pipeline_run):
    """The level curve is at the gate voltage, like the excursion curve.

    Returning the stored SPL (the 2.83 V simulation level) next to an excursion
    curve at the gate voltage made the chart and the headline tiles disagree by
    20 log10(gate/simulation), about 18.6 dB on the example run.
    """
    state, run, params = _run_and_params(pipeline_run)
    analysis = _stored_analysis(state, params)
    c = curves_from_run(run, params, analysis=analysis)
    factor = 20.0 * math.log10(analysis["drive_vrms"] / run["drive_voltage_v"])
    assert factor > 10.0                      # the example really is a big step
    stored_max = max(v for v in run["spl_db"])
    scaled_max = max(v for v in c["spl_db"] if v is not None)
    assert scaled_max == pytest.approx(stored_max + factor, abs=0.05)


def test_the_level_curve_agrees_with_the_model_own_band_budget(pipeline_run):
    """The band mean of the curve equals the mean the gate analysis reports."""
    state, run, params = _run_and_params(pipeline_run)
    analysis = _stored_analysis(state, params)
    c = curves_from_run(run, params, analysis=analysis)
    lo, hi = c["band_hz"]
    band = [v for f, v in zip(c["f_hz"], c["spl_db"])
            if lo <= f <= hi and v is not None]
    assert sum(band) / len(band) == pytest.approx(analysis["spl_mean_db"], abs=0.05)


def test_a_configured_highpass_does_not_move_the_level_curve(pipeline_run):
    """The level curve is one curve at the gate voltage; the high-pass shows on travel."""
    state, run, params = _run_and_params(pipeline_run)
    analysis = _stored_analysis(state, params)
    plain = curves_from_run(run, params, analysis=analysis)
    with_hp = dict(analysis)
    with_hp["highpass"] = {"fc_hz": 60.0, "order": 2}
    hp = curves_from_run(run, params, analysis=with_hp)
    assert hp["spl_db"] == plain["spl_db"]
    assert max(hp["excursion_peak_hp_mm"]) < max(hp["excursion_peak_mm"])


def test_the_highpass_headline_says_configured_when_one_is_configured(pipeline_run):
    """A configured corner is not a recommendation (batch A verdict, minor)."""
    state, run, params = _run_and_params(pipeline_run)
    analysis = _stored_analysis(state, params)
    plain = headline(state.to_dict(), analysis)
    assert plain[2]["label"] == "recommended DSP high-pass"
    with_hp = dict(analysis)
    with_hp["highpass"] = {"fc_hz": 45.0, "order": 4}
    configured = headline(state.to_dict(), with_hp)
    assert configured[2]["label"] == "configured DSP high-pass"
    assert configured[2]["value"] == pytest.approx(45.0)
    assert "configured" in configured[2]["detail"]


def test_the_travel_goes_through_the_domain_conversion(monkeypatch, pipeline_run):
    """The rms to peak step is domain.excursion's, not an inline factor."""
    from hornflow.app import curves as C

    calls = []
    real = C.rms_to_peak
    monkeypatch.setattr(C, "rms_to_peak",
                        lambda value: calls.append(1) or real(value))
    state, run, params = _run_and_params(pipeline_run)
    analysis = _stored_analysis(state, params)
    C.curves_from_run(run, params, analysis=analysis)
    assert calls, "the travel did not go through domain.excursion.rms_to_peak"


def test_the_geometry_fingerprint_ignores_float_noise_but_not_a_real_change():
    import copy

    from hornflow.fold.base import geometry_fingerprint

    class Section:
        def __init__(self, area):
            self.area = area

        def to_dict(self):
            return {"area_m2": self.area}

    class Line:
        def __init__(self, points):
            import numpy as np
            self.points = np.array(points)

    class Candidate:
        def __init__(self, x, area):
            self.centreline = Line([[0.0, 0.0], [x, 0.5]])
            self.sections = [Section(area)]

    base = geometry_fingerprint(Candidate(1.0, 0.1))
    assert geometry_fingerprint(Candidate(1.0 + 1e-12, 0.1 - 1e-13)) == base
    assert geometry_fingerprint(Candidate(1.001, 0.1)) != base
    assert copy.copy(base) == geometry_fingerprint(Candidate(1.0, 0.1))
