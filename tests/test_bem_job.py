"""Heavy BEM solves on demand: one case, one point per job, one strict collect.

`tools/events/bem_job.py` is the module `bem.yml` runs and the same module the laptop
calls through `tools/task remote`.  Every solver call is injected in these tests, so no
BEM runs here.

Run:  python3 -m pytest tests/test_bem_job.py -q
"""

from __future__ import annotations

import json
import math
import subprocess
import sys
import time
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "events"))

import bem_job                                                           # noqa: E402

SHA = "c0ffee00" + "a" * 32


def _table():
    calls = []

    def measure():
        time.sleep(0.1)                      # wall_s must be a real interval
        calls.append(1)
        return {"elements": [1280], "frequencies": [52.0], "result": {"peak": 54.88}}

    return {"convergence": measure}, calls


def _write_point(out, case, frequency, *, sha=SHA, z=(1000.0, 500.0), p=None, **extra):
    """The file a solve job uploads, written here so collect can be tested without BEM."""
    record = {"case": case, "frequency": round(float(frequency), 3),
              "z_re": None if z is None else z[0], "z_im": None if z is None else z[1],
              "p_re": None if p is None else p[0], "p_im": None if p is None else p[1],
              "unknowns": 2580, "method": "dense LU", "seconds": 1.0,
              "measured_sha": sha}
    record.update(extra)
    target = Path(out) / case / f"{float(frequency):.3f}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(record), encoding="utf-8")
    return target


def test_an_unknown_command_is_refused_and_the_choices_are_named(capsys):
    assert bem_job.main("something", Path("/tmp/x"), table={}) == 2
    out = capsys.readouterr()
    for choice in bem_job.COMMANDS:
        assert choice in out.out + out.err


def test_the_summary_has_timing_and_counts(tmp_path):
    table, _calls = _table()
    code = bem_job.main("convergence", tmp_path, table=table, env={})
    assert code == 0
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert set(summary) >= {"command", "ref", "elements", "frequencies", "wall_s", "result"}
    assert summary["wall_s"] > 0
    assert summary["elements"] == [1280]


def test_the_step_summary_is_written_when_the_env_names_one(tmp_path):
    table, _calls = _table()
    step = tmp_path / "step.md"
    env = {"GITHUB_STEP_SUMMARY": str(step), "GITHUB_SHA": "abc123"}
    assert bem_job.main("convergence", tmp_path, table=table, env=env) == 0
    assert "| command | convergence |" in step.read_text(encoding="utf-8")
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["ref"] == "abc123"


def test_a_failing_command_is_a_non_zero_exit_with_a_summary(tmp_path):
    def boom():
        raise RuntimeError("the solver fell over")

    code = bem_job.main("convergence", tmp_path, table={"convergence": boom}, env={})
    assert code == 1
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert "the solver fell over" in summary["result"]["error"]


def test_the_plan_prints_one_matrix_entry_per_frequency(capsys):
    assert bem_job.main("plan", Path("/tmp/x"), case="pipe-20x32") == 0
    matrix = json.loads(capsys.readouterr().out)
    assert len(matrix["include"]) == 17
    assert matrix["include"][0]["frequency"] == 52.0
    assert matrix["include"][-1]["frequency"] == 56.0
    assert len(bem_job.case_frequencies("model-check")) == 24


def test_a_point_names_its_commit_and_carries_the_one_d_values(tmp_path):
    def measure(case, frequency, adapter):
        return {"z": complex(3.0, -4.0), "p": complex(2.0, 1.0), "elements": 10400,
                "extra": {"z_1d_re": 1.0, "z_1d_im": 0.0, "db": 1.5}}

    code = bem_job.main("point", tmp_path, case="model-check", frequency=63.224,
                        measure=measure, env={})

    assert code == 0
    record = json.loads((tmp_path / "model-check" / "63.224.json")
                        .read_text(encoding="utf-8"))
    assert record["case"] == "model-check"
    assert record["frequency"] == 63.224
    assert (record["z_re"], record["z_im"]) == (3.0, -4.0)
    assert (record["p_re"], record["p_im"]) == (2.0, 1.0)
    assert record["measured_sha"]
    assert record["z_1d_re"] == 1.0
    assert record["db"] == 1.5


def test_the_point_records_the_elements_the_solve_used(tmp_path):
    def measure(case, frequency, adapter):
        return {"z": complex(1.0, 0.0), "p": None, "elements": 33024}

    assert bem_job.main("point", tmp_path, case="pipe-32x64", frequency=52.0,
                        measure=measure, env={}) == 0
    record = json.loads((tmp_path / "pipe-32x64" / "52.000.json")
                        .read_text(encoding="utf-8"))
    assert record["elements"] == 33024


