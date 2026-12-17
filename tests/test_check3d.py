"""The 3-D check's two buttons: the owner's gh login, the download, and the merge.

The app starts a GitHub run through the `gh` the owner is already logged in with,
so these tests put a fake `gh` on PATH: no credential is read, no network is
touched, and what is asserted is the exact argv, the artifact the host fetches,
and the blocks it merges into the run it already has open (owner decision, T16).
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "events"))

from hornflow.app import actions as A                            # noqa: E402
from hornflow.app import view as V                               # noqa: E402
from hornflow.app.actions import ApiError, AppActions            # noqa: E402
from hornflow.app.server import _Handler                         # noqa: E402
from hornflow.io.state_store import load_state_file, update_state  # noqa: E402

FAKE = r"""#!/bin/sh
printf '%s\n' "$*" >> "$FAKE_GH_CALLS"
case "$1 $2" in
    "auth status") exit "${FAKE_GH_AUTH:-0}" ;;
    "run list"*)
        if [ -f "$FAKE_GH_DISPATCHED" ]; then printf '%s\n' "$FAKE_GH_RUNS"
        else printf '[]\n'; fi ;;
    "run view"*) printf '%s\n' "$FAKE_GH_VIEW" ;;
    "run download"*)
        dir=""
        prev=""
        for arg in "$@"; do
            if [ "$prev" = "--dir" ]; then dir="$arg"; fi
            prev="$arg"
        done
        mkdir -p "$dir"
        if [ -n "$FAKE_GH_ARTIFACT" ]; then cp -R "$FAKE_GH_ARTIFACT"/. "$dir"/; fi
        exit 0 ;;
    "workflow run")
        if [ "${FAKE_GH_DISPATCH:-0}" != "0" ]; then exit 1; fi
        : > "$FAKE_GH_DISPATCHED"
        exit 0 ;;
esac
exit 0
"""

RUN = {"databaseId": 12345, "status": "queued", "conclusion": None,
       "url": "https://github.com/AlleeCabral/horn-workflow/actions/runs/12345"}
DONE = dict(RUN, status="completed", conclusion="success")


def _gh_env(tmp_path, monkeypatch, *, auth=0, runs=None, dispatch=0, running=False,
            view=None, artifact=None):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    gh = bindir / "gh"
    gh.write_text(FAKE, encoding="utf-8")
    gh.chmod(0o755)
    calls = tmp_path / "calls.txt"
    calls.write_text("", encoding="utf-8")
    dispatched = tmp_path / "dispatched"
    if running:
        dispatched.write_text("", encoding="utf-8")
    monkeypatch.setenv("PATH", os.pathsep.join([str(bindir), os.environ["PATH"]]))
    monkeypatch.setenv("FAKE_GH_CALLS", str(calls))
    monkeypatch.setenv("FAKE_GH_AUTH", str(auth))
    monkeypatch.setenv("FAKE_GH_RUNS", json.dumps(runs if runs is not None else [RUN]))
    monkeypatch.setenv("FAKE_GH_VIEW", json.dumps(view if view is not None else DONE))
    monkeypatch.setenv("FAKE_GH_DISPATCH", str(dispatch))
    monkeypatch.setenv("FAKE_GH_DISPATCHED", str(dispatched))
    monkeypatch.setenv("FAKE_GH_ARTIFACT", str(artifact) if artifact else "")
    return calls


def _project(tmp_path, monkeypatch, **env):
    """A copied project with the shipped definition, and the fake gh on PATH."""
    calls = _gh_env(tmp_path, monkeypatch, **env)
    params = tmp_path / "params"
    params.mkdir()
    shutil.copy(ROOT / "params" / "horn_jbl_1200b.yaml", params / "horn_jbl_1200b.yaml")
    return calls


def _actions(tmp_path, monkeypatch, **env):
    _project(tmp_path, monkeypatch, **env)
    return AppActions(project_root=tmp_path,
                      base_definition=tmp_path / "params" / "horn_jbl_1200b.yaml")


def _run_actions(tmp_path, monkeypatch, run_dir, **env):
    """The app on one existing run, which is what the buttons act on."""
    _project(tmp_path, monkeypatch, **env)
    return AppActions(project_root=tmp_path, run_root="runs", run_dir=run_dir,
                      base_definition=tmp_path / "params" / "horn_jbl_1200b.yaml")


def _copy_run(tmp_path, pipeline_run, monkeypatch):
    """A copy of the session run, with its definition path inside the copied project."""
    run = Path(tmp_path / "runs" / pipeline_run.name)
    shutil.copytree(pipeline_run, run)

    def apply(st):
        st.run["input_path"] = "params/horn_jbl_1200b.yaml"

    update_state(run / "state.json", apply)
    return run


def test_it_starts_the_run_stage_with_the_owners_own_gh_login(tmp_path, monkeypatch,
                                                             pipeline_run):
    run = _copy_run(tmp_path, pipeline_run, monkeypatch)
    actions = _run_actions(tmp_path, monkeypatch, run)

    out = actions.start_check3d("stage")

    assert out["started"] is True
    assert out["state"] == "queued"
    assert out["run"]["url"].endswith("12345")
    assert out["plan"]["points"] == 32 and out["plan"]["mouths"] == 1
    used = (tmp_path / "calls.txt").read_text(encoding="utf-8")
    assert "workflow run bem.yml -f case=jbl-stage" in used
    assert "-f definition=params/horn_jbl_1200b.yaml" in used
    assert "-f points=32 --ref main" in used
    assert "auth status" in used
    # the dispatch is recorded in the run's own state, so a reload resumes it
    three_d = load_state_file(run / "state.json").validation["three_d"]
    assert three_d["pending"]["run_id"] == 12345


def test_the_mouth_button_starts_the_mouth_comparison(tmp_path, monkeypatch,
                                                      pipeline_run):
    run = _copy_run(tmp_path, pipeline_run, monkeypatch)
    actions = _run_actions(tmp_path, monkeypatch, run)

    out = actions.start_check3d("mouths")

    assert out["started"] is True
    assert out["plan"]["mouths"] == 3 and out["plan"]["points"] == 32
    used = (tmp_path / "calls.txt").read_text(encoding="utf-8")
    assert "workflow run bem.yml -f case=mouth-ground" in used
    assert "definition=" not in used          # the case builds its own three mouths
    ground = load_state_file(run / "state.json").validation["ground"]
    assert ground["pending"]["run_id"] == 12345


def test_a_default_check_plans_32_points_and_one_mouth():
    """A second mouth would double a CI job's work and is its own button."""
    plan = A.check3d_plan("stage")
    assert plan["points"] <= 32
    assert plan["points"] == 32
    assert plan["mouths"] == 1
    assert plan["case"] == "jbl-stage"
    mouths = A.check3d_plan("mouths")
    assert mouths["points"] == 32 and mouths["mouths"] == 3
    assert mouths["case"] == "mouth-ground"


