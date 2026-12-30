"""A manufacturing output that cannot be built is a warning, not a dead run.

The 3D-print, plywood and portable/skeleton builds are separate outputs of
stage 12.  One that raises (a throat ring wider than the 256 mm print bed, say)
is skipped with a warning stored on the run, while the stage passes, the later
stages run, and the report, Diary and Build tab all still build.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow.app import view as app_view                       # noqa: E402
from hornflow.io.state_store import load_state_file             # noqa: E402
from hornflow.workflow import Stage, run_pipeline               # noqa: E402

EXAMPLE = "horn_jbl_1200b.yaml"
LATER_STAGES = (Stage.CONSTRAINT_SENSITIVITY, Stage.INDEPENDENT_CRITIQUE,
                Stage.FINAL_COMPARISON, Stage.REPORT_AND_EXPORT)


def _wide_throat_definition(tmp_path) -> Path:
    """The shipped example with a throat the 256 mm print bed cannot take."""
    root = Path(tmp_path) / "params"
    shutil.copytree(ROOT / "params", root)
    path = root / EXAMPLE
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    raw["horn"]["throat_diameter"] = 395.0
    path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    return path


def test_a_wide_throat_skips_only_that_build_and_the_run_completes(tmp_path):
    """A part wider than the bed must not stop the run or hide the other outputs."""
    from hornflow.app import diary

    definition = _wide_throat_definition(tmp_path)
    summary = run_pipeline(definition, out_root=tmp_path / "runs")
    run_dir = Path(summary["run_dir"])
    state = load_state_file(run_dir / "state.json")

    # the stage passed, the run completed, and the stages after it ran
    assert state.run["status"] == "completed"
    assert state.stages[Stage.MANUFACTURING_TRANSFORMATION.value]["status"] == "passed"
    for stage in LATER_STAGES:
        assert state.stages[stage.value]["status"] == "passed", stage

    # the warning is stored on the run and logged, and only the portable build
    # (the printed throat ring) is missing
    warnings = state.extra["manufacturing_warnings"]
    assert len(warnings) == 1
    assert "portable / skeleton build" in warnings[0]
    assert "does not fit this bed" in warnings[0]
    assert "make this part from plywood" in warnings[0]
    assert [v["method"] for v in state.manufacturing_variants] == ["additive", "plywood"]
    assert "portable" not in state.extra
    log = (run_dir / "logs.jsonl").read_text(encoding="utf-8")
    assert "manufacturing_output_skipped" in log

    # the report prints it
    report = (run_dir / "deliverables" / "report.md").read_text(encoding="utf-8")
    assert "WARNING: portable / skeleton build" in report

    # the app view carries it in the run's warnings, and the Build tab tolerates
    # the missing portable/skeleton block
    view = app_view.build_view(state, run_dir=run_dir, host="static")
    assert view["current_state"]["warnings"] == 1
    assert any("does not fit this bed" in w
               for w in view["current_state"]["run_warnings"])
    assert "portable" not in view["tables"] and "skeleton" not in view["tables"]
    assert view["downloads"] == {}

    # the Diary comparison of the run with itself still builds
    compared = diary.compare(tmp_path / "runs", run_dir.name, run_dir.name)
    assert compared["reason"] is None and compared["rows"]


def test_a_normal_run_is_unchanged(pipeline_run):
    """Three outputs, no warning: the shipped example is exactly as before."""
    state = load_state_file(pipeline_run / "state.json")
    assert state.run["status"] == "completed"
    assert state.stages[Stage.MANUFACTURING_TRANSFORMATION.value]["status"] == "passed"
    assert "manufacturing_warnings" not in state.extra
    assert [v["method"] for v in state.manufacturing_variants] == [
        "additive", "plywood", "portable"]
    assert state.extra.get("portable")
    view = app_view.build_view(state, run_dir=pipeline_run, host="static")
    assert view["current_state"]["warnings"] == 0
    assert view["current_state"]["run_warnings"] == []
    assert "skeleton" in view["tables"]


def test_when_no_output_builds_the_gates_warn_and_the_run_still_completes(
        tmp_path, monkeypatch):
    """With no variant at all the gates and the critic say so, and nothing crashes."""
    from hornflow.workflow import orchestrator as orch

    class _Boom:
        method = "boom"

        def transform(self, *args, **kwargs):
            raise ValueError("no build at all")

    monkeypatch.setattr(orch, "AdditiveTransformer", _Boom)
    monkeypatch.setattr(orch, "PlywoodTransformer", _Boom)
    monkeypatch.setattr(orch, "PortableTransformer", _Boom)

    summary = run_pipeline(ROOT / "params" / EXAMPLE, out_root=tmp_path / "runs")
    run_dir = Path(summary["run_dir"])
    state = load_state_file(run_dir / "state.json")

    assert state.run["status"] == "completed"
    assert state.stages[Stage.MANUFACTURING_TRANSFORMATION.value]["status"] == "passed"
    for stage in LATER_STAGES:
        assert state.stages[stage.value]["status"] == "passed", stage
    assert state.manufacturing_variants == []
    assert "portable" not in state.extra
    assert len(state.extra["manufacturing_warnings"]) == 3

    # the gates that read the variants are warnings, not failures
    gates = {g["name"]: g for g in state.validation["gates"]}
    watertight = gates["watertight_variant"]
    assert watertight["passed"] is True and watertight["status"] == "warning"
    assert "no manufacturing variant built" in watertight["detail"]
    assert (state.final_recommendations or {}).get("hard_gates_passed") is True
    critic = {f["check"]: f for f in state.critic_findings}
    assert critic["variant_revalidation"]["passed"] is False
    assert critic["variant_revalidation"]["severity"] == "warning"
    assert "no manufacturing variant was built" in critic["variant_revalidation"]["detail"]

    report = (run_dir / "deliverables" / "report.md").read_text(encoding="utf-8")
    assert "WARNING: 3D-print (additive) build" in report
    view = app_view.build_view(state, run_dir=run_dir, host="static")
    assert view["current_state"]["warnings"] == 3
    assert len(view["current_state"]["run_warnings"]) == 3