def test_collect_refuses_a_missing_point(tmp_path, capsys):
    for frequency in bem_job.case_frequencies("pipe-20x32")[:-1]:
        _write_point(tmp_path, "pipe-20x32", frequency)

    assert bem_job.main("collect", tmp_path, case="pipe-20x32", env={}) == 2

    out = capsys.readouterr().out
    assert "missing 1 of 17" in out
    assert "56" in out
    assert not (tmp_path / "summary.json").exists()


def test_collect_refuses_mixed_commits(tmp_path, capsys):
    for index, frequency in enumerate(bem_job.case_frequencies("pipe-20x32")):
        _write_point(tmp_path, "pipe-20x32", frequency,
                     sha=SHA if index else "deadbeef" + "b" * 32)

    assert bem_job.main("collect", tmp_path, case="pipe-20x32", env={}) == 2

    out = capsys.readouterr().out
    assert "mixed commits" in out
    assert SHA[:9] in out
    assert "deadbeef" in out


def test_collect_refuses_a_point_that_names_no_commit(tmp_path, capsys):
    for frequency in bem_job.case_frequencies("pipe-20x32"):
        _write_point(tmp_path, "pipe-20x32", frequency, sha="")

    assert bem_job.main("collect", tmp_path, case="pipe-20x32", env={}) == 2
    assert "names no commit" in capsys.readouterr().out


def test_collect_refuses_a_peak_at_the_sweep_edge(tmp_path, capsys):
    for frequency in bem_job.case_frequencies("pipe-20x32"):
        _write_point(tmp_path, "pipe-20x32", frequency, z=(frequency * 1000.0, 0.0))

    assert bem_job.main("collect", tmp_path, case="pipe-20x32", env={}) == 2

    out = capsys.readouterr().out
    assert "sweep edge" in out
    assert "widen the window" in out


def test_collect_fits_the_pipe_peak(tmp_path):
    for frequency in bem_job.case_frequencies("pipe-20x32"):
        magnitude = 1.0e6 - 1.0e5 * (frequency - 54.10) ** 2
        _write_point(tmp_path, "pipe-20x32", frequency, z=(magnitude, 0.0))

    assert bem_job.main("collect", tmp_path, case="pipe-20x32", env={}) == 0

    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["result"]["peak_hz"] == pytest.approx(54.10, abs=0.01)
    assert summary["result"]["expected_hz"] == 53.96
    assert summary["verdict"] == "pass"
    assert summary["measured_sha"] == SHA
    markdown = (tmp_path / "summary.md").read_text(encoding="utf-8")
    assert "dense LU" in markdown and "2580" in markdown


def test_model_check_fails_on_one_frequency_over_3_db(tmp_path, capsys):
    frequencies = bem_job.case_frequencies("model-check")
    for index, frequency in enumerate(frequencies):
        _write_point(tmp_path, "model-check", frequency,
                     db=3.5 if index == 11 else 1.0)

    assert bem_job.main("collect", tmp_path, case="model-check", env={}) == 0

    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["verdict"] == "fail"
    assert summary["result"]["failing_frequencies"] == [frequencies[11]]
    assert summary["result"]["worst_frequency"] == frequencies[11]
    assert summary["result"]["band_db"] == 3.0


def test_model_check_passes_when_every_frequency_is_inside_3_db(tmp_path):
    for frequency in bem_job.case_frequencies("model-check"):
        _write_point(tmp_path, "model-check", frequency, db=-2.9)

    assert bem_job.main("collect", tmp_path, case="model-check", env={}) == 0

    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["verdict"] == "pass"
    assert summary["result"]["worst_db"] == 2.9
    assert summary["result"]["failing_frequencies"] == []


def test_collect_records_the_ground_free_and_one_d_numbers(tmp_path):
    for frequency in bem_job.case_frequencies("ground-3.8"):
        _write_point(tmp_path, "ground-3.8", frequency, z=(3.0e5, 0.0), p=(3.0e2, 0.0),
                     free_z_re=2.7e5, free_z_im=0.0, free_p_re=2.7e2, free_p_im=0.0,
                     z_1d_re=3.3e5, z_1d_im=0.0, pq_1d=3.3e2)

    assert bem_job.main("collect", tmp_path, case="ground-3.8", env={}) == 0

    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["verdict"] == "recorded"
    assert summary["result"]["mean_spl_diff_db"] > 0.0
    assert summary["result"]["one_d_baseline"].startswith("the configured 1-D model")
    assert summary["result"]["furthest_above_frequency"] in summary["frequencies"]


def test_collect_records_the_wall_difference(tmp_path):
    for frequency in bem_job.case_frequencies("walls-120"):
        _write_point(tmp_path, "walls-120", frequency,
                     impedance_db=0.2, spl_db=0.1, wall_mm=120.0)

    assert bem_job.main("collect", tmp_path, case="walls-120", env={}) == 0

    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["result"]["worst_spl_db"] == 0.1
    assert summary["verdict"] == "pass"



