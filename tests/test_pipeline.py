"""Integration tests: the full gated pipeline and its artifacts.

Run:  python3 -m pytest tests/test_pipeline.py -q
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow.workflow import run_pipeline, Stage                          # noqa: E402
from hornflow.workflow.stages import STAGE_ORDER, ready                    # noqa: E402
from hornflow.domain.state import SCHEMA_VERSION                           # noqa: E402
from hornflow.io.state_store import load_state_file                        # noqa: E402

EXAMPLE = ROOT / "params" / "horn_jbl_1200b.yaml"

# An absolute path, as a file in a run would carry it: at a line start or after a
# quote, a backtick or a space, on a Unix home/tmp or a Windows drive.
ABSOLUTE_PATH = re.compile(r"""(^|["'` ])(/(home|tmp|Users)/|[A-Za-z]:\\)""", re.M)
# Binary artifacts cannot be read as text; none of them is a path carrier.
BINARY_RUN_FILES = {".glb", ".stl", ".png", ".woff", ".woff2", ".zip", ".3mf",
                    ".vtu", ".pdf", ".msh"}


def _run(tmp_path, limits=None):
    return run_pipeline(EXAMPLE, out_root=tmp_path, limits=limits or {"wall_mm": 18.0})


def test_pipeline_runs_and_writes_artifacts(tmp_path):
    s = _run(tmp_path)
    d = Path(s["deliverables"])
    assert (d / "report.md").is_file()
    assert Path(s["run_dir"], "state.json").is_file()
    assert Path(s["run_dir"], "logs.jsonl").is_file()
    assert (d / "viewer" / "viewer.html").is_file()
    assert (d / "viewer" / "scene.glb").is_file()
    assert (d / "printed.stl").is_file()
    assert (d / "step.DEFERRED.txt").is_file()


def test_all_core_stages_passed(tmp_path):
    s = _run(tmp_path)
    core = [Stage.INPUT_AUDIT, Stage.PHYSICAL_FEASIBILITY,
            Stage.ARCHITECTURE_SCREENING, Stage.FOLD_TOPOLOGY_GENERATION,
            Stage.FOLD_GEOMETRY_VALIDATION, Stage.ONE_DIMENSIONAL_SIMULATION,
            Stage.MANUFACTURING_TRANSFORMATION, Stage.CONSTRAINT_SENSITIVITY,
            Stage.INDEPENDENT_CRITIQUE, Stage.FINAL_COMPARISON, Stage.REPORT_AND_EXPORT]
    for st in core:
        assert s["stages"][st.value]["status"] == "passed", (st.value, s["stages"])


def test_best_folded_and_best_overall_reported(tmp_path):
    s = _run(tmp_path)
    assert s["best_folded"] in ("straight", "j_fold", "u_fold")
    assert s["best_overall"] is not None
    state = json.loads(Path(s["run_dir"], "state.json").read_text())
    fr = state["final_recommendations"]
    assert "best_folded_horn" in fr and "best_overall" in fr


def test_state_is_valid_and_reloadable(tmp_path):
    s = _run(tmp_path)
    from hornflow.io.state_store import load_state_file
    st = load_state_file(Path(s["run_dir"], "state.json"))
    assert st.schema_version == SCHEMA_VERSION
    assert st.stage_status("REPORT_AND_EXPORT") == "passed"
    # a finished run says so, so an interrupted one cannot look the same
    assert st.run["status"] == "completed"
    assert len(st.fold_candidates) >= 3
    assert st.simulation_runs
    # the normalized run schema carries both excursion conventions
    assert "excursion_rms_m" in st.simulation_runs[0]
    assert "excursion_peak_m" in st.simulation_runs[0]


def test_hard_gate_blocks_when_volume_limit_tight(tmp_path):
    # an absurdly small volume limit must surface as a failed gate (not an exception)
    s = _run(tmp_path, limits={"wall_mm": 18.0, "max_external_volume_m3": 0.001})
    state = json.loads(Path(s["run_dir"], "state.json").read_text())
    gate_names = [f["check"] for f in state["critic_findings"]]
    assert "hard_constraints" in gate_names


def test_rerun_is_independent_and_does_not_overwrite(tmp_path):
    a = _run(tmp_path)
    b = _run(tmp_path)
    assert a["run_id"] != b["run_id"]
    assert Path(a["run_dir"]).is_dir() and Path(b["run_dir"]).is_dir()


def test_stage_dag_is_respected():
    # a fresh state cannot run a downstream stage
    assert not ready(Stage.REPORT_AND_EXPORT, {})
    assert ready(Stage.INPUT_AUDIT, {})
    assert not ready(Stage.FOLD_TOPOLOGY_GENERATION,
                     {Stage.IDEAL_ACOUSTIC_OPTIMIZATION.value: {"status": "pending"}})


# ------------------------------------------------------ failures and interrupts
def test_zero_valid_folds_is_data_not_a_crash(tmp_path, monkeypatch):
    """No valid fold is an engineering answer, not a TypeError (audit S5).

    The plan forced this with ``max_fold_count: 0``, but a straight fold has no
    bends, so it stays valid and the failure path is never reached.  Returning
    no candidates at all is the same case, one step earlier.
    """
    from hornflow import fold

    monkeypatch.setattr(fold, "generators", lambda: [])
    s = _run(tmp_path, limits={"wall_mm": 18.0})
    st = load_state_file(Path(s["run_dir"]) / "state.json")
    rec = st.stages["FOLD_GEOMETRY_VALIDATION"]
    assert rec["status"] == "failed"
    assert rec["failure"]["recoverable"] is False
    assert rec["failure"]["category"] == "GEOMETRY"


def test_interrupted_run_is_listed(tmp_path, monkeypatch):
    from hornflow.workflow import orchestrator as o

    def boom(self):
        raise KeyboardInterrupt

    monkeypatch.setattr(o.Pipeline, "stage_architecture", boom)
    with pytest.raises(KeyboardInterrupt):
        run_pipeline(EXAMPLE, out_root=tmp_path)
    (run_dir,) = tmp_path.iterdir()
    st = load_state_file(run_dir / "state.json")
    assert st.run["status"] == "interrupted"
    # every stage that finished before the interrupt is already on disk
    assert st.stages["PHYSICAL_FEASIBILITY"]["status"] == "passed"


def test_a_stage_exception_is_recorded_and_reraised(tmp_path, monkeypatch):
    from hornflow.workflow import orchestrator as o

    def boom(self):
        raise RuntimeError("solver exploded")

    monkeypatch.setattr(o.Pipeline, "stage_architecture", boom)
    with pytest.raises(RuntimeError, match="solver exploded"):
        run_pipeline(EXAMPLE, out_root=tmp_path)
    (run_dir,) = tmp_path.iterdir()
    st = load_state_file(run_dir / "state.json")
    assert st.run["status"] == "failed"
    rec = st.stages["ARCHITECTURE_SCREENING"]
    assert rec["status"] == "failed"
    assert rec["failure"]["category"] == "EXCEPTION"
    assert rec["failure"]["failed_checks"] == ["RuntimeError('solver exploded')"]


# ------------------------------------------------------------- reproducibility
def test_run_snapshots_its_inputs(pipeline_run):
    """The run keeps a byte-identical copy of what it was started from (S7)."""
    from hornflow.io.artifacts import sha256_file
    from hornflow.io.state_store import load_state_file

    st = load_state_file(pipeline_run / "state.json")
    inp = st.run["inputs"]
    definition = pipeline_run / inp["definition"]
    driver = pipeline_run / inp["driver"]
    assert definition.read_bytes() == EXAMPLE.read_bytes()
    assert driver.read_bytes() == (ROOT / "params" / "drivers"
                                  / "jbl_1200b.yaml").read_bytes()
    assert inp["definition_sha256"] == sha256_file(definition)
    assert inp["driver_sha256"] == sha256_file(driver)
    assert isinstance(inp["limits"], dict)
    assert isinstance(inp["code_version"], str) and inp["code_version"]
    # a run folder may be moved: nothing in the snapshot names an absolute path
    assert not any(str(v).startswith("/") for v in inp.values() if isinstance(v, str))


def test_no_file_in_a_run_names_an_absolute_path(pipeline_run):
    """A run can be moved or zipped: no file in it names this machine (HORN-66).

    The whole run is scanned, not four named files: `state.run.input_path` and the
    GUI-required log's artifacts both leaked an absolute path past a list of four
    (whole-phase review, item 3).
    """
    hits = []
    for path in sorted(pipeline_run.rglob("*")):
        if not path.is_file() or path.suffix.lower() in BINARY_RUN_FILES:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for found in ABSOLUTE_PATH.finditer(text):
            line = text.count("\n", 0, found.start()) + 1
            hits.append(f"{path.relative_to(pipeline_run).as_posix()}:{line}"
                        f": {found.group(0).strip()}")
    assert not hits, hits[:10]


def test_a_run_started_elsewhere_records_a_project_relative_input_path(
        tmp_path, monkeypatch):
    """HORN-90: the recorded path is measured from the project root, not the folder
    the command was typed in. A run started elsewhere used to record a path that
    climbed out of the project."""
    project = tmp_path / "project"
    shutil.copytree(ROOT / "params", project / "params")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)

    s = run_pipeline(project / "params" / "horn_jbl_1200b.yaml",
                     out_root=project / "runs", limits={"wall_mm": 18.0})
    st = load_state_file(Path(s["run_dir"]) / "state.json")

    assert st.run["input_path"] == "params/horn_jbl_1200b.yaml"
    assert ".." not in st.run["input_path"]


