"""Heavy BEM solves on demand: one command, one summary, one artifact.

`tools/events/bem_job.py` is the job `bem.yml` runs and the same module the laptop
calls through `tools/task remote`.  The four commands map to the measurement
functions the 3-D work already exposes; nothing is guessed and nothing is merged.
Every solver call is injected in these tests, so no BEM runs here.

Run:  python3 -m pytest tests/test_bem_job.py -q
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "events"))

import bem_job                                                           # noqa: E402


def _table():
    calls = []

    def measure(frequency=None, sides=None):
        time.sleep(0.1)                      # wall_s must be a real interval
        calls.append({"frequency": frequency, "sides": sides})
        return {"elements": [1280, 2580], "frequencies": [52.0, 55.0],
                "result": {"peak": 55.86}, "verdict": "fail"}

    return {"convergence": measure, "validate": lambda: measure(60.0, [1])}, calls


def test_an_unknown_command_is_refused_and_the_choices_are_named(capsys):
    assert bem_job.main("something", Path("/tmp/x"), table={}) == 2
    out = capsys.readouterr()
    for choice in ("validate", "convergence", "irregular", "jbl-default"):
        assert choice in out.out + out.err


def test_the_summary_has_timing_and_counts(tmp_path):
    table, _calls = _table()
    code = bem_job.main("convergence", tmp_path, table=table, env={})
    assert code == 0
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert set(summary) >= {"command", "ref", "elements", "frequencies", "wall_s",
                            "result"}
    assert summary["command"] == "convergence"
    assert summary["wall_s"] > 0
    assert summary["elements"] == [1280, 2580]
    assert summary["frequencies"] == [52.0, 55.0]


def test_the_step_summary_is_written_when_the_env_names_one(tmp_path):
    table, _calls = _table()
    step = tmp_path / "step.md"
    env = {"GITHUB_STEP_SUMMARY": str(step), "GITHUB_SHA": "abc123"}
    assert bem_job.main("validate", tmp_path, table=table, env=env) == 0
    text = step.read_text(encoding="utf-8")
    assert "| command | validate |" in text
    assert "55.86" in text
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["ref"] == "abc123"


def test_a_failing_command_is_a_non_zero_exit_with_a_summary(tmp_path):
    def boom():
        raise RuntimeError("the solver fell over")

    code = bem_job.main("validate", tmp_path, table={"validate": boom}, env={})
    assert code == 1
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert "the solver fell over" in summary["result"]["error"]


class _Gh:
    def __init__(self, states):
        self.states = list(states)
        self.calls = []
        self.looked = False

    def __call__(self, args):
        self.calls.append(list(args))
        if args[:2] == ["workflow", "run"]:
            return 0, "", ""
        if args[:2] == ["run", "list"]:
            if not self.looked:
                # the pre-dispatch look: nothing running yet
                self.looked = True
                return 0, json.dumps([{"databaseId": 6, "status": "completed",
                                       "conclusion": "success"}]), ""
            state = self.states.pop(0) if len(self.states) > 1 else self.states[0]
            return 0, json.dumps([state]), ""
        if args[:2] == ["run", "download"]:
            return 0, "", ""
        return 1, "", "unexpected"


def test_remote_refuses_an_unknown_command():
    gh = _Gh([])
    assert bem_job.remote("nothing", gh=gh, env={}) == 2
    assert gh.calls == []


def test_remote_polls_then_downloads_the_artifact(tmp_path):
    gh = _Gh([{"databaseId": 42, "status": "in_progress", "conclusion": ""},
              {"databaseId": 42, "status": "completed", "conclusion": "success"}])
    out = tmp_path / "remote"
    code = bem_job.remote("validate", gh=gh, env={"GITHUB_REPOSITORY": "o/r"},
                          out_dir=out, sleep=lambda seconds: None)
    assert code == 0
    polls = [call for call in gh.calls if call[:2] == ["run", "list"]]
    assert len(polls) == 3, polls          # the pre-dispatch look, then two polls
    downloads = [call for call in gh.calls if call[:2] == ["run", "download"]]
    assert downloads and downloads[0][2] == "42"
    assert str(out / "42") in downloads[0]


def test_remote_reports_a_failed_run_as_non_zero():
    gh = _Gh([{"databaseId": 7, "status": "completed", "conclusion": "failure"}])
    code = bem_job.remote("validate", gh=gh, env={}, out_dir=Path("/tmp/x"),
                          sleep=lambda seconds: None)
    assert code == 1


def test_validate_carries_the_stage_a_table_and_the_wall_sensitivity(tmp_path, monkeypatch):
    """One validate job: the 24-frequency gate, the cross-check and the wall rows."""
    import hornflow.bem_validate as bv

    monkeypatch.setattr(bv, "solver_check", lambda **kwargs: {
        "frequency": [60.0], "elements": [5104], "seconds": [1.0],
        "worst": {"z_db": 15.46}, "verdict": "outside", "controls": {}})
    monkeypatch.setattr(bv, "stage_a", lambda **kwargs: {
        "rows": [{"frequency": 60.0, "z_db": -1.0, "pq_db": 0.5}],
        "worst": {"z_db": 1.0, "pq_db": 0.5}, "verdict": "inside"})
    monkeypatch.setattr(bv, "wall_sensitivity",
                        lambda freqs, walls=(): [{"frequency": 60.0,
                                                  "impedance_db": 0.1,
                                                  "spl_db": 0.2}])

    code = bem_job.main("validate", tmp_path)

    assert code == 0
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["frequencies"] == [60.0]
    assert summary["result"]["stage_a"]["verdict"] == "inside"
    assert set(summary["result"]["wall_sensitivity"]) == {"80_against_120",
                                                          "80_against_160"}
    assert summary["result"]["wall_sensitivity"]["80_against_160"][0]["spl_db"] == 0.2


def test_the_summary_records_the_commit_it_measured(tmp_path, monkeypatch):
    """A number without the commit it was measured on cannot be placed."""
    monkeypatch.setattr(bem_job, "_measured_sha", lambda: "abc123def456")

    assert bem_job.main("convergence", tmp_path,
                        table={"convergence": lambda: {"elements": [1],
                                                       "frequencies": [],
                                                       "result": {}}}) == 0

    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["measured_sha"] == "abc123def456"


def test_remote_dispatches_from_the_ref_it_measures():
    """`--ref` on the dispatch is what makes the run's head branch the measured one."""
    gh = _Gh([{"databaseId": 7, "status": "completed", "conclusion": "success"}])

    code = bem_job.remote("validate", ref="fix/HORN-142-bem-solid-plug", gh=gh,
                          env={}, out_dir=Path("/tmp/x"),
                          sleep=lambda seconds: None)

    assert code == 0
    runs = [call for call in gh.calls if call[:2] == ["workflow", "run"]]
    assert runs == [["workflow", "run", "bem.yml",
                     "--ref", "fix/HORN-142-bem-solid-plug",
                     "-f", "command=validate",
                     "-f", "ref=fix/HORN-142-bem-solid-plug"]], gh.calls