def test_the_app_and_the_job_agree_on_the_32_point_cap():
    """The page cannot promise a run the workflow would refuse (HORN-253)."""
    import bem_job

    assert A.check3d_plan("stage")["points"] == bem_job.STAGE_POINTS_MAX == 32


def test_the_stage_job_refuses_more_than_32_points(tmp_path):
    import bem_job

    with pytest.raises(bem_job.Refused):
        bem_job.stage("params/horn_jbl_1200b.yaml", tmp_path, points=33)


def _stage_dispatch(actions, definition="params/horn_jbl_1200b.yaml"):
    """Record a dispatched stage run on this run, as its button would."""
    actions._check3d_record_dispatch(  # noqa: SLF001 - the record is the seam
        A.CHECK3D_STAGE,
        {**A.check3d_plan("stage"), "definition": definition}, DONE)


def test_a_finished_stage_run_is_downloaded_and_merged(tmp_path, monkeypatch,
                                                       pipeline_run):
    """The host fetches the artifact and the Sound tab's field card turns available."""
    run = _copy_run(tmp_path, pipeline_run, monkeypatch)
    state = load_state_file(run / "state.json")

    def apply(st):
        st.validation["three_d"] = {"status": "skipped", "reason": "not requested"}
        st.validation.pop("field", None)
        st.validation.pop("event", None)

    update_state(run / "state.json", apply)
    before = V.build_view(load_state_file(run / "state.json"), run_dir=run)
    fields = {row["key"]: row for row in before["sound"]["regions"]}
    assert fields["field"]["available"] is False

    payload = {
        "kind": "stage", "case": "jbl-stage",
        "definition": "params/horn_jbl_1200b.yaml",
        "design_sha256": state.run["inputs"]["definition_sha256"],
        "inputs": state.run["inputs"],
        "points": 32, "github": {"run_id": 12345, "commit": "deadbeef" * 5,
                                 "url": DONE["url"]},
        "finished_utc": "2026-12-12T22:00:00+00:00", "seconds": 640.0,
        "three_d": {"status": "passed", "state": "BEM_UNVALIDATED",
                    "geometry_sha256": state.validation["design"]["geometry_sha256"],
                    "badge": "3-D BEM, not validated", "cases": {"ground": {}},
                    "band_points": 32, "drive_v": 2.83, "distance_m": 1.0,
                    "comparison": {"band_hz": [60.0, 200.0], "offset": {},
                                   "frequencies": [60.0, 200.0],
                                   "mean_spl_diff_db": -8.6,
                                   "worst_spl_diff_db": -10.2,
                                   "mean_z_diff_db": 0.2,
                                   "worst_z_diff_db": 0.5}},
        "field": {"available": True, "label": "fake field"},
        "event": {"available": True, "label": "fake event"},
    }
    artifact = tmp_path / "artifact"
    (artifact / "bem-out").mkdir(parents=True)
    (artifact / "bem-out" / "three_d.json").write_text(json.dumps(payload),
                                                       encoding="utf-8")
    actions = _run_actions(tmp_path, monkeypatch, run, view=DONE, artifact=artifact)
    _stage_dispatch(actions)

    out = actions.check3d_state()

    assert out["stage"]["state"] == "merged", out["stage"]
    assert "the 3-D check landed" in out["stage"]["message"]
    assert out["view"] is not None
    merged = load_state_file(run / "state.json").validation
    assert merged["three_d"]["status"] == "passed"
    assert merged["three_d"]["github"]["run_id"] == 12345
    assert merged["three_d"]["github"]["seconds"] == 640.0
    assert "pending" not in merged["three_d"]
    assert merged["field"]["available"] is True
    assert merged["event"]["available"] is True
    fields = {row["key"]: row for row in out["view"]["sound"]["regions"]}
    assert fields["field"]["available"] is True
    assert fields["event"]["available"] is True
    calls = (tmp_path / "calls.txt").read_text(encoding="utf-8")
    assert "run download 12345 --name bem-stage-12345" in calls
    # the card now prints the measured time, never a promise
    button = out["view"]["sound"]["check"]["stage"]
    assert "last measured 10 min 40 s" in button["last_text"]