class _Gh:
    """gh as the tool calls it: a dispatch creates a run, watch reads it out."""

    def __init__(self, rows=None, watch=0):
        self.rows = list(rows or [])
        self.watch_code = watch
        self.calls = []

    def __call__(self, args):
        self.calls.append(list(args))
        if args[:2] == ["workflow", "run"]:
            self.rows.insert(0, {"databaseId": 7, "status": "queued", "conclusion": ""})
            return 0, "", ""
        if args[:2] == ["run", "list"]:
            return 0, json.dumps(self.rows), ""
        if args[:2] == ["run", "watch"]:
            return self.watch_code, "", ""
        if args[:2] in (["run", "download"], ["run", "view"]):
            return 0, "", ""
        return 1, "", "unexpected"


def test_remote_refuses_an_unknown_case():
    gh = _Gh()
    assert bem_job.remote("not-a-case", gh=gh, env={}) == 2
    assert gh.calls == []


def test_remote_dispatches_from_the_requested_ref():
    """`--ref` on the dispatch is what makes the run's head branch the measured one."""
    gh = _Gh()

    code = bem_job.remote("walls-120", ref="fix/HORN-142-bem-solid-plug", gh=gh, env={},
                          out_dir=Path("/tmp/x"), sleep=lambda seconds: None)

    assert code == 0
    runs = [call for call in gh.calls if call[:2] == ["workflow", "run"]]
    assert runs == [["workflow", "run", "bem.yml",
                     "--ref", "fix/HORN-142-bem-solid-plug",
                     "-f", "case=walls-120",
                     "-f", "ref=fix/HORN-142-bem-solid-plug"]], gh.calls
    watched = [call for call in gh.calls if call[:2] == ["run", "watch"]]
    assert watched and watched[0][2] == "7", gh.calls
    assert "--exit-status" in watched[0]


def test_remote_refuses_a_branch_ref_for_a_record_case():
    """This repository squash-merges: a branch run names a commit main never has.

    Main's own test job refused exactly that (run 47069987934), so the tool refuses it
    first and names the two ways out: dispatch from main, or label it a diagnostic.
    """
    gh = _Gh()
    code = bem_job.remote("sphere", ref="feat/HORN-142-badge-split", gh=gh, env={},
                          out_dir=Path("/tmp/x"), sleep=lambda seconds: None)
    assert code == 2
    assert not [call for call in gh.calls if call[:2] == ["workflow", "run"]], gh.calls


def test_remote_labels_a_branch_run_a_diagnostic_when_asked(tmp_path):
    gh = _Gh()
    code = bem_job.remote("sphere", ref="feat/HORN-142-badge-split", diagnostic=True,
                          gh=gh, env={}, out_dir=tmp_path, sleep=lambda seconds: None)
    assert code == 0
    runs = [call for call in gh.calls if call[:2] == ["workflow", "run"]]
    assert "diagnostic=true" in runs[0], runs[0]


def test_a_diagnostic_summary_says_it_is_not_a_record(tmp_path):
    """A run labelled a diagnostic can never be read as a record row."""
    for frequency, percent in zip(bem_job.case_frequencies("sphere"), (0.4, 0.5)):
        _write_point(tmp_path, "sphere", frequency, z=None, percent=percent,
                     diagnostic=True)
    assert bem_job.main("collect", tmp_path, case="sphere", env={}) == 0
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["diagnostic"] is True
    markdown = (tmp_path / "summary.md").read_text(encoding="utf-8")
    assert "diagnostic: True (not a record)" in markdown


def test_remote_dispatches_from_main_by_default():
    gh = _Gh()

    bem_job.remote("model-check", gh=gh, env={}, out_dir=Path("/tmp/x"),
                   sleep=lambda seconds: None)

    runs = [call for call in gh.calls if call[:2] == ["workflow", "run"]]
    assert runs[0][:5] == ["workflow", "run", "bem.yml", "--ref", "main"]
    assert "ref=" not in " ".join(runs[0])


def test_remote_refuses_while_another_run_is_in_flight():
    """`gh workflow run` returns no id, so two in flight cannot be told apart."""
    gh = _Gh([{"databaseId": 9, "status": "in_progress", "conclusion": ""}])

    code = bem_job.remote("pipe-20x32", gh=gh, env={}, out_dir=Path("/tmp/x"),
                          sleep=lambda seconds: None)

    assert code == 1
    assert not [call for call in gh.calls if call[:2] == ["workflow", "run"]], gh.calls


def test_remote_refuses_a_run_that_did_not_finish_green():
    """A refused collect (a missing point) is not a result to download."""
    gh = _Gh(watch=1)

    code = bem_job.remote("pipe-20x32", gh=gh, env={}, out_dir=Path("/tmp/x"),
                          sleep=lambda seconds: None)

    assert code == 1
    assert ["run", "view", "7", "--log-failed"] in gh.calls


