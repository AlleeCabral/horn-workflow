"""The excursion safety gate at the amplifier voltage (audit P8, P9; decision D2).

The JP150 is voltage limited: PBTL doubles the current, not the voltage, so the
gate is driven at ``simulation.amp_max_vrms`` (24.0 V for this amplifier) and the
power is only reported next to it (24^2 / 4 ohm = 144 W).  The passband gate
uses the DSP high-pass when one is configured; the same voltage over the full
range without the high-pass is a warning, never a failure.
"""

from __future__ import annotations

import math
import shutil
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import config                                              # noqa: E402
from hornflow.io.state_store import load_state_file                      # noqa: E402
from hornflow.physics import highpass as hp                              # noqa: E402
from hornflow.workflow import gates as gate_mod, run_pipeline            # noqa: E402

EXAMPLE = "horn_jbl_1200b.yaml"
AMP_VRMS = 24.0
Z_NOMINAL = 4.0


def _copy_def(tmp_path, edits=None, driver_edits=None):
    """A throwaway ``params/`` tree with the example definition edited."""
    root = Path(tmp_path) / "params"
    shutil.copytree(ROOT / "params", root)
    path = root / EXAMPLE
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    for dotted, value in (edits or {}).items():
        node = raw
        parts = dotted.split(".")
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        node[parts[-1]] = value
    path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    if driver_edits:
        driver_path = root / "drivers" / "jbl_1200b.yaml"
        drv = yaml.safe_load(driver_path.read_text(encoding="utf-8"))
        for key, value in driver_edits.items():
            if value is None:
                drv.pop(key, None)
            else:
                drv[key] = value
        driver_path.write_text(yaml.safe_dump(drv, sort_keys=False), encoding="utf-8")
    return path


def _run(tmp_path, edits=None, driver_edits=None):
    definition = _copy_def(tmp_path, edits, driver_edits)
    summary = run_pipeline(definition, out_root=Path(tmp_path) / "runs")
    run_dir = Path(summary["run_dir"])
    return load_state_file(run_dir / "state.json"), run_dir


def _gate(state, name):
    return {g["name"]: g for g in state.validation["gates"]}[name]


# ------------------------------------------------------------------ the drive level
def test_gate_is_driven_by_the_amplifier_voltage_and_names_the_power(tmp_path):
    state, _ = _run(tmp_path, {"simulation.amp_max_vrms": AMP_VRMS})
    g = _gate(state, "excursion<=Xmax")
    assert g["measurement"]["drive_vrms"] == pytest.approx(AMP_VRMS)
    assert g["measurement"]["power_w"] == pytest.approx(AMP_VRMS ** 2 / Z_NOMINAL, rel=1e-3)
    assert g["measurement"]["z_source"] == "nominal_impedance"
    assert g["measurement"]["band"] == "passband"


def test_the_power_label_never_sets_the_gate_voltage(tmp_path):
    """``amp_power_w`` is a label for the report; the voltage is the amplifier's."""
    state, _ = _run(tmp_path, {"simulation.amp_max_vrms": AMP_VRMS,
                               "simulation.amp_power_w": 300.0})
    g = _gate(state, "excursion<=Xmax")
    assert g["measurement"]["drive_vrms"] == pytest.approx(AMP_VRMS)
    assert g["measurement"]["power_w"] == pytest.approx(144.0, rel=1e-3)


def test_re_is_the_fallback_when_the_driver_has_no_nominal_impedance(tmp_path):
    state, _ = _run(tmp_path, {"simulation.amp_max_vrms": AMP_VRMS},
                    {"nominal_impedance": None})
    g = _gate(state, "excursion<=Xmax")
    assert g["measurement"]["drive_vrms"] == pytest.approx(AMP_VRMS)
    assert g["measurement"]["z_source"] == "Re"
    assert g["measurement"]["power_w"] == pytest.approx(AMP_VRMS ** 2 / 3.60, rel=1e-3)