def test_remote_refuses_while_another_run_is_in_flight():
    """`gh workflow run` returns no id, so two in flight cannot be told apart."""
    gh = _Gh([{"databaseId": 9, "status": "in_progress", "conclusion": ""}])
    gh.looked = True                 # the pre-dispatch look is the one that sees it

    code = bem_job.remote("validate", gh=gh, env={}, out_dir=Path("/tmp/x"),
                          sleep=lambda seconds: None)

    assert code == 1
    assert not [call for call in gh.calls if call[:2] == ["workflow", "run"]], gh.calls


def test_remote_dispatches_from_main_by_default():
    gh = _Gh([{"databaseId": 7, "status": "completed", "conclusion": "success"}])

    bem_job.remote("validate", gh=gh, env={}, out_dir=Path("/tmp/x"),
                   sleep=lambda seconds: None)

    runs = [call for call in gh.calls if call[:2] == ["workflow", "run"]]
    assert runs[0][:5] == ["workflow", "run", "bem.yml", "--ref", "main"]
    assert "ref=" not in " ".join(runs[0])


def test_the_irregular_command_is_the_pipe_oracle_at_both_levels(tmp_path, monkeypatch):
    """`irregular` is the oracle the review measured: 20 x 32 and 32 x 64 against 53.96."""
    import hornflow.bem_validate as bv

    def fake_oracle(**_kwargs):
        return {"expected_hz": 53.96, "tolerance": 0.03, "pass": True,
                "levels": [{"sides_per_ring": 20, "stations": 32, "elements": 2580,
                            "peak_hz": 54.56, "at_grid_hz": 54.5, "magnitude": 1,
                            "error_pct": 1.11, "within": True},
                           {"sides_per_ring": 32, "stations": 64, "elements": 10304,
                            "peak_hz": 53.49, "at_grid_hz": 53.5, "magnitude": 1,
                            "error_pct": -0.87, "within": True}]}

    monkeypatch.setattr(bv, "pipe_oracle", fake_oracle)

    code = bem_job.main("irregular", tmp_path)

    assert code == 0
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["elements"] == [2580, 10304]
    assert summary["result"]["expected_hz"] == 53.96
    assert [row["peak_hz"] for row in summary["result"]["levels"]] == [54.56, 53.49]
    assert summary["result"]["pass"] is True


def test_the_workflow_is_on_demand_with_four_choices():
    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "bem.yml")
                        .read_text(encoding="utf-8"))
    triggers = wf.get("on") or wf.get(True)
    assert "workflow_dispatch" in triggers
    inputs = triggers["workflow_dispatch"]["inputs"]
    assert set(inputs["command"]["options"]) == {"validate", "convergence",
                                                 "irregular", "jbl-default"}
    assert wf["jobs"]["bem"]["timeout-minutes"] == 120
    text = json.dumps(wf["jobs"])
    assert "tools/events/bem_job.py" in text
    assert "upload-artifact" in text