def test_the_emitted_import_command_runs_from_the_project_root(pipeline_run,
                                                              tmp_path, monkeypatch):
    """The command the page and the sheet print has to work when it is pasted.

    It was run-relative, so it failed from the project root ("not inside a run
    directory") and from the run folder (no module named hornflow).  This runs the
    command the view model emits, for real, from a project root.
    """
    from hornflow.app import view as V

    project = tmp_path / "project"
    (project / "runs").mkdir(parents=True)
    run = project / "runs" / pipeline_run.name
    shutil.copytree(pipeline_run, run)
    (run / "deliverables" / "bem" / "export").mkdir(parents=True, exist_ok=True)

    monkeypatch.chdir(project)
    view = V.build_view(load_state_file(run / "state.json"), run_dir=run,
                        now=None)
    command = view["import_panel"]["command"]
    assert command, "the run has an export folder, so it has a command"
    assert str(project) not in command and str(ROOT) not in command

    argv = shlex.split(command)
    assert argv[:3] == ["python3", "-m", "hornflow.cli"]
    env = dict(os.environ, PYTHONPATH=str(ROOT))
    done = subprocess.run([sys.executable, *argv[1:]], cwd=project, env=env,
                          capture_output=True, text=True, timeout=300)
    output = done.stdout + done.stderr
    assert done.returncode in (0, 1, 2), output     # 1 or 2: the folder validates nothing
    assert "resuming run:" in output
    assert "not inside a run directory" not in output
    assert "No module named" not in output



