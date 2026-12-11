"""The four CLI commands, each one the app's own action (HORN-192).

`run`, `view`, `import` and `mouth-ground` are the command forms of what the
local host already does, so a CLI caller and a page click cannot drift apart:
`run` calls `run_pipeline`, `view` calls `emit.emit_ui_for_run`, `import` calls
`hornflow.app.actions.import_export` (the function behind the app's Import and
validate button) and `mouth-ground` calls `AppActions.start_check3d`.
The bare definition form and `--bem-import`/`--emit-ui` are the old spellings
and are tested to stay.

Run standalone:   python3 tests/test_cli_commands.py
Run under pytest: python3 -m pytest tests/test_cli_commands.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import cli                                                   # noqa: E402
from hornflow.app import actions as app_actions                            # noqa: E402
from hornflow.app import emit as app_emit                                  # noqa: E402


class _Recorder:
    """Stand in for an app action and keep the call it was given."""

    def __init__(self, result):
        self.result = result
        self.calls: list = []

    def __call__(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        return self.result


def _summary():
    return {"run_id": "run_x", "best_folded": "f1", "best_overall": "f1",
            "best_overall_note": None, "n_fold_candidates": 1,
            "report": "deliverables/report.md", "viewer": "deliverables/viewer/viewer.html",
            "stages": {"ARCHITECTURE_SCREENING": {"status": "passed"}}}


def test_run_command_takes_the_same_path_as_the_bare_form(monkeypatch, tmp_path):
    rec = _Recorder(_summary())
    monkeypatch.setattr(cli, "run_pipeline", rec)
    bare = cli.main(["d.yaml", "--out", str(tmp_path), "--quiet"])
    command = cli.main(["run", "d.yaml", "--out", str(tmp_path), "--quiet"])
    assert bare == command == 0
    assert len(rec.calls) == 2
    (_, first), (_, second) = rec.calls
    assert rec.calls[0][0][0] == rec.calls[1][0][0] == "d.yaml"
    assert first["limits"] == second["limits"]
    assert first["out_root"] == second["out_root"] == str(tmp_path)
    assert first["limits"]["wall_mm"] == 18.0


def test_an_unknown_word_is_still_a_definition(monkeypatch, tmp_path):
    rec = _Recorder(_summary())
    monkeypatch.setattr(cli, "run_pipeline", rec)
    assert cli.main(["weird.yaml", "--out", str(tmp_path), "--quiet"]) == 0
    assert rec.calls[0][0][0] == "weird.yaml"


def test_view_command_calls_the_app_emit(monkeypatch, tmp_path):
    run_dir = tmp_path / "runs" / "run_20261210T000000+0000_aaaaaa"
    run_dir.mkdir(parents=True)
    (run_dir / "state.json").write_text("{}", encoding="utf-8")
    viewer = run_dir / "deliverables" / "viewer" / "viewer.html"
    view = run_dir / "deliverables" / "viewer" / "app_view.json"
    rec = _Recorder({"view": {"mode": "review"},
                     "files": {"viewer": viewer, "app_view": view}})
    monkeypatch.setattr(app_emit, "emit_ui_for_run", rec)
    assert cli.main(["view", "--out", str(tmp_path / "runs")]) == 0
    assert rec.calls == [((run_dir,), {})]


def test_view_command_refuses_a_folder_without_a_state(monkeypatch, tmp_path):
    rec = _Recorder({})
    monkeypatch.setattr(app_emit, "emit_ui_for_run", rec)
    assert cli.main(["view", str(tmp_path)]) == 2
    assert rec.calls == []


def test_view_command_reports_a_run_without_a_scene(monkeypatch, tmp_path, capsys):
    """A run with no geometry is one error line, not a traceback."""
    run_dir = tmp_path / "runs" / "run_20261210T000000+0000_aaaaaa"
    run_dir.mkdir(parents=True)
    (run_dir / "state.json").write_text("{}", encoding="utf-8")

    def no_scene(path):
        raise FileNotFoundError(f"no scene.glb under {path}/deliverables/viewer; "
                                "run the pipeline once to build the geometry")

    monkeypatch.setattr(app_emit, "emit_ui_for_run", no_scene)
    assert cli.main(["view", str(run_dir)]) == 2
    captured = capsys.readouterr()
    assert "error: no scene.glb" in captured.err
    assert "Traceback" not in captured.err


def _run_with_export(tmp_path) -> tuple[Path, Path]:
    run_dir = tmp_path / "runs" / "run_20261210T000000+0000_aaaaaa"
    export = run_dir / "deliverables" / "bem" / "export"
    export.mkdir(parents=True)
    (run_dir / "state.json").write_text("{}", encoding="utf-8")
    return run_dir, export


def test_import_command_calls_the_shared_import(monkeypatch, tmp_path):
    run_dir, export = _run_with_export(tmp_path)
    rec = _Recorder({"ok": True, "state": "MANUAL_SOLVE_PENDING",
                     "stored_state": "MANUAL_SOLVE_PENDING", "attempt_passed": True,
                     "report": "deliverables/bem/compare.md",
                     "validation": {"checks": [], "warnings": [], "passed": True},
                     "metrics": None})
    monkeypatch.setattr(app_actions, "import_export", rec)
    assert cli.main(["import", str(export)]) == 0
    (args, kwargs) = rec.calls[0]
    assert args == (run_dir.resolve(), export.resolve())
    assert kwargs["tolerance_db"] is None


def test_import_command_passes_the_tolerance(monkeypatch, tmp_path):
    _, export = _run_with_export(tmp_path)
    rec = _Recorder({"ok": True, "state": "BEM_ACCEPTED_WITH_TOLERANCE",
                     "stored_state": "BEM_ACCEPTED_WITH_TOLERANCE",
                     "attempt_passed": True, "report": "r",
                     "validation": {"checks": [], "warnings": [], "passed": True},
                     "metrics": None})
    monkeypatch.setattr(app_actions, "import_export", rec)
    assert cli.main(["import", str(export), "--tolerance-db", "12"]) == 0
    assert rec.calls[0][1]["tolerance_db"] == 12.0


def test_import_command_refuses_a_folder_outside_the_runs_export(monkeypatch, tmp_path):
    run_dir, _ = _run_with_export(tmp_path)
    elsewhere = run_dir / "deliverables"
    rec = _Recorder({})
    monkeypatch.setattr(app_actions, "import_export", rec)
    assert cli.main(["import", str(elsewhere)]) == 2
    assert rec.calls == []


def test_import_command_refuses_a_folder_outside_a_run(monkeypatch, tmp_path):
    rec = _Recorder({})
    monkeypatch.setattr(app_actions, "import_export", rec)
    elsewhere = tmp_path / "loose"
    elsewhere.mkdir()
    assert cli.main(["import", str(elsewhere)]) == 2
    assert rec.calls == []


def test_mouth_ground_starts_the_case_through_the_app_action(monkeypatch, capsys):
    rec = _Recorder({"started": True, "state": "queued", "case": "mouth-ground",
                     "run": {"url": "https://example.test/run/1"},
                     "command": "tools/task remote mouth-ground",
                     "message": "the 3-D check is running in CI."})
    monkeypatch.setattr(app_actions, "start_check3d", rec)
    assert cli.main(["mouth-ground"]) == 0
    assert rec.calls[0][0] == ("mouth-ground",)
    out = capsys.readouterr().out
    assert "https://example.test/run/1" in out


def test_mouth_ground_state_reads_and_starts_nothing(monkeypatch, capsys):
    state = _Recorder({"state": "completed", "run": {"url": "https://example.test/run/0"},
                       "command": "tools/task remote mouth-ground"})
    started = _Recorder({})
    monkeypatch.setattr(app_actions, "check3d_state", state)
    monkeypatch.setattr(app_actions, "start_check3d", started)
    assert cli.main(["mouth-ground", "--state"]) == 0
    assert started.calls == []
    out = capsys.readouterr().out
    assert "completed" in out and "https://example.test/run/0" in out


def test_mouth_ground_without_gh_names_the_command(monkeypatch, capsys):
    rec = _Recorder({"started": False, "state": "login_required", "run": None,
                     "command": "tools/task remote mouth-ground",
                     "message": "gh is not logged in here, so run this by hand:"})
    monkeypatch.setattr(app_actions, "start_check3d", rec)
    assert cli.main(["mouth-ground"]) == 1
    out = capsys.readouterr().out
    assert "tools/task remote mouth-ground" in out


def test_the_shared_import_refuses_a_folder_outside_bem(tmp_path):
    """The app and the CLI inherit this guard from the one function (HORN-192)."""
    import pytest
    run_dir, _ = _run_with_export(tmp_path)
    with pytest.raises(app_actions.ApiError) as e:
        app_actions.import_export(run_dir, run_dir / "deliverables")
    assert e.value.code == "path_rejected"


def test_the_shared_import_refuses_a_tolerance_outside_the_range(tmp_path):
    import pytest
    run_dir, export = _run_with_export(tmp_path)
    with pytest.raises(app_actions.ApiError) as e:
        app_actions.import_export(run_dir, export, tolerance_db=1e9)
    assert e.value.code == "tolerance_out_of_range"
