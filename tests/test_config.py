"""A definition is validated before anything runs (audit P12, U7, P10 partial).

The typo ``lenght:`` used to be ignored, a throat in metres turned into a
"best overall: sealed box" answer with exit status 0, a quoted ``"false"`` meant
True, and a bad YAML left a half-written run directory behind.  These tests pin
the validation, the CLI exit codes and the advise fix.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import cli, config                                         # noqa: E402
from hornflow.config import ConfigError                                  # noqa: E402

EXAMPLE = "horn_jbl_1200b.yaml"


def _copy_def(tmp_path, edit):
    """Copy ``params/`` and hand the definition to ``edit`` as a dict.

    The driver reference is inlined, so a ``driver.*`` edit changes this file
    instead of a separate driver file.
    """
    import shutil

    root = tmp_path / "params"
    shutil.copytree(ROOT / "params", root)
    path = root / EXAMPLE
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    ref = raw.get("driver")
    if isinstance(ref, str):
        raw["driver"] = yaml.safe_load((root / "drivers" / ref).read_text(encoding="utf-8"))
    edit(raw)
    path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    return path


def _set(dotted, value):
    """Return an edit that sets one dotted item."""
    def edit(raw):
        node = raw
        parts = dotted.split(".")
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        node[parts[-1]] = value
    return edit


# ------------------------------------------------------------------ the schema
def test_unknown_key_is_rejected(tmp_path):
    p = _copy_def(tmp_path, lambda d: d["horn"].update(lenght=1500))
    with pytest.raises(ConfigError,
                       match=r"unknown key 'horn\.lenght' \(did you mean 'horn\.length'\?\)"):
        config.load(p)


@pytest.mark.parametrize("path,value,msg", [
    ("horn.throat_diameter", 0.26, "looks like metres"),
    ("driver.Mms", float("nan"), "must be finite"),
    ("simulation.observation_distance", 0, "must be > 0"),
    ("simulation.half_space", "false", "must be true or false"),
    ("driver.ExpoLe", -1.0, "must be >= 0"),
])
def test_bad_values_are_rejected(tmp_path, path, value, msg):
    with pytest.raises(ConfigError, match=msg):
        config.load(_copy_def(tmp_path, _set(path, value)))


@pytest.mark.parametrize("path", ["driver.ExpoLe", "driver.rear_q", "ath.le"])
def test_every_numeric_value_of_a_known_key_is_checked_for_finiteness(tmp_path, path):
    """``ExpoLe: .nan`` passed straight into the physics: no numeric set held it.

    The reviewer's probe: a NaN is never a definition the tool can honour, so a
    key that carries a number is checked whatever list it is on.
    """
    with pytest.raises(ConfigError, match="must be finite"):
        config.load(_copy_def(tmp_path, _set(path, float("nan"))))


@pytest.mark.parametrize("path", ["simulation.segments", "simulation.n_frequencies",
                                  "ath.mesh.angular_segments"])
def test_an_integer_field_rejects_a_fraction(tmp_path, path):
    """``segments: 200.5`` was silently truncated by ``int()``."""
    with pytest.raises(ConfigError, match="whole number"):
        config.load(_copy_def(tmp_path, _set(path, 200.5)))


@pytest.mark.parametrize("path,value,msg", [
    ("target.f_high", 40.0, "target.f_low must be below target.f_high"),
    ("horn.profile", "expo", "horn.profile must be one of"),
    ("driver.Xmax_convention", "sideways", "unknown Xmax convention"),
])
def test_a_rule_the_dataclass_owns_is_a_clean_cli_error(tmp_path, capsys, path, value, msg):
    """A two-field rule or a closed enum used to print a traceback and exit 1.

    ``f_high < f_low``, ``profile: expo`` and ``Xmax_convention: sideways`` all
    raised plain ``ValueError`` out of ``build()``, past the CLI's
    ``except ConfigError``.  They are definition errors like any other.
    """
    p = _copy_def(tmp_path, _set(path, value))
    rc = cli.main([str(p), "--out", str(tmp_path / "runs")])
    assert rc == 2
    err = capsys.readouterr().err.strip().splitlines()
    assert len(err) == 1 and err[0].startswith("error:"), err
    assert msg in err[0]
    assert not (tmp_path / "runs").exists()


def test_the_cli_names_the_first_error_and_counts_the_rest(tmp_path):
    """Every problem is counted; the whole report is one line (review of #19)."""
    edit = _set("simulation.observation_distance", 0)
    p = _copy_def(tmp_path, lambda d: (edit(d), d["horn"].update(lenght=1500)))
    with pytest.raises(ConfigError) as info:
        config.load(p)
    assert len(info.value.errors) == 2
    lines = config.error_lines(info.value)
    assert lines == [f"error: {info.value.errors[0]} (+1 more)"]



def test_both_example_definitions_load():
    for path in sorted((ROOT / "params").glob("*.yaml")):
        config.load(path)                        # no error = accepted


def test_portable_fields_have_their_defaults(tmp_path):
    p = _copy_def(tmp_path, lambda d: None)

    params = config.load(p)

    assert params.portable.variant == "ls"
    assert params.portable.split_mm == pytest.approx(1499.0 / 2.0)
    assert params.manufacturing.panel_material == "polycarbonate_uv"
    assert params.manufacturing.panel_thickness_mm == 5.0


def test_portable_and_panel_values_load(tmp_path):
    def edit(raw):
        raw["portable"] = {"variant": "flat-sheets", "split_mm": 900}
        raw["manufacturing"] = {"panel_material": "birch_ply",
                                "panel_thickness_mm": 6}

    params = config.load(_copy_def(tmp_path, edit))

    assert params.portable.variant == "flat-sheets"
    assert params.portable.split_mm == 900.0
    assert params.manufacturing.panel_material == "birch_ply"
    assert params.manufacturing.panel_thickness_mm == 6.0


def test_an_unknown_portable_variant_is_refused(tmp_path):
    p = _copy_def(tmp_path, _set("portable.variant", "triangles"))

    with pytest.raises(ConfigError) as info:
        config.load(p)

    assert "portable.variant" in str(info.value)


# ---------------------------------------------------------------------- the CLI
def test_cli_bad_yaml_leaves_no_run_dir(tmp_path, capsys):
    bad = tmp_path / "bad.yaml"
    bad.write_text("horn: [", encoding="utf-8")
    rc = cli.main([str(bad), "--out", str(tmp_path / "runs")])
    assert rc == 2
    assert not (tmp_path / "runs").exists()
    err = capsys.readouterr().err.strip().splitlines()
    assert len(err) == 1 and err[0].startswith("error:")


def test_cli_returns_1_when_a_stage_did_not_pass(tmp_path, monkeypatch, capsys):
    summary = {"run_id": "r", "best_folded": "u_fold", "best_overall": "folded_horn",
               "n_fold_candidates": 1, "report": "report.md", "viewer": "viewer.html",
               "stages": {"input_audit": {"status": "passed"},
                          "physical_feasibility": {"status": "blocked"}}}
    monkeypatch.setattr(cli, "run_pipeline", lambda *a, **k: summary)
    rc = cli.main([str(tmp_path / "definition.yaml"), "--out", str(tmp_path / "runs")])
    assert rc == 1
    out = capsys.readouterr().out
    assert "passed   input_audit" in out
    assert "blocked  physical_feasibility" in out


def test_the_cli_run_3d_flag_asks_for_the_3d_stage(tmp_path, monkeypatch, capsys):
    """`--run-3d` is the CLI's form of the app's Run 3-D check button.

    It is a limit like the others, so the pipeline's stage 10 reads it; without
    the flag the stage stays "not requested" and no minutes are spent.
    """
    summary = {"run_id": "r", "best_folded": "u_fold", "best_overall": "folded_horn",
               "n_fold_candidates": 1, "report": "report.md", "viewer": "viewer.html",
               "stages": {}}
    seen = {}

    def fake(definition, out_root=None, limits=None, progress=None):
        seen.update(limits=dict(limits or {}))
        return summary

    monkeypatch.setattr(cli, "run_pipeline", fake)
    assert cli.main([str(tmp_path / "definition.yaml"), "--run-3d", "--quiet"]) == 0
    assert seen["limits"]["run_3d"] is True
    assert cli.main([str(tmp_path / "definition.yaml"), "--quiet"]) == 0
    assert "run_3d" not in seen["limits"]


# -------------------------------------------------------------------- the advise
def test_advised_candidates_are_simulated_as_exponential():
    """The closed form is exponential-only, so the simulation must be too (P10)."""
    from hornflow import advise

    cand = advise.Candidate(fc=62.0, k_rm=0.81, depth=1.5, mouth_area=1.6,
                            mouth_width=1.6, mouth_height=1.0, fits=True)
    overrides = advise._candidate_overrides(cand, 1.6)
    assert overrides["horn.profile"] == "exponential"


# ------------------------------------------------- the amplifier and the DSP high-pass
def test_the_amplifier_voltage_and_the_dsp_highpass_load(tmp_path):
    p = _copy_def(tmp_path, lambda d: d["simulation"].update(
        amp_max_vrms=24.0, gate_band="passband",
        highpass={"fc_hz": 40.0, "order": 4, "type": "butterworth"}))
    params = config.load(p)
    assert params.simulation.gate_voltage == pytest.approx(24.0)
    assert params.simulation.highpass == {"fc_hz": 40.0, "order": 4,
                                          "type": "butterworth"}
    assert params.simulation.gate_band == "passband"
    # the driver file carries the data-sheet nominal load (inlined by _copy_def)
    assert params.driver.nominal_impedance == pytest.approx(4.0)


def test_the_gate_voltage_falls_back_to_the_simulation_voltage(tmp_path):
    params = config.load(_copy_def(
        tmp_path, lambda d: d["simulation"].pop("amp_max_vrms", None)))
    assert params.simulation.gate_voltage == pytest.approx(params.simulation.voltage)


@pytest.mark.parametrize("value,msg", [
    ({"fc_hz": 0, "order": 4, "type": "butterworth"}, "must be > 0"),
    ({"fc_hz": 40, "order": 2.5, "type": "butterworth"}, "whole number"),
    ({"fc_hz": 40, "order": 4, "type": "linkwitz"}, "must be 'butterworth'"),
    ({"fc_hz": 40, "order": 4}, "missing"),
    ({"fc_hz": 40, "order": 24, "type": "butterworth"}, "order must be 1 to 8"),
])
def test_a_bad_highpass_is_a_clean_error(tmp_path, value, msg):
    with pytest.raises(ConfigError, match=msg):
        config.load(_copy_def(tmp_path, _set("simulation.highpass", value)))


@pytest.mark.parametrize("path,value,msg", [
    ("simulation.amp_max_vrms", 0, "must be > 0"),
    ("simulation.amp_power_w", -1.0, "must be > 0"),
    ("simulation.gate_band", "octave", "gate_band must be"),
])
def test_a_bad_amplifier_setting_is_a_clean_error(tmp_path, path, value, msg):
    with pytest.raises(ConfigError, match=msg):
        config.load(_copy_def(tmp_path, _set(path, value)))


def test_an_unknown_highpass_key_is_rejected(tmp_path):
    hp = {"fc_hz": 40, "order": 4, "type": "butterworth", "fc": 60}
    with pytest.raises(ConfigError, match=r"unknown key 'simulation\.highpass\.fc'"):
        config.load(_copy_def(tmp_path, _set("simulation.highpass", hp)))


# ------------------------------------------------- the solid angle (HORN-262)
def test_half_space_is_the_legacy_spelling_of_the_solid_angle(tmp_path):
    """true -> 2 pi (half space), false -> 4 pi (free space); old files keep working."""
    for index, (value, angle) in enumerate(((True, 2.0 * math.pi), (False, 4.0 * math.pi))):
        path = _copy_def(tmp_path / f"case{index}", _set("simulation.half_space", value))
        assert config.load(path).simulation.solid_angle_sr == pytest.approx(angle)
    shipped = config.load(ROOT / "params" / EXAMPLE)      # no key: half space by default
    assert shipped.simulation.solid_angle_sr == pytest.approx(2.0 * math.pi)
    assert shipped.simulation.opening == pytest.approx(2.0)


def test_a_definition_gives_half_space_or_the_solid_angle_not_both(tmp_path):
    def edit(raw):
        raw["simulation"]["half_space"] = True
        raw["simulation"]["solid_angle_sr"] = 6.2831853

    with pytest.raises(ConfigError, match="half_space.*legacy spelling.*solid_angle_sr"):
        config.load(_copy_def(tmp_path, edit))


def test_the_solid_angle_is_checked_for_range(tmp_path):
    with pytest.raises(ConfigError, match=r"solid_angle_sr.*must be > 0"):
        config.load(_copy_def(tmp_path / "zero", _set("simulation.solid_angle_sr", 0.0)))
    with pytest.raises(ConfigError, match=r"<= 4 pi"):
        config.load(_copy_def(tmp_path / "over", _set("simulation.solid_angle_sr", 13.0)))


def test_a_sphere_termination_defaults_to_free_space(tmp_path):
    path = _copy_def(tmp_path, _set("simulation.mouth_termination", "sphere"))
    assert config.load(path).simulation.solid_angle_sr == pytest.approx(4.0 * math.pi)


def test_a_solid_angle_of_pi_is_the_quarter_space(tmp_path):
    path = _copy_def(tmp_path, _set("simulation.solid_angle_sr", 3.141592653589793))
    sim = config.load(path).simulation
    assert sim.opening == pytest.approx(1.0)
    assert sim.solid_angle_sr == pytest.approx(math.pi)


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