def test_the_pipe_command_is_the_oracle_at_both_levels(tmp_path, monkeypatch):
    import hornflow.bem_validate as bv

    def fake_oracle(**_kwargs):
        return {"expected_hz": 53.96, "tolerance": 0.03, "pass": True,
                "levels": [{"sides_per_ring": 20, "stations": 32, "elements": 10400,
                            "peak_hz": 54.56, "error_pct": 1.11, "within": True},
                           {"sides_per_ring": 32, "stations": 64, "elements": 33024,
                            "peak_hz": 53.49, "error_pct": -0.87, "within": True}]}

    monkeypatch.setattr(bv, "pipe_oracle", fake_oracle)

    assert bem_job.main("pipe", tmp_path, env={}) == 0

    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["elements"] == [10400, 33024]
    assert summary["result"]["expected_hz"] == 53.96
    assert summary["result"]["pass"] is True


def test_the_plan_needs_no_third_party_import(monkeypatch):
    """The plan job prints the matrix before pip runs, so naming it needs no numpy."""
    monkeypatch.setitem(sys.modules, "numpy", None)
    assert bem_job.case_frequencies("model-check")[0] == 60.0
    assert len(bem_job.case_frequencies("ground-3.8")) == 24
    assert bem_job.case_frequencies("walls-120")[-1] == 200.0
    assert bem_job.case_frequencies("piston-cap")[-1] == 363.934
    assert bem_job.case_frequencies("signal-3.8")[0] == 60.0
    assert bem_job.case_frequencies("mouth-ground")[0] == 50.0
    assert len(bem_job.case_frequencies("mouth-ground")) == 32
    # The 3-D check is the mouth check's own grid: 32 points, 50 to 200 Hz.
    assert bem_job.case_frequencies("jbl-stage") == \
        bem_job.case_frequencies("mouth-ground")


def test_the_pipe_cases_measure_the_oracle_mesh_levels():
    """The case name says the level: 20 x 32 is the 20-segment ring, k=5, not k=20."""
    import hornflow.bem_validate as bv

    levels = {row["k"]: row["stations"] for row in bv.PIPE_ORACLE_LEVELS}
    assert bem_job.PIPE_LEVELS == {"pipe-20x32": (5, 32), "pipe-32x64": (8, 64)}
    assert bem_job.PIPE_LEVELS["pipe-20x32"] == (min(levels), levels[min(levels)])
    assert bem_job.PIPE_LEVELS["pipe-32x64"] == (max(levels), levels[max(levels)])


def test_the_workflow_has_plan_solve_collect_and_a_350_minute_limit():
    """One job per frequency, one collect that runs even when a solve died."""
    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "bem.yml")
                        .read_text(encoding="utf-8"))
    triggers = wf.get("on") or wf.get(True)
    assert "workflow_dispatch" in triggers
    inputs = triggers["workflow_dispatch"]["inputs"]
    assert set(inputs["case"]["options"]) == set(bem_job.CASES)
    assert inputs["diagnostic"]["type"] == "boolean"
    assert inputs["diagnostic"]["default"] is False
    jobs = wf["jobs"]
    assert set(jobs) == {"plan", "solve", "collect"}
    strategy = jobs["solve"]["strategy"]
    assert strategy["matrix"] == "${{ fromJSON(needs.plan.outputs.matrix) }}"
    assert strategy["max-parallel"] == 20
    assert strategy["fail-fast"] is False
    assert jobs["solve"]["timeout-minutes"] == 350
    assert jobs["plan"]["outputs"]["matrix"] == "${{ steps.plan.outputs.matrix }}"
    assert jobs["collect"]["needs"] == ["plan", "solve"]
    assert jobs["collect"]["if"] == "always()"
    text = json.dumps(jobs)
    for command in ("bem_job.py point", "bem_job.py collect", "bem_job.py plan",
                    "bem_job.py stage-point", "bem_job.py stage-collect"):
        assert command in text
    assert "upload-artifact" in text and "download-artifact" in text


def test_the_stage_case_fans_out_one_job_per_point_like_the_others():
    """`jbl-stage` plans the mouth check's 32 points and solves one job per point."""
    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "bem.yml")
                        .read_text(encoding="utf-8"))
    jobs = wf["jobs"]
    frequencies = bem_job.case_frequencies(bem_job.STAGE_CASE)
    assert frequencies == bem_job.case_frequencies(bem_job.MOUTH_CASE)
    assert len(frequencies) == 32
    assert frequencies[0] == 50.0 and frequencies[-1] == 200.0
    assert "if" not in jobs["plan"] and "if" not in jobs["solve"]
    assert jobs["collect"]["if"] == "always()"
    plan = json.dumps(jobs["plan"])
    assert "bem-plan-jbl-stage-${{ github.run_id }}" in plan
    assert "plan.json" in plan
    solve = json.dumps(jobs["solve"])
    assert "bem_job.py stage-point" in solve
    assert "${{ inputs.definition }}" in solve
    assert "${{ matrix.frequency }}" in solve
    collect = json.dumps(jobs["collect"])
    assert "bem_job.py stage-collect" in collect
    assert "${{ inputs.definition }}" in collect
    # The host downloads bem-stage-<run id> and reads three_d.json wherever the
    # archive puts it, so the split collect keeps that name and that file.
    assert "bem-stage-${{ github.run_id }}" in collect
    assert "three_d.json" in collect
    # The badge asks git which commit each oracle was measured on, so collect
    # reads the whole history instead of a shallow clone.
    assert jobs["collect"]["steps"][0]["with"]["fetch-depth"] == 0

