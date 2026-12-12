"""Unit tests: domain layer (ids, geometry, state) and unit conversion.

Run standalone:  python3 tests/test_domain.py
Under pytest:    python3 -m pytest tests/test_domain.py -q
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import config                                               # noqa: E402
from hornflow.domain.geometry import (AcousticMaster, AreaLaw, Centreline,  # noqa: E402
                                      rotation_minimizing_frames)
from hornflow.domain.ids import canonical_json, stable_id                 # noqa: E402
from hornflow.domain.state import DesignState, load_state, SCHEMA_VERSION  # noqa: E402

EXAMPLE = ROOT / "params" / "horn_jbl_1200b.yaml"


# ---------------------------------------------------------------- ids
def test_stable_id_is_deterministic_and_noise_free():
    a = stable_id("cand", {"x": 0.1 + 0.2, "y": [1.0, 2.0]})
    b = stable_id("cand", {"y": [1.0, 2.0], "x": 0.3})
    assert a == b
    assert a.startswith("cand_")
    assert canonical_json({"b": 1, "a": 2}) == '{"a":2,"b":1}'


def test_stable_id_changes_with_input():
    assert stable_id("c", {"a": 1}) != stable_id("c", {"a": 2})


# ---------------------------------------------------------------- area law
def test_area_law_rejects_invalid():
    import pytest
    with pytest.raises(ValueError):
        AreaLaw(np.array([0.0, 1.0]), np.array([1.0, -2.0]))
    with pytest.raises(ValueError):
        AreaLaw(np.array([0.0, 0.0]), np.array([1.0, 2.0]))


def test_area_law_error_zero_when_exact():
    s = np.linspace(0, 1.0, 21)
    law = AreaLaw(s, np.linspace(0.05, 1.5, 21))
    rep = law.error_vs(s, law.evaluate(s))
    assert rep.rms < 1e-12
    assert rep.max_contraction < 1e-12


def test_area_law_detects_contraction():
    s = np.linspace(0, 1.0, 41)
    law = AreaLaw(s, np.linspace(0.05, 1.5, 41))
    actual = law.evaluate(s).copy()
    actual[20] *= 0.5
    rep = law.error_vs(s, actual)
    assert rep.rms > 0.05
    assert rep.max_contraction > 0.4


# ---------------------------------------------------------------- centreline
def test_centreline_straight_length():
    pts = np.column_stack([np.zeros(11), np.zeros(11), np.linspace(0, 1.5, 11)])
    cl = Centreline(pts)
    assert abs(cl.length - 1.5) < 1e-9
    assert np.allclose(np.abs(cl.tangents[:, 2]), 1.0)


def test_rmf_is_orthonormal_and_finite_on_straight():
    pts = np.column_stack([np.zeros(20), np.zeros(20), np.linspace(0, 1, 20)])
    t, n, b = rotation_minimizing_frames(pts)
    for i in range(len(pts)):
        assert abs(np.dot(t[i], n[i])) < 1e-9
        assert abs(np.dot(t[i], b[i])) < 1e-9
        assert abs(np.linalg.norm(n[i]) - 1.0) < 1e-9


# ---------------------------------------------------------------- state
def test_state_roundtrip_and_stage_status():
    st = DesignState()
    st.set_stage("INPUT_AUDIT", "passed")
    st.log("INPUT_AUDIT", "loaded", file="x.yaml")
    st2 = load_state(st.to_dict())
    assert st2.schema_version == SCHEMA_VERSION
    assert st2.stage_status("INPUT_AUDIT") == "passed"
    assert st2.decision_log[0]["event"] == "loaded"


def test_state_rejects_unknown_schema_version():
    import pytest
    bad = DesignState().to_dict()
    bad["schema_version"] = "0.9-alpha"
    with pytest.raises(ValueError):
        load_state(bad)


def test_state_records_the_run_status_and_refuses_an_unknown_one():
    """A run says how it ended, or it is not a state at all (audit S6)."""
    import pytest
    st = DesignState()
    st.set_run_status("running")
    assert st.run["status"] == "running"
    for allowed in ("completed", "failed", "interrupted"):
        st.set_run_status(allowed)
        assert st.run["status"] == allowed
    with pytest.raises(ValueError):
        st.set_run_status("finished")


def test_migration_1_1_to_1_2_keeps_unknown_keys():
    """A 1.2 reader must not silently drop a field a later writer added (S7)."""
    raw = json.loads((ROOT / "tests" / "fixtures" / "app_view"
                      / "jbl_state_trimmed.json").read_text(encoding="utf-8"))
    raw["schema_version"] = "1.1"
    raw["future_field"] = {"a": 1}
    st = load_state(raw)
    assert SCHEMA_VERSION == "1.2"
    assert st.schema_version == "1.2"
    assert st.to_dict()["future_field"] == {"a": 1}
    # a 1.1 run has no input snapshot and no run status
    assert st.run["inputs"] is None
    assert st.run["status"] == "completed"
    steps = [(m["from_schema"], m["to_schema"]) for m in st.migrations]
    assert ("1.1", "1.2") in steps


# ---------------------------------------------------------------- driver lookup
def test_a_normal_load_uses_the_absolute_driver_it_names(tmp_path):
    """A file beside the definition must not replace the driver it names (#14)."""
    real = ROOT / "params" / "drivers" / "jbl_1200b.yaml"
    outside = tmp_path / "outside" / real.name
    outside.parent.mkdir()
    outside.write_bytes(real.read_bytes())
    (tmp_path / real.name).write_text("driver:\n  dD: 1\n", encoding="utf-8")
    definition = tmp_path / "definition.yaml"
    definition.write_text(
        EXAMPLE.read_text(encoding="utf-8").replace(
            "driver: jbl_1200b.yaml", f"driver: {outside}"), encoding="utf-8")
    params = config.load(definition)
    assert params.driver is not None and params.driver.name == "jbl_1200b"


def test_a_snapshot_load_prefers_the_driver_next_to_the_definition(tmp_path):
    """A run snapshot carries its own driver and must not read back outside (#14)."""
    real = ROOT / "params" / "drivers" / "jbl_1200b.yaml"
    (tmp_path / real.name).write_bytes(real.read_bytes())
    outside = tmp_path / "outside" / real.name
    outside.parent.mkdir()
    outside.write_text("driver:\n  dD: 1\n", encoding="utf-8")
    definition = tmp_path / "definition.yaml"
    definition.write_text(
        EXAMPLE.read_text(encoding="utf-8").replace(
            "driver: jbl_1200b.yaml", f"driver: {outside}"), encoding="utf-8")
    params = config.load(definition, snapshot=True)
    assert params.driver is not None and params.driver.name == "jbl_1200b"


# ---------------------------------------------------------------- config units
def test_config_unit_conversion():
    p = config.load(EXAMPLE)
    assert abs(p.horn.length - 1.499) < 1e-9         # 1499 mm
    assert abs(p.horn.mouth_area - 1.6) < 1e-9       # 16000 cm^2
    assert abs(p.driver.rear_volume - 0.028) < 1e-12  # 28000 cm^3
    assert abs(p.driver.Xmax - 0.01135) < 1e-12       # 11.35 mm


def test_acoustic_master_from_design_matches_length():
    from hornflow import theory
    p = config.load(EXAMPLE)
    design = theory.solve_design(p.horn, p.target,
                                 c=p.simulation.c, rho=p.simulation.rho)
    m = AcousticMaster.from_design(design, "cand_x", "front_loaded_horn")
    assert abs(m.length - design.length) < 1e-9
    assert abs(m.throat_area - design.St) < 1e-9
    assert abs(m.mouth_area - design.Sm) < 1e-6
    lat = m.sample_sections(9)
    assert all(sec.area > 0 for sec in lat)


# ------------------------------------------------------ physics corrections
def test_displacement_spl_is_rms_referenced():
    """Peak pressure from a peak Xmax is compared with 20 uPa *rms* (P5)."""
    from hornflow.physics.feasibility import _displacement_spl

    v = _displacement_spl(50.0, 0.05286, 0.01135, 1.205, 343.0, half_space=True)
    peak = 20 * np.log10(1.205 * (2 * np.pi * 50) ** 2 * 0.05286 * 0.01135
                         / (2 * np.pi * 1.0) / 20e-6)
    assert abs(v - (peak - 20 * np.log10(np.sqrt(2)))) < 1e-9


def test_thermal_limit_is_named_when_the_rating_is_unknown():
    """No thermal rating is None plus a factor, never a NaN comparison (P6)."""
    from hornflow.architecture.front_loaded import build_master
    from hornflow.physics.feasibility import FeasibilityEvaluator

    p = config.load(EXAMPLE)
    # The shipped driver carries a rating now (HORN-47); this case is a driver
    # that declares none, and it must stay an unknown, never a NaN comparison.
    p.driver.thermal_power = None
    p.driver.thermal_power_source = None
    _, master = build_master(p, "folded_horn")
    fz = FeasibilityEvaluator().evaluate(p, master)
    assert fz.thermal_spl_db is None
    assert "thermal-limit-unknown" in fz.limiting_factors


def test_state_json_is_strict_json(pipeline_run):
    """NaN and inf tokens are not JSON; state.json must parse strictly (P6, S11)."""
    def reject(token):
        raise ValueError(f"non-JSON constant {token!r}")

    state_path = pipeline_run / "state.json"
    json.loads(state_path.read_text(encoding="utf-8"), parse_constant=reject)
    from hornflow.io.state_store import load_state_file

    st = load_state_file(state_path)
    assert st.driver["Xmax_convention"] == "one_way_peak"
    assert abs(st.driver["Xmax_one_way_peak_mm"] - st.driver["Xmax_mm"]) < 1e-9


def test_peak_to_peak_driver_is_recorded_as_such(tmp_path):
    """The declared convention is what lands in state.json, converted (P7)."""
    import shutil

    import yaml

    from hornflow.workflow import run_pipeline

    shutil.copytree(ROOT / "params", tmp_path / "params")
    driver_path = tmp_path / "params" / "drivers" / "jbl_1200b.yaml"
    raw = yaml.safe_load(driver_path.read_text(encoding="utf-8"))
    raw["Xmax_convention"] = "peak_to_peak"
    driver_path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    summary = run_pipeline(tmp_path / "params" / "horn_jbl_1200b.yaml",
                           out_root=tmp_path / "runs")
    from hornflow.io.state_store import load_state_file

    st = load_state_file(Path(summary["run_dir"]) / "state.json")
    assert st.driver["Xmax_convention"] == "peak_to_peak"
    assert abs(st.driver["Xmax_one_way_peak_mm"] - 0.5 * st.driver["Xmax_mm"]) < 1e-9


def test_auto_dimensions_are_recorded_as_null(tmp_path):
    """'auto' is unknown, not zero: it must not count as an answered value (S11)."""
    import shutil

    import yaml

    from hornflow.workflow import Pipeline

    shutil.copytree(ROOT / "params", tmp_path / "params")
    definition = tmp_path / "params" / "horn_jbl_1200b.yaml"
    raw = yaml.safe_load(definition.read_text(encoding="utf-8"))
    raw["horn"]["length"] = "auto"
    raw["horn"]["mouth_area"] = "auto"
    definition.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    pipe = Pipeline(definition, out_root=tmp_path / "runs", limits={"wall_mm": 18.0})
    pipe.stage_input_audit()
    assert pipe.state.constraints["physical"]["depth_mm"] is None
    assert pipe.state.constraints["physical"]["mouth_area_cm2"] is None


if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([__file__, "-q"]))