def test_stage_result_without_definition_fingerprint_is_not_merged(
        tmp_path, monkeypatch, pipeline_run):
    run = _copy_run(tmp_path, pipeline_run, monkeypatch)
    actions = _run_actions(tmp_path, monkeypatch, run)
    with pytest.raises(ApiError) as error:
        actions._check3d_merge_stage({"three_d": {"status": "passed"}}, {})
    assert error.value.code == "design_unverified"


@pytest.mark.parametrize("key", ["drive_v", "distance_m"])
def test_stage_result_with_different_operating_conditions_is_not_merged(
        tmp_path, monkeypatch, pipeline_run, key):
    run = _copy_run(tmp_path, pipeline_run, monkeypatch)
    state = load_state_file(run / "state.json")
    actions = _run_actions(tmp_path, monkeypatch, run)
    record = {"status": "passed",
              "geometry_sha256": state.validation["design"]["geometry_sha256"],
              "drive_v": 2.83, "distance_m": 1.0}
    record[key] *= 2
    with pytest.raises(ApiError, match="does not match"):
        actions._check3d_merge_stage(
            {"design_sha256": state.run["inputs"]["definition_sha256"],
             "inputs": state.run["inputs"], "three_d": record}, {})


def test_legacy_3d_result_is_not_attributed_to_the_current_design(pipeline_run):
    state = load_state_file(pipeline_run / "state.json").to_dict()
    state["validation"]["three_d"] = {
        "status": "passed", "state": "BEM_VALIDATED",
        "comparison": {"mean_spl_diff_db": 42}}
    state["validation"]["field"] = {"available": True}
    state["validation"]["event"] = {"available": True}

    view = V.build_view(state, include_diary=False)

    assert view["three_d"]["ran"] is False
    assert view["three_d"]["state_label"] == "design not verified"
    assert not view["ground"]["available"]
    assert not view["field"]["available"]
    assert not view["event"]["available"]
    assert "cannot be matched" in view["sound"]["regions"][1]["empty"]


@pytest.mark.parametrize("part", ["driver", "missing_driver", "null_driver",
                                  "geometry", "missing_geometry"])