def _fake_run(frequency, *, points=5, ground=True):
    """One measured frequency of the stage, small enough for a test."""
    import numpy as np
    from hornflow.physics.solvers.base import SimulationRun

    return SimulationRun(
        candidate_id="cand", architecture_id="arch", solver="bempp",
        solver_version="0.4.2", fidelity="BEM_SIMULATION",
        frequency_hz=np.array([float(frequency)]), drive_voltage_v=2.83,
        spl_db=np.array([95.0]), impedance_real_ohm=np.array([10.0]),
        impedance_imag_ohm=np.array([2.0]), excursion_rms_m=np.array([1e-4]),
        phase_deg=np.array([3.0]), z_throat=np.array([complex(10.0, 2.0)]),
        p_obs=np.full((1, points), complex(1.0, 0.5)),
        mesh_sha256="m" * 64, n_elements=100, max_edge_over_lambda=0.2,
        formulation="single layer",
        radiation_condition=("ground, image mesh" if ground else "free-standing"),
        observation_points=[[0.0, 0.0, 0.0]] * points, c=343.0, rho=1.2,
        settings_hash="settings")


class _StageDesign:
    """The design the split jobs rebuild: plan, record and its two blocks."""

    def __init__(self):
        self.state = type("State", (), {"validation": {"design": {"geometry_sha256": "geometry"}},
                                        "run": {"inputs": {"driver_sha256": "driver"}}})()

    def three_d_plan(self, frequencies):
        return {"field": {}, "event": {}, "points": []}, list(frequencies)

    def three_d_record(self, cases, plan):
        ground = cases["ground"]
        self.cases = cases
        self.state.validation["field"] = {"available": True, "label": "field"}
        self.state.validation["event"] = {"available": True, "label": "event"}
        return {"status": "passed", "band_points": int(len(ground.frequency_hz)),
                "state": "BEM_UNVALIDATED", "badge": "3-D BEM, not validated",
                "cases": {name: {} for name in cases},
                "comparison": {"band_hz": [50.0, 200.0]}}


def _stage_solve():
    def solve(design, plan, frequency):
        return ({"ground": _fake_run(frequency, ground=True),
                 "free": _fake_run(frequency, ground=False)}, None)
    return solve


def test_a_stage_point_writes_the_two_cases_for_one_frequency(tmp_path):
    """One solve job's file: both placements at its own frequency, and its design."""
    design = _StageDesign()
    code, payload = bem_job.stage_point(
        "params/horn_jbl_1200b.yaml", 80.0, tmp_path, design=design,
        solve=_stage_solve())
    assert code == 0
    assert payload["frequency"] == 80.0
    assert payload["definition"] == "params/horn_jbl_1200b.yaml"
    assert payload["ground"]["frequency_hz"] == [80.0]
    assert payload["free"]["p_obs_shape"] == [1, 5]
    assert payload["design_sha256"] == bem_job._file_sha256(
        ROOT / "params" / "horn_jbl_1200b.yaml")
    assert payload["driver_sha256"] == "driver"
    assert payload["geometry_sha256"] == "geometry"
    written = json.loads((tmp_path / "jbl-stage" / "80.000.json")
                         .read_text(encoding="utf-8"))
    assert written["ground"]["solver"] == "bempp"


def test_a_stage_collect_merges_the_32_points_and_writes_three_d(tmp_path):
    """Collect reconstructs the two runs in band order and writes the artifact."""
    design = _StageDesign()
    for frequency in bem_job.case_frequencies(bem_job.STAGE_CASE):
        bem_job.stage_point("params/horn_jbl_1200b.yaml", frequency, tmp_path,
                            design=design, solve=_stage_solve())
    code, payload = bem_job.stage_collect(
        "params/horn_jbl_1200b.yaml", tmp_path, design=design,
        env={"GITHUB_RUN_ID": "9", "GITHUB_SHA": "abc"},
        now="2026-12-13T10:10:00+00:00")
    assert code == 0
    assert payload["points"] == 32
    assert payload["three_d"]["status"] == "passed"
    assert payload["three_d"]["band_points"] == 32
    assert payload["field"]["available"] is True
    assert payload["event"]["available"] is True
    assert payload["inputs"]["driver_sha256"] == "driver"
    written = json.loads((tmp_path / "three_d.json").read_text(encoding="utf-8"))
    assert written["points"] == 32
    assert written["design_sha256"] == bem_job._file_sha256(
        ROOT / "params" / "horn_jbl_1200b.yaml")