def test_the_bem_manifest_paths_are_relative_to_the_run(pipeline_run):
    """Generated files carry no absolute paths (audit S7)."""
    man = json.loads((pipeline_run / "deliverables" / "bem"
                      / "bem_manifest.json").read_text(encoding="utf-8"))

    def strings(obj):
        if isinstance(obj, str):
            yield obj
        elif isinstance(obj, dict):
            for value in obj.values():
                yield from strings(value)
        elif isinstance(obj, list):
            for value in obj:
                yield from strings(value)

    assert [s for s in strings(man) if s.startswith("/")] == []
    assert man["bem_dir"] == "deliverables/bem"
    assert man["files"]["mesh"]["path"] == "deliverables/bem/bem.msh"


def _definition_with_driver(tmp_path, reference: str) -> Path:
    """An example definition that names its driver exactly as ``reference``."""
    definition = tmp_path / "definition.yaml"
    definition.write_text(
        EXAMPLE.read_text(encoding="utf-8").replace(
            "driver: jbl_1200b.yaml", f"driver: {reference}"),
        encoding="utf-8")
    return definition


def test_a_driver_reference_keeps_its_folders_in_the_snapshot(tmp_path):
    """A ``drivers/x.yaml`` reference must resolve inside the snapshot (review #14)."""
    drivers = tmp_path / "drivers"
    drivers.mkdir()
    real = ROOT / "params" / "drivers" / "jbl_1200b.yaml"
    (drivers / real.name).write_bytes(real.read_bytes())
    definition = _definition_with_driver(tmp_path, "drivers/jbl_1200b.yaml")
    s = run_pipeline(definition, out_root=tmp_path / "runs", limits={"wall_mm": 18.0})
    st = load_state_file(Path(s["run_dir"]) / "state.json")
    inp = st.run["inputs"]
    assert inp["driver"] == "inputs/drivers/jbl_1200b.yaml"
    copied = Path(s["run_dir"]) / inp["driver"]
    assert copied.read_bytes() == real.read_bytes()
    # the run finished, so the sensitivity stage could read the snapshot too
    assert st.stage_status("CONSTRAINT_SENSITIVITY") == "passed"