def test_stage_result_with_unverified_design_is_not_merged(
        tmp_path, monkeypatch, pipeline_run, part):
    run = _copy_run(tmp_path, pipeline_run, monkeypatch)
    state = load_state_file(run / "state.json")
    actions = _run_actions(tmp_path, monkeypatch, run)
    inputs = dict(state.run["inputs"])
    three_d = {"status": "passed",
               "geometry_sha256": state.validation["design"]["geometry_sha256"]}
    if part == "driver":
        inputs["driver_sha256"] = "different-driver"
    elif part == "missing_driver":
        inputs.pop("driver_sha256")
    elif part == "null_driver":
        inputs["driver_sha256"] = None
    elif part == "geometry":
        three_d["geometry_sha256"] = "different-geometry"
    else:
        three_d.pop("geometry_sha256")
    payload = {"design_sha256": state.run["inputs"]["definition_sha256"],
               "inputs": inputs, "three_d": three_d}
    with pytest.raises(ApiError) as error:
        actions._check3d_merge_stage(payload, {})
    assert error.value.code == "design_unverified"


def test_a_finished_mouth_run_lands_in_the_build_record(tmp_path, monkeypatch,
                                                        pipeline_run):
    run = Path(tmp_path / "runs" / pipeline_run.name)
    shutil.copytree(pipeline_run, run)
    artifact = tmp_path / "mouths"
    (artifact / "bem-out").mkdir(parents=True)
    (artifact / "bem-out" / "summary.json").write_text(json.dumps({
        "case": "mouth-ground", "points": 32, "wall_s": 640.0,
        "result": {"sizes": [
            {"area_m2": 1.6, "mean_db_60_200": {"value": 97.8},
             "ripple_db_60_200": {"value": 4.1}},
            {"area_m2": 0.9, "mean_db_60_200": {"value": 97.4},
             "ripple_db_60_200": {"value": 3.8}}]}}), encoding="utf-8")
    (artifact / "bem-out" / "mouths.json").write_text(json.dumps({
        "github": {"run_id": 12345, "commit": "deadbeef" * 5, "url": DONE["url"]},
        "measured_sha": "deadbeef" * 5, "band_hz": [60, 200],
        "f_hz": [60.0, 200.0], "1.60": [97.0, 98.0], "0.90": [96.0, 98.0]}),
        encoding="utf-8")
    actions = _run_actions(tmp_path, monkeypatch, run, view=DONE, artifact=artifact)
    actions._check3d_record_dispatch(  # noqa: SLF001 - the record is the seam
        A.CHECK3D_MOUTHS, A.check3d_plan("mouths"), DONE)

    out = actions.check3d_state()

    assert out["mouths"]["state"] == "merged", out["mouths"]
    ground = load_state_file(run / "state.json").validation["ground"]
    assert ground["available"] is True
    assert ground["github"]["run_id"] == 12345
    assert ground["github"]["finished_utc"]
    assert ground["sizes"]["1.60"]["mean_db"] == 97.8
    record = out["view"]["tables"]["portable"]["mouth_decision"]["three_d_record"]
    assert "JBL 3-D mouth example, not the current design" in record["text"]
    assert "12345" in record["text"] and "deadbeef" in record["text"]


def test_a_logged_out_gh_shows_the_exact_command_and_starts_nothing(tmp_path,
                                                                    monkeypatch):
    _actions(tmp_path, monkeypatch, auth=1)

    out = A.start_check3d("mouths")

    assert out["started"] is False
    assert out["state"] == "login_required"
    assert out["command"] == "tools/task remote mouth-ground"
    assert "workflow run" not in (tmp_path / "calls.txt").read_text(encoding="utf-8")


def test_a_running_check_is_not_started_twice(tmp_path, monkeypatch):
    _actions(tmp_path, monkeypatch, runs=[dict(RUN, status="in_progress")],
             running=True)

    out = A.start_check3d("stage")

    assert out["started"] is False
    assert out["state"] == "busy"
    assert "workflow run" not in (tmp_path / "calls.txt").read_text(encoding="utf-8")


def test_a_failed_dispatch_is_a_structured_error(tmp_path, monkeypatch):
    _actions(tmp_path, monkeypatch, dispatch=1)

    with pytest.raises(ApiError) as caught:
        A.start_check3d("mouths")

    assert caught.value.status == 502
    assert caught.value.code == "dispatch_failed"


def test_an_unknown_kind_is_refused_before_anything_runs(tmp_path, monkeypatch):
    _actions(tmp_path, monkeypatch)

    with pytest.raises(ApiError) as caught:
        A.start_check3d("pipe-20x32")

    assert caught.value.code == "unknown_case"
    assert (tmp_path / "calls.txt").read_text(encoding="utf-8") == ""