def test_a_stage_collect_refuses_a_gap_in_the_grid(tmp_path):
    design = _StageDesign()
    for frequency in bem_job.case_frequencies(bem_job.STAGE_CASE)[:-1]:
        bem_job.stage_point("params/horn_jbl_1200b.yaml", frequency, tmp_path,
                            design=design, solve=_stage_solve())
    with pytest.raises(bem_job.Refused) as caught:
        bem_job.stage_collect("params/horn_jbl_1200b.yaml", tmp_path, design=design)
    assert "missing 1 of 32 points" in str(caught.value)


@pytest.mark.parametrize("key", ["driver_sha256", "geometry_sha256"])
def test_a_stage_collect_refuses_points_from_different_inputs(tmp_path, key):
    design = _StageDesign()
    for frequency in bem_job.case_frequencies(bem_job.STAGE_CASE):
        bem_job.stage_point("params/horn_jbl_1200b.yaml", frequency, tmp_path,
                            design=design, solve=_stage_solve())
    target = next((tmp_path / "jbl-stage").glob("*.json"))
    point = json.loads(target.read_text(encoding="utf-8"))
    point[key] = "different"
    target.write_text(json.dumps(point), encoding="utf-8")
    with pytest.raises(bem_job.Refused, match="different"):
        bem_job.stage_collect("params/horn_jbl_1200b.yaml", tmp_path, design=design)


@pytest.mark.parametrize("key", ["driver_sha256", "geometry_sha256"])
def test_a_stage_collect_refuses_unknown_inputs_on_both_sides(tmp_path, key):
    design = _StageDesign()
    if key == "driver_sha256":
        design.state.run["inputs"][key] = None
    else:
        design.state.validation["design"][key] = None
    for frequency in bem_job.case_frequencies(bem_job.STAGE_CASE):
        bem_job.stage_point("params/horn_jbl_1200b.yaml", frequency, tmp_path,
                            design=design, solve=_stage_solve())
    with pytest.raises(bem_job.Refused, match="different or unknown|different geometry"):
        bem_job.stage_collect("params/horn_jbl_1200b.yaml", tmp_path, design=design)


def test_a_stage_collect_refuses_a_point_at_a_different_drive(tmp_path):
    design = _StageDesign()
    for frequency in bem_job.case_frequencies(bem_job.STAGE_CASE):
        bem_job.stage_point("params/horn_jbl_1200b.yaml", frequency, tmp_path,
                            design=design, solve=_stage_solve())
    target = next((tmp_path / "jbl-stage").glob("*.json"))
    point = json.loads(target.read_text(encoding="utf-8"))
    point["ground"]["drive_voltage_v"] = 24.0
    target.write_text(json.dumps(point), encoding="utf-8")
    with pytest.raises(bem_job.Refused, match="drive_voltage_v"):
        bem_job.stage_collect("params/horn_jbl_1200b.yaml", tmp_path, design=design)


def test_a_stage_collect_times_the_fan_out_from_the_plans_start(tmp_path):
    """The duration the button prints is plan start to collect end, not a promise."""
    design = _StageDesign()
    plan_dir = tmp_path / "bem-plan-jbl-stage-9"
    plan_dir.mkdir()
    (plan_dir / "plan.json").write_text(json.dumps({
        "case": "jbl-stage", "started_utc": "2026-12-13T10:00:00+00:00",
        "points": 32}), encoding="utf-8")
    for frequency in bem_job.case_frequencies(bem_job.STAGE_CASE):
        bem_job.stage_point("params/horn_jbl_1200b.yaml", frequency, tmp_path,
                            design=design, solve=_stage_solve())
    _code, payload = bem_job.stage_collect(
        "params/horn_jbl_1200b.yaml", tmp_path, design=design,
        now="2026-12-13T10:10:00+00:00")
    assert payload["seconds"] == 600.0




def test_the_exact_oracles_are_their_own_cases_with_their_own_bands():
    """Each exact oracle is measured and judged on its own, against a closed-form answer."""
    assert bem_job.case_frequencies("sphere") == [60.0, 200.0]
    assert bem_job.case_frequencies("monopole") == [60.0, 120.0]
    assert bem_job.case_frequencies("piston") == [84.0, 210.0, 420.0]
    closed = bem_job.case_frequencies("pipe-closed")
    assert closed[0] == 113.0 and closed[-1] == 117.0 and len(closed) == 9
    for case in ("sphere", "monopole", "piston", "pipe-closed"):
        assert case in bem_job.CASES
        assert case in bem_job.POINT_TABLE and case in bem_job.JUDGE