def test_a_driver_reference_that_escapes_the_definition_folder_is_refused(tmp_path):
    from hornflow.workflow.orchestrator import Pipeline

    outside = tmp_path / "outside" / "jbl_1200b.yaml"
    outside.parent.mkdir()
    outside.write_bytes((ROOT / "params" / "drivers" / "jbl_1200b.yaml").read_bytes())
    params = tmp_path / "params"
    params.mkdir()
    definition = _definition_with_driver(params, "../outside/jbl_1200b.yaml")
    pipe = Pipeline(definition, out_root=tmp_path / "runs", limits={"wall_mm": 18.0})
    with pytest.raises(ValueError, match=r"\.\."):
        pipe._snapshot_inputs()                          # noqa: SLF001 - the subject


def test_a_driver_named_like_the_definition_snapshot_is_refused(tmp_path):
    from hornflow.workflow.orchestrator import Pipeline

    driver = tmp_path / "definition.yaml"
    driver.write_bytes((ROOT / "params" / "drivers" / "jbl_1200b.yaml").read_bytes())
    definition = _definition_with_driver(tmp_path, "definition.yaml")
    pipe = Pipeline(definition, out_root=tmp_path / "runs", limits={"wall_mm": 18.0})
    with pytest.raises(ValueError, match="definition.yaml"):
        pipe._snapshot_inputs()                          # noqa: SLF001 - the subject


def test_stage_one_loads_the_snapshot_it_wrote(tmp_path, monkeypatch):
    """The stages must read the bytes the run recorded, not the file it came from."""
    from hornflow.workflow import orchestrator as o

    seen = []
    real = o.config.load

    def spy(path, *args, **kwargs):
        seen.append(Path(path))
        return real(path, *args, **kwargs)

    monkeypatch.setattr(o.config, "load", spy)
    s = run_pipeline(EXAMPLE, out_root=tmp_path, limits={"wall_mm": 18.0})
    assert seen, "the pipeline load its definition"
    snapshot = Path(s["run_dir"]) / "inputs" / "definition.yaml"
    # first load is the pre-flight validation guard (P12): it must not need a run
    # directory, and it must not be the load the physics is built from
    assert seen[0] == Path(EXAMPLE)
    assert seen[-1] == snapshot


# --------------------------------------------------------------- sensitivity
def test_the_sensitivity_levers_are_relative_and_really_move_the_run(pipeline_run):
    """Every lever must run, and each must change the thing it names (P3, P11)."""
    from hornflow.io.state_store import load_state_file

    st = load_state_file(pipeline_run / "state.json")
    runs = {r["limit"]: r for r in st.sensitivity_runs}
    # the driver lever used to error out because the driver lives in its own file
    rc = runs["rear_chamber"]
    assert "error" not in rc["stricter"]["metrics"]
    assert "error" not in rc["relaxed"]["metrics"]
    # the overrides are relative to this project, not fixed numbers
    assert rc["stricter"]["driver.rear_volume"] == pytest.approx(14000.0)
    assert rc["relaxed"]["driver.rear_volume"] == pytest.approx(56000.0)
    assert runs["passband_bottom"]["stricter"]["target.f_low"] == pytest.approx(69.0)
    # the -3 dB point is measured, not pinned at the lowest grid frequency
    assert all(r["base"]["cutoff_minus3db_hz"] != 20.0 for r in st.sensitivity_runs)
    # the mouth lever changes the geometry it claims to change
    mouth = runs["mouth_area"]
    assert mouth["relaxed"]["geometry_changed"]["mouth_area_cm2"] != 0.0
    assert mouth["relaxed"]["no_effect"] is False
    # the report shows what moved and whether anything moved at all
    report = (pipeline_run / "deliverables" / "report.md").read_text(encoding="utf-8")
    assert "geometry moved (relaxed)" in report
    assert "no effect (stricter, relaxed)" in report