# ------------------------------------------------------------------ the verdicts
def test_the_shipped_design_passes_at_the_amplifier_voltage(tmp_path):
    state, _ = _run(tmp_path, {"simulation.amp_max_vrms": AMP_VRMS})
    g = _gate(state, "excursion<=Xmax")
    assert g["status"] == "passed" and g["passed"] is True
    assert g["measurement"]["peak_mm"] <= g["measurement"]["xmax_one_way_peak_mm"]


def test_without_highpass_the_warning_names_the_frequency(tmp_path):
    """Xmax pulled down to 4 mm: the full range without the high-pass warns."""
    state, _ = _run(tmp_path, {"simulation.amp_max_vrms": AMP_VRMS},
                    {"Xmax": 4.0})
    w = _gate(state, "excursion<=Xmax full range (no high-pass)")
    assert w["status"] == "warning"
    assert w["passed"] is True              # a warning is not a failure
    assert "Hz" in w["detail"]
    assert "20.0 Hz" in w["detail"]         # the lowest frequency over Xmax


def test_the_full_range_warning_measures_the_full_range(tmp_path):
    """The warning must report its own band and peak, not the passband's (I2)."""
    state, _ = _run(tmp_path, {"simulation.amp_max_vrms": AMP_VRMS})
    a = state.validation["excursion"]
    passband = _gate(state, "excursion<=Xmax")["measurement"]
    full = _gate(state, "excursion<=Xmax full range (no high-pass)")["measurement"]
    assert full["band"] == "full"
    assert full["band_hz"] == pytest.approx([20.0, 500.0])
    assert full["band_hz"] == pytest.approx(a["grid_hz"])
    assert full["peak_mm"] == pytest.approx(a["full_range_peak_mm"])
    assert full["peak_hz"] == pytest.approx(a["full_range_peak_hz"])
    assert full["peak_hz"] == pytest.approx(32.7, abs=0.1)
    assert full["peak_mm"] > passband["peak_mm"]      # the full range peaks lower
    assert full["highpass"] is None                   # measured without the DSP
    # the passband gate keeps its own band and peak
    assert passband["band"] == "passband"
    assert passband["band_hz"] == pytest.approx([60.0, 200.0])
    assert passband["peak_hz"] == pytest.approx(60.4, abs=0.1)


def test_a_band_outside_the_grid_still_checks_the_full_range(tmp_path):
    """An unevaluable band must not skip the full-range check or the DSP advice."""
    state, _ = _run(tmp_path, {"simulation.amp_max_vrms": AMP_VRMS,
                               "simulation.f_min": 600.0,
                               "simulation.f_max": 1000.0})
    g = _gate(state, "excursion<=Xmax")
    assert g["status"] == "failed"
    assert "outside the simulated range" in g["detail"]
    a = state.validation["excursion"]
    assert a["peak_mm"] is None and a["peak_hz"] is None
    assert a["band_hz"] == pytest.approx([600.0, 1000.0])
    assert a["full_range_peak_mm"] is not None
    assert a["full_range_peak_hz"] is not None
    assert {r["order"] for r in a["highpass_recommendation"]} == {2, 4}


def test_a_configured_highpass_is_applied_to_the_gate(tmp_path):
    state, _ = _run(tmp_path, {"simulation.amp_max_vrms": AMP_VRMS,
                               "simulation.highpass": {"fc_hz": 40.0, "order": 4,
                                                       "type": "butterworth"},
                               "simulation.gate_band": "full"})
    g = _gate(state, "excursion<=Xmax")
    assert g["measurement"]["highpass"] == {"fc_hz": 40.0, "order": 4,
                                            "type": "butterworth"}
    assert g["measurement"]["band"] == "full"
    assert g["measurement"]["peak_mm"] < 6.58     # the high-pass lowered the peak


# ------------------------------------------------------------------ the recommendation
def test_the_recommendation_is_stored_and_inside_xmax(tmp_path):
    state, _ = _run(tmp_path, {"simulation.amp_max_vrms": AMP_VRMS})
    rec = state.validation["excursion"]["highpass_recommendation"]
    assert {r["order"] for r in rec} == {2, 4}
    xmax_mm = state.driver["Xmax_one_way_peak_mm"]
    assert all(r["fc_hz"] > 0 and r["peak_mm"] <= xmax_mm for r in rec)