def test_the_cap_case_is_the_four_ka_rows():
    """The replacement gate oracle: ka 0.2, 0.5, 1.0 and 2.0 on the 0.3 m sphere."""
    import hornflow.bem_validate as bv

    expected = [round(bv.cap_frequency(ka), 3) for ka in bv.CAP_KA]
    assert bv.CAP_KA == (0.2, 0.5, 1.0, 2.0)
    assert bem_job.case_frequencies("piston-cap") == expected
    assert (bem_job.CAP_DB, bem_job.CAP_PHASE_DEG) == (bv.CAP_DB, bv.CAP_PHASE_DEG)
    assert "piston-cap" in bem_job.CASES and "piston-cap" in bem_job.RECORD_CASES
    assert "piston-cap" in bem_job.POINT_TABLE and "piston-cap" in bem_job.JUDGE


def test_the_cap_case_fails_on_one_ka_and_names_it(tmp_path):
    """2 dB and 10 degrees per row, and the failing row is named by frequency."""
    frequencies = bem_job.case_frequencies("piston-cap")
    for frequency, (db, phase) in zip(frequencies,
                                      ((0.5, 1.0), (-1.0, 9.0), (0.2, 10.5), (0.0, 2.0))):
        _write_point(tmp_path, "piston-cap", frequency, z=(1.0, 0.0),
                     db=db, phase_deg=phase, ka=round(frequency * 2.0 * math.pi * 0.3 / 343.0, 3))
    assert bem_job.main("collect", tmp_path, case="piston-cap", env={}) == 0
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["verdict"] == "fail"
    assert summary["result"]["failing_frequencies"] == [frequencies[2]]
    assert summary["result"]["band_db"] == 2.0
    assert summary["result"]["band_phase_deg"] == 10.0


def test_the_closed_pipe_judges_the_peak_against_c_over_two_l(tmp_path):
    """The interior problem has no end correction, so c / 2L is the whole expectation."""
    import hornflow.bem_validate as bv

    length = bv.pipe_length_from_mesh(bv.pipe_cavity_mesh(
        k=bem_job.CLOSED_PIPE_K, stations=bem_job.CLOSED_PIPE_STATIONS))
    expected = bv.C_AIR / (2.0 * length)
    peak = expected
    for frequency in bem_job.case_frequencies("pipe-closed"):
        magnitude = 1.0e5 / (1.0 + ((frequency - peak) / 0.5) ** 2)
        _write_point(tmp_path, "pipe-closed", frequency, z=(magnitude, 0.0))

    assert bem_job.main("collect", tmp_path, case="pipe-closed", env={}) == 0
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["verdict"] == "pass"
    assert summary["result"]["expected_hz"] == pytest.approx(114.41, abs=0.01)
    assert summary["result"]["peak_hz"] == pytest.approx(peak, abs=0.1)


def test_the_sphere_case_fails_above_two_percent_and_names_the_frequency(tmp_path):
    for frequency, percent in zip(bem_job.case_frequencies("sphere"), (1.0, 2.5)):
        _write_point(tmp_path, "sphere", frequency, z=None, percent=percent)
    assert bem_job.main("collect", tmp_path, case="sphere", env={}) == 0
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["verdict"] == "fail"
    assert summary["result"]["failing_frequencies"] == [200.0]
    assert summary["result"]["worst_percent"] == 2.5


def test_the_monopole_and_the_piston_hold_their_own_bands(tmp_path):
    for frequency, db in zip(bem_job.case_frequencies("monopole"), (0.2, -0.4)):
        _write_point(tmp_path, "monopole", frequency, z=None, db=db)
    assert bem_job.main("collect", tmp_path, case="monopole", env={}) == 0
    monopole = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert monopole["verdict"] == "pass" and monopole["result"]["worst_db"] == 0.4

    for frequency, (db, phase) in zip(bem_job.case_frequencies("piston"),
                                      ((0.5, 1.0), (-1.0, 9.0), (0.2, 11.0))):
        _write_point(tmp_path, "piston", frequency, z=(1.0, 0.0), db=db, phase_deg=phase)
    assert bem_job.main("collect", tmp_path, case="piston", env={}) == 0
    piston = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert piston["verdict"] == "fail"
    assert piston["result"]["failing_frequencies"] == [420.0]



def test_the_diagnostic_case_is_the_one_the_issue_names():
    """mc-level2 is 10 304 elements on the three frequencies the model check failed on."""
    assert bem_job.case_frequencies("mc-level2") == [91.206, 96.107, 101.272]
    assert bem_job.DIAGNOSTIC_SIDES == {"mc-level2": 8}
    assert bem_job.CASE_FORMULATION["mc-level2"] == "single layer"