def test_a_lever_that_moves_nothing_says_so():
    """Equal metrics are a finding: no_effect True and the note (audit P3).

    A lever whose two cases equal the base (factor 1.0) cannot move a metric, so
    the record must not pretend it did.
    """
    from hornflow.optimize import sensitivity

    levers = (("noop", "target.f_low", 1.0, 1.0, "Hz"),)
    [rec] = sensitivity.run_sensitivity(EXAMPLE, levers=levers)
    assert rec["relaxed"]["no_effect"] is True
    assert rec["stricter"]["no_effect"] is True
    assert rec["note"] == "the relaxed case did not move a reported metric"


# ------------------------------------------------------------------- scoring
def test_tie_is_reported_as_no_acoustic_winner(pipeline_run):
    """Two horns with identical 1-D metrics are a tie, not a winner (P1, D4)."""
    from hornflow.io.state_store import load_state_file

    st = load_state_file(pipeline_run / "state.json")
    finding = {f["check"]: f for f in st.critic_findings}["preference_not_decisive"]
    assert finding["passed"] is False
    assert finding["severity"] == "reject"
    report = (pipeline_run / "deliverables" / "report.md").read_text(encoding="utf-8")
    assert "no acoustic winner" in report.lower()
    assert "is also the best overall design" not in report


def test_a_point_five_gap_is_never_reordered_by_the_bonus():
    """The bonus may only break a tie: a 0.5-point lead stays with the data (D4).

    Probe from the review: a folded horn 1.0 point behind the raw leader won the
    reported order, and the report still called it the best overall design.
    """
    from hornflow.architecture import registry
    from hornflow.critique import critic
    from hornflow.reporting import markdown

    scores = registry.score([
        _Scored("folded_horn", 92.0, 0.0, True),
        _Scored("sealed_box", 92.7, 0.0, True),
    ])
    assert [s["architecture_id"] for s in scores] == ["sealed_box", "folded_horn"]
    assert scores[1]["preference_bonus"] == 0.0
    assert scores[1]["score"] == pytest.approx(92.0)
    assert registry.decisive_winner(scores) == "sealed_box"
    assert critic._preference_check(scores).passed is True
    report = markdown.render(_ctx(scores))
    assert "is also the best overall design" not in report
    assert "**not** the best overall design" in report


def test_the_preference_bonus_is_one_point_on_the_db_scale():
    """The bonus is a tie-breaker, not a 5-point head start (D4)."""
    from hornflow.architecture import registry

    scores = registry.score([
        _Scored("sealed_box", 91.4, 0.0, True),
        _Scored("folded_horn", 91.0, 0.0, True),
    ])
    assert registry.PREFERENCE_BONUS == {"folded_horn": 1.0}
    assert registry.TIE_TOLERANCE_POINTS == 0.5
    # inside the tolerance the bonus flips the reported order, and only by one point
    assert [s["architecture_id"] for s in scores] == ["folded_horn", "sealed_box"]
    assert scores[0]["raw_score"] == pytest.approx(91.0)
    assert scores[0]["score"] == pytest.approx(92.0)
    # the acoustic evidence cannot separate them, so the run reports a tie
    assert registry.decisive_winner(scores) is None