def test_the_recommendation_cuts_where_xmax_is_exceeded(tmp_path):
    state, _ = _run(tmp_path, {"simulation.amp_max_vrms": AMP_VRMS},
                    {"Xmax": 4.0})
    rec = state.validation["excursion"]["highpass_recommendation"]
    assert all(r["peak_mm"] <= 4.0 for r in rec)
    assert all(r["fc_hz"] > 20.0 for r in rec)


# ------------------------------------------------------------------ the report
def test_the_report_names_the_voltage_the_power_and_the_dsp_highpass(tmp_path):
    _, run_dir = _run(tmp_path, {"simulation.amp_max_vrms": AMP_VRMS})
    text = (run_dir / "deliverables" / "report.md").read_text(encoding="utf-8")
    assert "24.0 V rms" in text
    assert "about 144 W into 4 ohm" in text
    assert "ADAU1452" in text and "biquad" in text
    assert "order 2" in text and "order 4" in text


def test_an_infeasible_recommendation_is_not_printed_as_a_recommendation(tmp_path):
    """Xmax 0.01 mm: no corner works, so no corner may be recommended (I1)."""
    state, run_dir = _run(tmp_path, {"simulation.amp_max_vrms": AMP_VRMS},
                          {"Xmax": 0.01})
    rec = state.validation["excursion"]["highpass_recommendation"]
    assert rec and not any(r["feasible"] for r in rec)
    text = (run_dir / "deliverables" / "report.md").read_text(encoding="utf-8")
    assert ("no corner up to 500.0 Hz keeps travel inside Xmax at 24.0 V rms"
            in text)
    assert "lower amp_max_vrms" in text
    assert "recommended DSP high-pass" not in text


def test_the_no_cut_sentence_names_the_evaluated_range(tmp_path):
    _, run_dir = _run(tmp_path, {"simulation.amp_max_vrms": AMP_VRMS})
    text = (run_dir / "deliverables" / "report.md").read_text(encoding="utf-8")
    assert "recommended DSP high-pass" in text
    assert "simulated range 20-500 Hz already meets Xmax" in text


def test_a_full_gate_band_does_not_call_the_mean_a_passband_mean(tmp_path):
    _, run_dir = _run(tmp_path, {"simulation.amp_max_vrms": AMP_VRMS,
                                 "simulation.gate_band": "full"})
    text = (run_dir / "deliverables" / "report.md").read_text(encoding="utf-8")
    assert "full-range mean" in text
    assert "passband mean" not in text


# ------------------------------------------------------------------ the module itself
def test_highpass_response_is_a_butterworth_highpass():
    f = np.array([5.0, 50.0, 5000.0])
    h2 = hp.highpass_response(f, 50.0, 2)
    h4 = hp.highpass_response(f, 50.0, 4)
    corner = 1.0 / math.sqrt(2.0)
    assert abs(h2[1]) == pytest.approx(corner, rel=1e-9)
    assert abs(h4[1]) == pytest.approx(corner, rel=1e-9)
    assert abs(h2[2]) == pytest.approx(1.0, abs=1e-3)     # unity well above fc
    assert abs(h4[0]) < abs(h2[0])                        # steeper below the corner


def test_recommend_highpass_reports_both_orders(tmp_path):
    params = config.load(_copy_def(tmp_path, {"simulation.amp_max_vrms": AMP_VRMS},
                                   {"Xmax": 4.0}))
    rec = hp.recommend_highpass(params, AMP_VRMS, orders=(2, 4))
    assert [r["order"] for r in rec] == [2, 4]
    assert all(20.0 < r["fc_hz"] <= 500.0 for r in rec)
    assert all(r["peak_mm"] <= 4.0 for r in rec)
    # both corners sit just under the excursion peak; no ordering is claimed,
    # because the peak as a function of the corner is not monotone
    assert all(r["fc_hz"] < 60.0 for r in rec)


def test_the_gate_routes_through_the_domain_comparison():
    """Audit P9: one implementation of peak travel vs one-way peak Xmax."""
    import inspect

    source = inspect.getsource(gate_mod)
    assert "excursion_gate(" in source
    assert "RMS_TO_PEAK" not in source