def test_the_check_starts_only_from_this_machine_or_a_trusted_peer():
    """HORN-258: a container's request arrives from the bridge, not 127.0.0.1.

    The trusted network is named explicitly (`--trusted-peer`); without it a
    remote peer is still refused, so the default stays this machine only.
    """
    from types import SimpleNamespace

    from hornflow.app.server import parse_trusted_peers

    class Local:
        client_address = ("127.0.0.1", 50000)

    class Remote:
        client_address = ("10.0.0.5", 50000)

    class Bridge:
        client_address = ("172.20.0.1", 50000)
        server = SimpleNamespace(trusted_peers=parse_trusted_peers(["172.16.0.0/12"]))

    class BridgeUntrusted:
        client_address = ("172.20.0.1", 50000)
        server = SimpleNamespace(trusted_peers=())

    assert _Handler._is_loopback(Local()) is True
    assert _Handler._is_loopback(Remote()) is False
    assert _Handler._is_loopback(Bridge()) is True
    assert _Handler._is_loopback(BridgeUntrusted()) is False
    assert _Handler._is_loopback(SimpleNamespace(
        client_address=("10.0.0.5", 1),
        server=SimpleNamespace(trusted_peers=parse_trusted_peers(["172.16.0.0/12"]))
    )) is False


def test_a_bad_trusted_peer_is_refused():
    from hornflow.app.server import parse_trusted_peers

    assert parse_trusted_peers(["172.16.0.0/12"])[0].num_addresses == 2 ** 20
    with pytest.raises(ValueError, match="not an IP address or a network"):
        parse_trusted_peers(["not-an-address"])


def test_a_running_stage_reports_how_many_points_are_solved(tmp_path, monkeypatch,
                                                            pipeline_run):
    """HORN-258: "in_progress" said nothing; the card counts the band points."""
    run = _copy_run(tmp_path, pipeline_run, monkeypatch)
    jobs = [{"name": "plan", "status": "completed", "conclusion": "success"},
            {"name": "collect", "status": "queued", "conclusion": None}]
    for index in range(1, 33):
        if index <= 12:
            jobs.append({"name": f"solve ({index})", "status": "completed",
                         "conclusion": "success"})
        elif index <= 20:
            jobs.append({"name": f"solve ({index})", "status": "in_progress",
                         "conclusion": None})
        else:
            jobs.append({"name": f"solve ({index})", "status": "queued",
                         "conclusion": None})
    view = dict(RUN, status="in_progress", jobs=jobs)
    actions = _run_actions(tmp_path, monkeypatch, run, view=view)
    _stage_dispatch(actions)

    out = actions.check3d_state()["stage"]

    assert out["state"] == "in_progress"
    assert out["progress"] == {"phase": "solving", "points_total": 32,
                               "points_solved": 12, "points_running": 8,
                               "points_failed": 0, "points_waiting": 12}
    assert out["message"] == "run 12345: 12 of 32 points solved, 8 solving now."
    calls = (tmp_path / "calls.txt").read_text(encoding="utf-8")
    assert "run view 12345 --json databaseId,status,conclusion,url,jobs" in calls


def test_the_progress_text_names_each_phase():
    jobs = ([{"name": "plan", "status": "completed", "conclusion": "success"},
             {"name": "collect", "status": "in_progress", "conclusion": None}]
            + [{"name": f"solve ({i})", "status": "completed", "conclusion": "success"}
               for i in range(1, 33)])
    collecting = A._check3d_progress({"points": 32},
                                     {"status": "in_progress", "jobs": jobs})
    assert collecting["phase"] == "collecting"
    assert collecting["points_solved"] == 32
    assert A._check3d_progress_text(12345, collecting) == (
        "run 12345: 32 of 32 points solved; the result is being collected.")

    queued = A._check3d_progress({"points": 32}, {"status": "queued"})
    assert queued["phase"] == "queued"
    assert A._check3d_progress_text(12345, queued) == (
        "run 12345 is queued; it has not started yet.")

    planning = A._check3d_progress(
        {"points": 32}, {"status": "in_progress",
                         "jobs": [{"name": "plan", "status": "in_progress"}]})
    assert planning["phase"] == "planning"
    assert A._check3d_progress_text(12345, planning) == (
        "run 12345: planning the 32 band points.")