def test_the_run_records_the_fold_choice_and_the_depth_budget(tmp_path):
    """D3 (HORN-95): the state says which risk band won, whether it tied, and the
    budget it was judged against."""
    s = _run(tmp_path, limits={"wall_mm": 18.0, "max_outside_depth_mm": 2000.0})
    state = json.loads(Path(s["run_dir"], "state.json").read_text())

    assert state["run"]["inputs"]["limits"]["max_outside_depth_mm"] == 2000.0
    selection = state["validation"]["fold_selection"]
    assert selection["worst_risk"] in ("low", "medium", "high")
    assert isinstance(selection["tie"], bool)
    assert selection["reason"] and selection["considered"]

    best = state["final_recommendations"]["best_folded_horn"]
    assert best["worst_risk"] == selection["worst_risk"]
    assert best["fold_tie"] == selection["tie"]
    assert best["area_law_rms"] == state["validation"]["area_law_rms"]
    chosen = [row for row in selection["considered"]
              if row["fold_id"] == best["fold_id"]]
    assert chosen, selection["considered"]
    # The row the selection says it chose, not merely a row that matches the id:
    # until HORN-93's per-geometry ids are in a run can hold two folds with one id.
    assert selection["chosen"]["worst_risk"] == best["worst_risk"]
    assert selection["chosen"]["fold_id"] == best["fold_id"]
    assert selection["chosen"]["fits_depth"] is True
    # every fold it beat is reported, so a reader can check the call
    assert selection["beaten"] or len(selection["considered"]) == 1
    # ADR-0019: nothing was saved, so the app's design is straight even though D3
    # ranked a fold first, and the straight candidate is what the 3-D view shows.
    design = state["validation"]["design"]
    assert design["kind"] == "straight", design
    straight = [c for c in state["fold_candidates"] if c["family"] == "straight"]
    assert straight and design["fold_id"] == straight[0]["fold_id"], design
    assert design["saved_utc"] is None, design


def test_depth_budget_filters_folds_by_outside_depth(tmp_path):
    """A fold whose box is deeper than the budget is never chosen (D6, HORN-41).

    1450 mm fits the J folds the JBL run can pick since HORN-209 (1357 and 1419 mm
    deep) and refuses the deepest (1480 mm) and the straight reference (1535 mm).
    """
    budget = 1450.0
    s = _run(tmp_path, limits={"wall_mm": 18.0, "max_outside_depth_mm": budget})
    state = json.loads(Path(s["run_dir"], "state.json").read_text())
    by_id = {c["fold_id"]: c for c in state["fold_candidates"]}
    chosen = state["final_recommendations"]["best_folded_horn"]["fold_id"]
    assert by_id[chosen]["fits_depth"] is True
    assert by_id[chosen]["packaging"]["bbox_d_m"] * 1000.0 <= budget
    assert any(c["fits_depth"] is False for c in by_id.values())
    for cand in by_id.values():
        fits = cand["packaging"]["bbox_d_m"] * 1000.0 <= budget
        assert cand["fits_depth"] is fits


def test_no_fold_fits_is_a_typed_failure(tmp_path):
    """No fold inside the depth budget is a GEOMETRY failure, said plainly."""
    s = _run(tmp_path, limits={"wall_mm": 18.0, "max_outside_depth_mm": 700.0})
    state = json.loads(Path(s["run_dir"], "state.json").read_text())
    stage = state["stages"]["FOLD_GEOMETRY_VALIDATION"]
    assert stage["status"] == "failed"
    failure = stage["failure"]
    assert failure["category"] == "GEOMETRY"
    assert any("no fold fits the depth budget" in check
               for check in failure["failed_checks"])


def test_no_feasible_candidate_is_said_plainly():
    """Zero feasible candidates is not a tie between two blank names (P1)."""
    from hornflow.architecture import registry
    from hornflow.critique import critic
    from hornflow.reporting import markdown

    scores = registry.score([
        _Scored("folded_horn", 92.0, 4.0, False),
        _Scored("sealed_box", 88.0, 5.0, False),
    ])
    finding = critic._preference_check(scores)
    assert finding.passed is False
    assert finding.severity == "reject"
    assert "no feasible candidate" in finding.detail.lower()
    assert "score within" not in finding.detail
    report = markdown.render(_ctx(scores))
    assert "no feasible candidate" in report.lower()
    assert "score within" not in report