def test_diagnostic_collect_never_writes_a_d1_verdict(tmp_path, capsys):
    """A diagnostic has numbers, no band and no verdict: it must not read as a gate."""
    for frequency, db in zip(bem_job.case_frequencies("mc-level2"), (-5.2, -4.9, -5.0)):
        _write_point(tmp_path, "mc-level2", frequency, db=db, elements=10304,
                     formulation="single layer")

    assert bem_job.main("collect", tmp_path, case="mc-level2", env={}) == 0

    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["diagnostic"] is True
    assert summary["result"]["diagnostic"] is True
    assert summary["result"]["band_db"] is None
    assert summary["verdict"] == "diagnostic"
    assert summary["verdict"] not in ("pass", "fail")
    assert "failing_frequencies" not in summary["result"]
    markdown = (tmp_path / "summary.md").read_text(encoding="utf-8")
    assert "diagnostic: True" in markdown and "single layer" in markdown
    assert "pass" not in markdown.split("verdict:")[1].split("\n")[0]


def test_the_piston_case_drives_one_plate_not_a_breathing_lens():
    """A piston in a rigid baffle is the two-sided disk moving as one plate.

    +v on one face and -v on the other leaves the mid-plane with no normal velocity,
    which is the baffle.  Driven outward instead (a breathing lens) the 6 mm gap
    between the faces fills, and the first run of this oracle measured the gap:
    +66.97 dB against Rayleigh on run 47065447330.
    """
    import hornflow.bem_validate as bv
    from hornflow.physics.solvers import bempp as adapter

    built = bv.piston_mesh()
    face = math.pi * built.meta["radius_m"] ** 2
    values, ids, area = adapter._plate_drive(built, 84.0, bv.RHO_AIR, 1.0,
                                             "throat", "back")
    assert area == pytest.approx(face, rel=0.005)        # the 48-gon, below pi a^2
    assert len(ids) == built.meta["segments"] + 1        # the driven face: rim + centre
    tags = [tri[3] for tri in built.tris]
    throat = [value for tag, value in zip(tags, values) if tag == 1]
    back = [value for tag, value in zip(tags, values) if tag == 3]
    rim = [value for tag, value in zip(tags, values) if tag == 2]
    assert throat and back and rim
    assert all(value == pytest.approx(throat[0]) for value in throat)
    assert all(value == pytest.approx(-throat[0]) for value in back)
    assert all(value == 0.0 for value in rim)
    want = 2.0 * math.pi * 84.0 * bv.RHO_AIR * (1.0 / area)
    assert abs(throat[0]) == pytest.approx(want)


def test_the_cli_carries_the_flag_and_the_refusal(capsys):
    """`tools/task remote sphere --ref <branch>` reaches the guard with no gh call."""
    assert bem_job._cli(["--remote", "sphere", "--ref", "feat/x"]) == 2
    err = capsys.readouterr().err
    assert "record case" in err and "--diagnostic" in err


def test_the_plan_command_imports_without_the_solver_dependencies():
    """`plan` runs on a bare runner, so importing the cases must not need numpy.

    The split put the oracle imports at module scope once and the bem.yml plan job
    died on "No module named 'numpy'" (run 48539908410).  Every physics import lives
    inside the function that solves, so the light commands stay light (HORN-194).
    """
    script = (
        "import sys\n"
        "class Block:\n"
        "    def find_spec(self, name, path=None, target=None):\n"
        "        if name.split('.')[0] in ('numpy', 'scipy', 'bempp_cl'):\n"
        "            raise ImportError('blocked: ' + name)\n"
        "        return None\n"
        "sys.meta_path.insert(0, Block())\n"
        "sys.path[:0] = [%r, %r]\n"
        "import bem_job\n"
        "print(round(bem_job.case_frequencies('sphere')[0], 1))\n"
    ) % (str(ROOT / "tools" / "events"), str(ROOT))

    done = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)

    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "60.0"


def test_a_stage_collect_accepts_the_two_body_mesh_orders(tmp_path):
    """The jobs build the same body in either order; the collect keeps the first hash."""
    design = _StageDesign()
    frequencies = bem_job.case_frequencies(bem_job.STAGE_CASE)
    for frequency in frequencies:
        bem_job.stage_point("params/horn_jbl_1200b.yaml", frequency, tmp_path,
                            design=design, solve=_stage_solve())
    target = tmp_path / "jbl-stage" / f"{frequencies[-1]:.3f}.json"
    payload = json.loads(target.read_text(encoding="utf-8"))
    other = "f" * 64
    payload["ground"]["mesh_sha256"] = other
    payload["free"]["mesh_sha256"] = other
    target.write_text(json.dumps(payload), encoding="utf-8")

    code, out = bem_job.stage_collect("params/horn_jbl_1200b.yaml", tmp_path,
                                      design=design)
    assert code == 0
    assert out["three_d"]["status"] == "passed"
    first = _fake_run(frequencies[0], ground=True).to_dict()["mesh_sha256"]
    assert design.cases["ground"].mesh_sha256 == first