def test_auto_limits_are_never_reported_as_a_fixed_zero(tmp_path):
    """'auto' and a missing Xmax are unknown in the report, never 0 FIXED (S11).

    Probe from the review of #18: an auto depth and mouth area plus a driver with
    no Xmax printed ``depth_mm | 0.0 | mm | FIXED`` and ``Xmax_mm | 0.0 | mm |
    FIXED``, and the limit-impact table said "Depth / path budget: 0 mm, ACTIVE".
    """
    import shutil

    import yaml

    shutil.copytree(ROOT / "params", tmp_path / "params")
    definition = tmp_path / "params" / "horn_jbl_1200b.yaml"
    raw = yaml.safe_load(definition.read_text(encoding="utf-8"))
    raw["horn"]["length"] = "auto"
    raw["horn"]["mouth_area"] = "auto"
    definition.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    driver = tmp_path / "params" / "drivers" / "jbl_1200b.yaml"
    drv = yaml.safe_load(driver.read_text(encoding="utf-8"))
    drv.pop("Xmax", None)
    driver.write_text(yaml.safe_dump(drv, sort_keys=False), encoding="utf-8")

    s = run_pipeline(definition, out_root=tmp_path / "runs")
    report = (Path(s["run_dir"]) / "deliverables" / "report.md").read_text(encoding="utf-8")
    # section 2: an unanswered limit is unknown, and a zero is never invented
    assert "| depth_mm | unknown | mm | UNKNOWN |" in report
    assert "| mouth_area_cm2 | unknown | cm^2 | UNKNOWN |" in report
    assert "| Xmax_mm | unknown | mm | UNKNOWN |" in report
    assert "| depth_mm | 0.0 |" not in report
    assert "| Xmax_mm | 0.0 |" not in report
    # section 3: the depth row says the tool chose the path, and is not ACTIVE
    depth_row = next(line for line in report.splitlines()
                     if line.startswith("| Depth / path budget |"))
    assert "| auto |" in depth_row
    assert "| UNCERTAIN |" in depth_row
    assert "0 mm" not in depth_row


class _Params:
    """The few report fields a scoring probe needs."""

    project = "scoring probe"
    source_path = "definition.yaml"


# ------------------------------------------------------- report evidence (Task 9)
def test_report_claim_never_exceeds_weakest_input(pipeline_run):
    """Every summary bullet ends with its evidence badge (Phase 1 Task 9).

    The architecture sentence names the weakest evidence it compares, so a 1-D
    run cannot read like a validated result.
    """
    import re

    report = (pipeline_run / "deliverables" / "report.md").read_text(encoding="utf-8")
    summary = report.split("## 2.", 1)[0]
    bullets = [line for line in summary.splitlines() if line.startswith("* ")]
    assert bullets
    badges = r"\[(input|estimate|1-D model|3-D BEM|FEM|measured|structural)\][.]?$"
    for line in bullets:
        assert re.search(badges, line), line
    assert "1-D" in summary


def test_estimate_is_never_called_a_result():
    """A closed-form claim is worded "estimate", never "result" (Task 9)."""
    from hornflow.architecture import registry
    from hornflow.reporting import markdown

    scores = registry.score([_Scored("sealed_box", 90.0, 1.0, True,
                                     fidelity="ANALYTICAL_ESTIMATE")])
    summary = markdown.render(_ctx(scores)).split("## 2.", 1)[0]
    assert "estimate" in summary.lower()
    assert "1-D" not in summary
    assert "not a simulated result" in summary.lower()


def test_the_cli_says_preference_pick_on_a_tie(tmp_path):
    """The CLI line follows the stored note: a tie is not a win (HORN-70)."""
    from hornflow.cli import overall_line

    line = overall_line(_run(tmp_path))
    assert line.startswith("preference pick:")
    assert "no acoustic winner" in line
    decisive = {"best_overall": "folded_horn", "best_overall_note": None}
    assert overall_line(decisive) == "best overall:folded_horn"


def test_a_tie_never_calls_the_preference_pick_best_overall():
    """On a tie the headline is a preference pick, not a winner (HORN-70)."""
    from hornflow.architecture import registry
    from hornflow.reporting import markdown

    scores = registry.score([
        _Scored("folded_horn", 92.0, 0.0, True),
        _Scored("sealed_box", 92.2, 0.0, True),
    ])
    assert registry.decisive_winner(scores) is None
    summary = markdown.render(_ctx(scores)).split("## 2.", 1)[0]
    assert "best overall architecture" not in summary.lower()
    assert "no acoustic winner" in summary.lower()
    assert "preference" in summary.lower()


def test_the_highpass_recommendation_is_stored_once(pipeline_run):
    """One record in state.json, read by every reader (HORN-69)."""
    state = json.loads((pipeline_run / "state.json").read_text(encoding="utf-8"))
    validation = state["validation"]
    assert "highpass_recommendation" not in validation
    assert validation["excursion"]["highpass_recommendation"]


def test_input_audit_prints_a_clean_number():
    """Float noise in section 2 reads as 1, not 1.0000000000000002 (HORN-69)."""
    from hornflow.reporting.markdown import _cell

    assert _cell(1.0000000000000002) == "1"
    assert _cell(1452.0) == "1452"
    assert _cell("as-is") == "as-is"
    assert _cell(None) == "unknown"


def test_the_decisive_winner_is_stored_and_the_summary_carries_the_note(tmp_path):
    """The pipeline stores its own call; the CLI reads it, not a re-derivation."""
    s = _run(tmp_path)
    state = json.loads(Path(s["run_dir"], "state.json").read_text(encoding="utf-8"))
    stored = state["final_recommendations"]["decisive_winner"]
    assert stored is None or isinstance(stored, str)
    assert "best_overall_note" in s
    assert "no acoustic winner" in (s["best_overall_note"] or "").lower()


def test_the_docs_name_the_two_open_audit_followups():
    """HORN-44 and HORN-47 are findable from the audit, not only Jira (HORN-69)."""
    audit = (ROOT / "docs" / "audit" / "2026-11-26-hornflow-audit.md").read_text(
        encoding="utf-8")
    assert "HORN-44" in audit
    assert "HORN-47" in audit


def _ctx(scores):

    """The report context for a scored list, in the shape the orchestrator passes."""
    return {"schema_version": "1.2", "run_id": "probe", "params": _Params(),
            "scores": scores, "best_overall": scores[0] if scores else None}


class _Scored:
    """A minimal ArchitectureResult stand-in for the scoring unit test."""

    def __init__(self, architecture_id, spl_mean_db, spl_variation_db, feasible,
                 fidelity="ONE_DIMENSIONAL"):
        self.architecture_id = architecture_id
        self.display_name = architecture_id
        self.fidelity = fidelity
        self.feasible = feasible
        self.implementation = "wired"
        self.metrics = {"spl_mean_db": spl_mean_db,
                        "spl_variation_db": spl_variation_db}


if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([__file__, "-q"]))


def test_the_report_words_the_ground_as_a_half_space_approximation(pipeline_run):
    """D7: Stage 1 keeps ``half_space`` and the report says what that is."""
    report = (pipeline_run / "deliverables" / "report.md").read_text(encoding="utf-8")
    assert ("Stage 1 radiation condition: ground placement approximated as half "
            "space" in report)


def test_the_report_prints_the_two_ground_cases_when_the_run_has_them():
    """3.8: the difference, the badge and the -8.6 dB verdict reach section 11."""
    from hornflow.reporting import markdown

    ctx = _ctx([])
    ctx["validation"] = {"three_d": {
        "cases": {"ground": {}, "free": {}},
        "comparison": {
            "band_hz": [60.0, 200.0], "n_frequencies": 24,
            "mean_spl_diff_db": 1.4, "worst_spl_diff_db": 6.4,
            "mean_z_diff_db": 1.2, "badge": "3-D BEM, not validated",
            "offset": {"question": "-8.6 dB offset", "verdict": "not decided",
                       "reason": "3-D BEM not validated (HORN-142)",
                       "tolerance_db": 3.0, "worst_db": 2.4, "mean_db": -1.9},
        }}}
    text = markdown.render(ctx)
    assert ("3-D ground by image against free-standing, one mesh for both: "
            "+1.4 dB mean at the mic over 60 to 200 Hz" in text)
    assert "3-D BEM, not validated" in text
    assert ("The -8.6 dB offset is not decided: 3-D BEM not validated "
            "(HORN-142)." in text)
    assert "is closed" not in text and "stands" not in text
