"""The design diary: timeline, diff, overlay and notes (Phase 1 Task 3).

The diary is read-only over the run folders, with one exception: a note, which
goes through the locked writer into `decision_log` and is never a decision.  Two
real runs are produced here (the same design at two horn lengths) so the diff, the
overlay and the design comparison compare something that actually ran.

Run standalone:   python3 tests/test_diary.py
Run under pytest: python3 -m pytest tests/test_diary.py -q
"""

from __future__ import annotations

import json
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import config                                             # noqa: E402
from hornflow.app import diary                                          # noqa: E402
from hornflow.app.actions import ApiError, AppActions                   # noqa: E402
from hornflow.app.views.build import _level_text                         # noqa: E402
from hornflow.io.state_store import load_state_file, update_state       # noqa: E402
from hornflow.workflow import decisions                                 # noqa: E402
from hornflow.workflow.orchestrator import run_pipeline                # noqa: E402

PARAMS = ROOT / "params"
DEFINITION = PARAMS / "horn_jbl_1200b.yaml"


def test_headline_labels_stored_mean_with_simulation_not_gate_voltage():
    state = {
        "simulation_runs": [{"drive_voltage_v": 2.83}],
        "final_recommendations": {"best_overall": {"spl_mean_db": 104.5}},
        "validation": {"excursion": {"drive_vrms": 24, "observation_distance_m": 1}},
    }

    headline = diary._headline(state)
    assert headline["spl_mean_db"] == 104.5
    assert headline["spl_mean_label"] == "at 2.83 V rms, 1 m"


def test_headline_does_not_guess_missing_simulation_voltage():
    state = {"final_recommendations": {"best_overall": {"spl_mean_db": 104.5}},
             "validation": {"excursion": {"drive_vrms": 24}}}

    assert diary._headline(state)["spl_mean_label"] == "at the simulation level"


def test_comparison_conditions_describe_the_stored_simulation_value():
    state = {"simulation_runs": [{"drive_voltage_v": 2.83}],
             "validation": {"excursion": {"drive_vrms": 24,
                                           "observation_distance_m": 1}}}
    assert _level_text(state)["text"] == "at 2.83 V rms, 1 m"


@pytest.fixture(scope="module")
def diary_root(tmp_path_factory):
    """Two real runs of the JBL design, at horn.length 1400 mm and 1600 mm."""
    base = tmp_path_factory.mktemp("diary")
    params_dir = base / "params"
    shutil.copytree(PARAMS, params_dir)
    raw = yaml.safe_load(DEFINITION.read_text(encoding="utf-8"))
    runs = base / "runs"
    for name, length in (("short.yaml", 1400.0), ("long.yaml", 1600.0)):
        path = params_dir / name
        path.write_text(yaml.safe_dump(config.apply_overrides(
            raw, {"horn.length": length})), encoding="utf-8")
        run_pipeline(path, out_root=runs)
    return runs


@pytest.fixture(scope="module")
def two_horns(tmp_path_factory):
    """Two real runs: the brief's 1.60 m2 mouth, and a 0.90 m2 mouth at its fold.

    The mouth moves with its own area here (the length follows the flare), because the
    shipped brief gives all four and a change to one alone is refused.  The second run
    is marked as the fold D3 ranked first, which is what a saved path records
    (ADR-0019), so the two designs differ in the mouth and in how they fold.
    """
    base = tmp_path_factory.mktemp("two-horns")
    params_dir = base / "params"
    shutil.copytree(PARAMS, params_dir)
    raw = yaml.safe_load(DEFINITION.read_text(encoding="utf-8"))
    runs = base / "runs"
    for name, overrides in (("brief.yaml", {}),
                            ("small.yaml", {"horn.mouth_area": 9000.0,
                                            "horn.length": "auto"})):
        path = params_dir / name
        path.write_text(yaml.safe_dump(config.apply_overrides(raw, overrides)),
                        encoding="utf-8")
        run_pipeline(path, out_root=runs)
    small = next(p for p in runs.iterdir()
                 if _snapshot_value(p, "mouth_area") == 9000.0)
    _mark_the_fold(small)
    return runs


def _snapshot_value(run_dir, key: str):
    """One value from a run's own input snapshot, or None."""
    try:
        raw = yaml.safe_load((Path(run_dir) / "inputs" / "definition.yaml")
                             .read_text(encoding="utf-8")) or {}
        return (raw.get("horn") or {}).get(key)
    except (OSError, yaml.YAMLError):
        return None


def _mark_the_fold(run_dir) -> None:
    """Store the fold D3 ranked first as the design, the way a saved path does."""
    raw = json.loads((Path(run_dir) / "state.json").read_text(encoding="utf-8"))
    chosen = (((raw.get("validation") or {}).get("fold_selection") or {})
              .get("chosen") or {})

    def apply(state):
        state.validation["design"] = {"kind": "fold", "fold_id": chosen["fold_id"],
                                      "family": chosen["family"], "saved_utc": None}

    update_state(Path(run_dir) / "state.json", apply)


def _ids(run_root) -> list:
    """The run ids ordered by their snapshotted horn length, then by name.

    A run id starts with a second-resolution timestamp and ends with a random
    suffix, so two runs started in the same second sort randomly.  The tests
    below mean "the 1400 mm run first", and that is what the snapshot says
    (HORN-78).
    """
    def length(p):
        snap = p / "inputs" / "definition.yaml"
        try:
            raw = yaml.safe_load(snap.read_text(encoding="utf-8")) or {}
            return float((raw.get("horn") or {}).get("length"))
        except (OSError, TypeError, ValueError):
            return float("inf")

    return [p.name for p in sorted(
        (p for p in Path(run_root).iterdir() if p.is_dir()),
        key=lambda p: (length(p), p.name))]


def _actions(run_root, run_id) -> AppActions:
    run_root = Path(run_root)
    return AppActions(run_root.parent, run_root=run_root.name,
                      run_dir=run_root / run_id, author="tester")


def test_timeline_lists_every_run_newest_first_and_survives_a_corrupt_state(diary_root):
    broken = diary_root / "run_99999999T000000+0000_broken"
    broken.mkdir()
    (broken / "state.json").write_text("{ not json", encoding="utf-8")
    try:
        rows = diary.timeline(diary_root)
        assert [r["run_id"] for r in rows] == sorted(
            (r["run_id"] for r in rows), reverse=True)
        assert rows[0] == {"run_id": broken.name, "status": "unreadable"}
        good = [r for r in rows if r["status"] != "unreadable"]
        assert len(good) == 2
        for row in good:
            assert {"run_id", "created_utc", "status", "label", "headline",
                    "badges", "note"} <= set(row)
            assert row["headline"]["spl_mean_db"] is not None
            assert row["headline"]["outside_mm"] is not None
            assert any(badge["kind"] == "evidence" for badge in row["badges"])
    finally:
        shutil.rmtree(broken)


def test_the_timeline_lists_the_open_run_outside_the_run_root(diary_root, tmp_path):
    """A `--run-dir runs/g3/run_x` still lists that run, first, in the timeline.

    The open run's folder is outside the run root, so the root's own listing
    cannot carry it: the diary asks for the run on screen by name and sorts it in
    with the rest (the repro showed only an older run of the root).
    """
    short, long_ = _ids(diary_root)
    project = tmp_path / "proj"
    shutil.copytree(PARAMS, project / "params")
    shutil.copytree(diary_root / short, project / "runs" / short)
    open_id = "run_20261231T235900+0000_open"
    open_dir = project / "runs" / "g3" / open_id
    shutil.copytree(diary_root / long_, open_dir)
    actions = AppActions(project, run_root="runs", run_dir=open_dir, author="tester")

    out = actions.diary()

    ids = [row["run_id"] for row in out["timeline"]]
    assert ids == [open_id, short], ids
    # the card follows the run on screen, not the root's newest completed one
    assert out["current"]["run_id"] == open_id


def test_ids_order_runs_by_their_snapshotted_length(tmp_path):
    """Two runs in the same second must not order by their random suffix."""
    for name, length in (("run_a", 1600.0), ("run_z", 1400.0)):
        (tmp_path / name / "inputs").mkdir(parents=True)
        (tmp_path / name / "inputs" / "definition.yaml").write_text(
            yaml.safe_dump({"horn": {"length": length}}), encoding="utf-8")
    assert _ids(tmp_path) == ["run_z", "run_a"]


def test_diff_lists_only_changed_input_keys(diary_root):
    short, long = _ids(diary_root)
    d = diary.diff(diary_root, short, long)
    assert [row["key"] for row in d["rows"]] == ["horn.length"]
    assert d["rows"][0]["label"] == "Length"
    assert d["rows"][0]["a"] == "1.40 m" and d["rows"][0]["b"] == "1.60 m"
    assert d["code_version"]["a"] and d["code_version"]["b"]
    assert d["reason"] is None



def test_diff_without_a_snapshot_says_so(diary_root, tmp_path):
    old = tmp_path / "run_20200101T000000+0000_old"
    old.mkdir()
    raw = json.loads((diary_root / _ids(diary_root)[0] / "state.json").read_text())
    raw["run"].pop("inputs", None)
    (old / "state.json").write_text(json.dumps(raw), encoding="utf-8")
    d = diary.diff(tmp_path, old.name, _ids(diary_root)[0])
    assert d["rows"] is None
    assert "snapshot" in d["reason"]


def test_overlay_returns_one_series_per_run(diary_root):
    out = diary.overlay(diary_root, _ids(diary_root))
    assert out["refused"] is None
    assert len(out["series"]) == 2
    for series in out["series"]:
        assert len(series["f_hz"]) == len(series["spl_db"])
        assert series["evidence"] == "ONE_DIMENSIONAL_SIMULATION"


def test_the_overlay_names_its_axes_and_the_drive_it_was_drawn_at(diary_root):
    """A level with no conditions is a number without a meaning.

    The timeline rows report each run at its own simulation level (2.83 V); the
    overlay is drawn at the gate voltage, so it has to say which one it is
    (HORN-102, whole-phase review item 4).
    """
    out = diary.overlay(diary_root, _ids(diary_root))
    assert out["x_label"] == "Frequency (Hz)"
    assert out["y_label"] == "Level (dB)"
    assert out["title"].startswith("Level at ")
    assert "V rms" in out["title"] and ", 1 m" in out["title"]
    for series in out["series"]:
        assert series["label"], series
        assert series["drive_vrms"] is not None
        assert series["distance_m"] == 1.0


def test_an_overlay_of_two_drives_names_both(diary_root, tmp_path):
    root, run_id = _note_run(diary_root, tmp_path)
    louder = root / "run_29990104T000000+0000_louder"
    shutil.copytree(root / run_id, louder)
    raw = json.loads((louder / "state.json").read_text(encoding="utf-8"))
    gate = float(raw["validation"]["excursion"]["drive_vrms"])
    raw["validation"]["excursion"]["drive_vrms"] = gate * 2.0
    (louder / "state.json").write_text(json.dumps(raw), encoding="utf-8")

    out = diary.overlay(root, [run_id, louder.name])

    assert f"{gate:.4g} V rms" in out["title"]
    assert f"{gate * 2.0:.4g} V rms" in out["title"]
    assert " and " in out["title"]


def test_overlay_refuses_mismatched_grids(diary_root, tmp_path):
    short, long = _ids(diary_root)
    root = tmp_path / "runs"
    same = root / short
    moved = root / "run_29990101T000000+0000_shifted"
    shutil.copytree(diary_root / short, same)
    shutil.copytree(diary_root / short, moved)
    raw = json.loads((moved / "state.json").read_text(encoding="utf-8"))
    raw["simulation_runs"][0]["frequency_hz"][5] *= 1.01
    (moved / "state.json").write_text(json.dumps(raw), encoding="utf-8")
    out = diary.overlay(root, [short, moved.name])
    assert out["series"] == []
    assert "grid" in out["refused"]


def test_note_is_saved_and_is_not_a_decision(diary_root, tmp_path):
    root, run_id = _note_run(diary_root, tmp_path)
    a = _actions(root, run_id)
    out = a.diary_note(run_id=run_id, text="tried a shorter horn")
    assert out["ok"] is True
    state = load_state_file(a.run_dir / "state.json")
    entry = state.decision_log[-1]
    assert entry["event"] == "note" and entry["text"] == "tried a shorter horn"
    assert decisions.last_decision(state.to_dict()) is None


def test_a_note_that_is_empty_or_too_long_is_refused(diary_root, tmp_path):
    root, run_id = _note_run(diary_root, tmp_path)
    a = _actions(root, run_id)
    with pytest.raises(ApiError) as exc:
        a.diary_note(run_id=run_id, text="   ")
    assert exc.value.code == "note_required"
    with pytest.raises(ApiError) as exc:
        a.diary_note(run_id=run_id, text="x" * (diary.NOTE_MAX + 1))
    assert exc.value.code == "note_too_long"


def test_a_note_on_a_run_in_progress_is_refused(diary_root, tmp_path):
    root, run_id = _note_run(diary_root, tmp_path)
    a = _actions(root, run_id)
    update_state(a.run_dir / "state.json",
                 lambda st: st.run.__setitem__("status", "running"))
    try:
        with pytest.raises(ApiError) as exc:
            a.diary_note(run_id=run_id, text="too late")
        assert exc.value.code == "run_in_progress" and exc.value.status == 409
    finally:
        update_state(a.run_dir / "state.json",
                     lambda st: st.run.__setitem__("status", "completed"))


def test_diary_routes_require_guard_and_run_id_for_post(diary_root, live_server_factory):
    run_id = _ids(diary_root)[0]
    other = _ids(diary_root)[1]
    srv = live_server_factory(_actions(diary_root, run_id))

    status, text = srv.get_text("/api/diary")
    assert status == 200
    body = json.loads(text)
    assert len(body["timeline"]) == 2 and body["current"]["run_id"]

    short_q = urllib.parse.quote(run_id, safe="")
    other_q = urllib.parse.quote(other, safe="")
    status, text = srv.get_text(f"/api/diary/diff?a={short_q}&b={other_q}")
    assert status == 200 and json.loads(text)["rows"]
    status, text = srv.get_text(f"/api/diary/overlay?ids={short_q},{other_q}")
    assert status == 200 and len(json.loads(text)["series"]) == 2
    status, text = srv.get_text(f"/api/diary/diff?a={short_q}&b=nope")
    assert status == 404 and json.loads(text)["error"]["code"] == "no_such_run"
    status, text = srv.get_text("/api/diary/diff?a=../../etc&b=x")
    assert status == 400 and json.loads(text)["error"]["code"] == "path_rejected"

    req = urllib.request.Request(srv.base + "/api/diary/note", method="POST",
                                 data=json.dumps({"text": "no run named"}).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=30)
        raise AssertionError("a note without a run must be refused")
    except urllib.error.HTTPError as exc:
        payload = json.loads(exc.read())
        assert exc.code == 400 and payload["error"]["code"] == "run_id_required"


# ---------------------------------------------------------------------------
#  the note a row shows (batch A verdict: _last_note returned None)
# ---------------------------------------------------------------------------
def _note_run(diary_root, tmp_path):
    """A private copy of a run, so a note written here cannot leak into another test."""
    src = diary_root / _ids(diary_root)[0]
    root = tmp_path / "runs"
    shutil.copytree(src, root / src.name)
    shutil.copytree(ROOT / "params", tmp_path / "params")
    return root, src.name


def test_the_timeline_shows_the_newest_note_as_text(diary_root, tmp_path):
    root, run_id = _note_run(diary_root, tmp_path)
    actions = _actions(root, run_id)
    actions.diary_note(run_id=run_id, text="first try")
    actions.diary_note(run_id=run_id, text="second try")
    row = next(r for r in diary.timeline(root) if r["run_id"] == run_id)
    assert row["note"] == "second try"


def test_a_run_without_notes_reports_an_empty_string(diary_root, tmp_path):
    root, run_id = _note_run(diary_root, tmp_path)
    row = next(r for r in diary.timeline(root) if r["run_id"] == run_id)
    assert row["note"] == ""


def test_a_note_without_text_does_not_blank_the_row(diary_root, tmp_path):
    root, run_id = _note_run(diary_root, tmp_path)
    actions = _actions(root, run_id)
    actions.diary_note(run_id=run_id, text="the real one")
    update_state(actions.run_dir / "state.json",
                 lambda st: st.decision_log.append({"event": "note", "text": ""}))
    row = next(r for r in diary.timeline(root) if r["run_id"] == run_id)
    assert row["note"] == "the real one"


# ---------------------------------------------------------------------------
#  batch A verdict, #29: the badge, the refusals and the overlay rules
# ---------------------------------------------------------------------------
def test_the_evidence_badge_names_the_one_dimensional_simulation(diary_root, tmp_path):
    root, run_id = _note_run(diary_root, tmp_path)
    row = next(r for r in diary.timeline(root) if r["run_id"] == run_id)
    badges = {b["kind"]: b["text"] for b in row["badges"]}
    assert badges["evidence"] == "1-D model"


def test_a_note_on_a_corrupt_state_is_a_409(diary_root, tmp_path):
    root, run_id = _note_run(diary_root, tmp_path)
    a = _actions(root, run_id)
    (a.run_dir / "state.json").write_text("{ broken", encoding="utf-8")
    with pytest.raises(ApiError) as exc:
        a.diary_note(run_id=run_id, text="x")
    assert exc.value.code == "state_unreadable" and exc.value.status == 409


def test_a_non_string_note_is_refused(diary_root, tmp_path):
    root, run_id = _note_run(diary_root, tmp_path)
    a = _actions(root, run_id)
    with pytest.raises(ApiError) as exc:
        a.diary_note(run_id=run_id, text=5)
    assert exc.value.status == 400


def test_a_run_id_with_a_nul_byte_is_refused(diary_root, live_server_factory):
    src = diary_root / _ids(diary_root)[0]
    srv = live_server_factory(_actions(diary_root, src.name))
    status, text = srv.get_text("/api/diary/diff?a=%00&b=x")
    assert status == 400 and json.loads(text)["error"]["code"] == "path_rejected"


def test_overlay_refuses_a_different_schema_version(diary_root, tmp_path):
    root, run_id = _note_run(diary_root, tmp_path)
    other = root / "run_29990101T000000+0000_other"
    shutil.copytree(root / run_id, other)
    raw = json.loads((other / "state.json").read_text(encoding="utf-8"))
    raw["schema_version"] = "1.1"
    (other / "state.json").write_text(json.dumps(raw), encoding="utf-8")
    out = diary.overlay(root, [run_id, other.name])
    assert out["series"] == [] and "schema" in out["refused"]


def test_overlay_tolerates_float_noise_but_not_a_real_shift(diary_root, tmp_path):
    root, run_id = _note_run(diary_root, tmp_path)
    same = root / "run_29990102T000000+0000_same"
    moved = root / "run_29990103T000000+0000_moved"
    shutil.copytree(root / run_id, same)
    shutil.copytree(root / run_id, moved)
    for path, factor in ((same, 1.0 + 1e-12), (moved, 1.001)):
        raw = json.loads((path / "state.json").read_text(encoding="utf-8"))
        raw["simulation_runs"][0]["frequency_hz"] = [
            v * factor for v in raw["simulation_runs"][0]["frequency_hz"]]
        (path / "state.json").write_text(json.dumps(raw), encoding="utf-8")
    ok = diary.overlay(root, [run_id, same.name])
    assert ok["series"] and ok["refused"] is None
    bad = diary.overlay(root, [run_id, moved.name])
    assert bad["series"] == [] and "grid" in bad["refused"]


def test_a_run_still_being_written_is_a_row_and_not_a_crash(diary_root, tmp_path):
    """A variant run appears the moment its folder does, before its numbers are in."""
    short, _long = _ids(diary_root)
    root = tmp_path / "runs"
    shutil.copytree(Path(diary_root) / short, root / short)
    # Dated after every run the fixture makes, so the timeline's order never depends
    # on the hour the suite runs: a run written "today at 01:01" loses to one the
    # fixture made minutes ago, and the assertion below would flip.
    fresh = root / "run_29991231T235959+0000_abcdef"
    fresh.mkdir()
    raw = json.loads((root / short / "state.json").read_text(encoding="utf-8"))
    raw["run"]["run_id"] = fresh.name
    raw["run"]["status"] = "running"
    raw["simulation_runs"] = []
    raw["fold_candidates"] = []
    raw["final_recommendations"] = {}
    raw["validation"] = {}
    (fresh / "state.json").write_text(json.dumps(raw), encoding="utf-8")

    rows = diary.timeline(root)

    assert [row["run_id"] for row in rows] == [fresh.name, short]
    assert rows[0]["status"] == "running"
    assert rows[0]["label"] == "this design is still running"
    assert rows[0]["headline"]["spl_mean_db"] is None
    # the card is the newest finished run, and the run in flight does not hide it
    assert diary.current_card(root)["run_id"] == short


def test_the_comparison_has_both_values_a_delta_and_a_better_side(diary_root):
    """Two designs: the 3-D rows first, then the 1-D rows and the built numbers."""
    short, long = _ids(diary_root)

    out = diary.compare(diary_root, short, long)

    assert out["reason"] is None
    assert out["a"]["run_id"] == short and out["b"]["run_id"] == long
    assert out["a"]["label"] and out["b"]["label"]
    assert [row["key"] for row in out["rows"]] == [
        "mean_3d_db", "ripple_3d_db", "spl_mean_db", "spl_variation_db", "mass_kg",
        "panel_count", "outside_mm", "area_law_percent", "mouth_area_m2",
        "path_length_m"]
    for row in out["rows"]:
        assert row["label"] and row["unit"]
        if row["key"] in ("mean_3d_db", "ripple_3d_db"):
            # Neither mouth has a matching 3-D result.
            assert row["a"] is None and row["b"] is None
            assert row["a_text"] == row["b_text"] == "no 3-D result yet"
            assert row["delta"] is None and row["better"] is None
            assert row["better_text"] == "no matched 3-D mouth result"
            assert row["badge"] == "3-D BEM"
            continue
        assert row["a"] is not None and row["b"] is not None
        assert row["delta"] == round(row["b"] - row["a"], row["digits"])
        assert row["better"] in ("a", "b", None)
        if row["key"] in ("spl_mean_db", "spl_variation_db"):
            assert row["better_text"] == "model only, not compared"
            assert row["note"] is None
        assert row["badge"] in ("estimate", "1-D model")


def test_the_better_side_follows_the_metric_and_a_choice_ranks_nothing(diary_root):
    short, long = _ids(diary_root)

    rows = {row["key"]: row for row in diary.compare(diary_root, short, long)["rows"]}

    for key in ("mass_kg", "panel_count", "outside_mm"):
        row = rows[key]
        expected = (None if row["a"] == row["b"]
                    else "a" if row["a"] < row["b"] else "b")
        assert row["better"] == expected, key
    assert rows["mass_kg"]["a"] != rows["mass_kg"]["b"]
    level = rows["spl_mean_db"]
    # These two runs carry different mouths (1.28 and 2.01 m2): the length moves the
    # mouth with the flare, so the 1-D level cannot rank them, and the sentence for
    # it is shown once above the table, never on a row (round 3).
    assert level["better_text"] == "model only, not compared"
    assert level["note"] is None
    out = diary.compare(diary_root, short, long)
    assert "different mouths" in out["note"] and "m2" in out["note"]
    assert out["note"].count("different mouths") == 1
    for row in out["rows"]:
        assert "different mouths" not in (row.get("note") or "")
    assert rows["mouth_area_m2"]["better"] is None
    assert rows["mouth_area_m2"]["better_text"] == "a choice"
    assert rows["path_length_m"]["better"] is None
    # Two values that print the same are not a difference: the area law error is 0.00
    # percent on both runs, and naming a winner on it would be noise (HORN-231).
    area = rows["area_law_percent"]
    assert area["better"] is None
    assert area["better_text"] == "even"
    assert area["delta"] == 0.0


def test_the_level_note_names_the_drive_and_the_stored_distance(diary_root):
    """The same design twice: one drive, one stored distance, and the note says both."""
    short = _ids(diary_root)[0]

    rows = {row["key"]: row for row in diary.compare(diary_root, short, short)["rows"]}

    level = rows["spl_mean_db"]
    assert level["note"].startswith("at ") and level["note"].endswith(" m")
    assert level["better_text"] == "even"


def test_a_metric_one_run_does_not_carry_is_left_out(diary_root, tmp_path):
    short, long = _ids(diary_root)
    root = tmp_path / "runs"
    for run_id in (short, long):
        shutil.copytree(Path(diary_root) / run_id, root / run_id)
    target = root / long / "state.json"
    raw = json.loads(target.read_text(encoding="utf-8"))
    raw.pop("architecture_candidates", None)
    target.write_text(json.dumps(raw), encoding="utf-8")

    out = diary.compare(root, short, long)

    keys = [row["key"] for row in out["rows"]]
    assert "mouth_area_m2" not in keys and "spl_mean_db" in keys
    assert all(row["a"] is not None and row["b"] is not None for row in out["rows"])


def test_a_comparison_without_a_readable_run_says_so(diary_root, tmp_path):
    out = diary.compare(tmp_path, "run_nope", _ids(diary_root)[0])
    assert out["rows"] is None
    assert "no readable state" in out["reason"]


def test_a_comparison_across_two_schemas_is_refused(diary_root, tmp_path):
    short, long = _ids(diary_root)
    root = tmp_path / "runs"
    for run_id in (short, long):
        shutil.copytree(Path(diary_root) / run_id, root / run_id)
    target = root / long / "state.json"
    raw = json.loads(target.read_text(encoding="utf-8"))
    raw["schema_version"] = "1.1"
    target.write_text(json.dumps(raw), encoding="utf-8")

    out = diary.compare(root, short, long)

    assert out["rows"] is None
    assert "not comparable" in out["reason"]


def test_two_horns_are_labelled_and_the_built_deltas_named(two_horns):
    """A different mouth and a different fold: both curves labelled, both built deltas.

    The overlay names each curve, and the comparison table is the built difference the
    Diary had no row for: the mouth each run was built for, the mass and the panels its
    design needs.
    """
    brief = next(p for p in Path(two_horns).iterdir()
                 if _snapshot_value(p, "mouth_area") == 16000.0)
    small = next(p for p in Path(two_horns).iterdir()
                 if _snapshot_value(p, "mouth_area") == 9000.0)

    overlay = diary.overlay(two_horns, [brief.name, small.name])
    assert overlay["refused"] is None
    labels = [series["label"] for series in overlay["series"]]
    assert all(labels) and labels[0] != labels[1]

    table = diary.compare(two_horns, brief.name, small.name)
    rows = {row["key"]: row for row in table["rows"]}
    mouth = rows["mouth_area_m2"]
    assert mouth["a"] != mouth["b"]
    assert mouth["delta"] == round(mouth["b"] - mouth["a"], mouth["digits"])
    assert mouth["better"] is None
    assert rows["mass_kg"]["delta"] != 0.0
    assert rows["panel_count"]["delta"] != 0.0
    assert rows["panel_count"]["better_text"] in ("A", "B")


def test_historical_mouth_results_are_not_assigned_to_two_runs(two_horns):
    """Matching mouth area alone does not establish a matching 3-D result."""
    brief = next(p for p in Path(two_horns).iterdir()
                 if _snapshot_value(p, "mouth_area") == 16000.0)
    small = next(p for p in Path(two_horns).iterdir()
                 if _snapshot_value(p, "mouth_area") == 9000.0)

    out = diary.compare(two_horns, brief.name, small.name)
    rows = {row["key"]: row for row in out["rows"]}

    for key in ("spl_mean_db", "spl_variation_db"):
        row = rows[key]
        assert row["better"] is None, key
        assert row["better_text"] == "model only, not compared", key
        assert row["badge"] == "1-D model", key
        assert row["note"] is None, key
        assert row["group"] == "Quick 1-D model only", key
    sentence = out["note"]
    assert sentence.startswith("These two horns have different mouths, 0.90 and 1.60 "
                               "m2, so the quick 1-D model cannot compare them.")
    assert "In the 3-D check" not in sentence
    order = [row["key"] for row in out["rows"]]
    assert order[:2] == ["mean_3d_db", "ripple_3d_db"], order
    for key in ("mean_3d_db", "ripple_3d_db"):
        row = rows[key]
        assert row["a"] is None and row["b"] is None
        assert row["delta"] is None and row["better"] is None
        assert row["group"] == "3-D check"
    # the built numbers are the third block
    assert rows["mass_kg"]["group"] == "What differs"


def test_a_run_that_stores_no_distance_ranks_no_level(diary_root, tmp_path):
    """A run written before the distance was stored is not assumed to be at 1 m.

    The two designs keep one mouth here, so the no-distance rule is what the 1-D
    rows report: with two mouths the mouth rule speaks instead (round 3).
    """
    short, long = _ids(diary_root)
    root = tmp_path / "runs"
    shutil.copytree(Path(diary_root) / short, root / short)
    shutil.copytree(Path(diary_root) / long, root / long)
    source = json.loads((Path(diary_root) / short / "state.json").read_text(encoding="utf-8"))
    mouth = source["architecture_candidates"][0]["master"]["mouth_area_m2"]
    target = root / long / "state.json"
    raw = json.loads(target.read_text(encoding="utf-8"))
    raw["architecture_candidates"][0]["master"]["mouth_area_m2"] = mouth
    raw["validation"]["excursion"].pop("observation_distance_m", None)
    target.write_text(json.dumps(raw), encoding="utf-8")

    rows = {row["key"]: row for row in diary.compare(root, short, long)["rows"]}

    for key in ("spl_mean_db", "spl_variation_db"):
        row = rows[key]
        assert row["better"] is None, key
        assert row["better_text"] == "not ranked", key
        assert "distance" in row["note"] and "not stored" in row["note"], key
    # The distance has nothing to do with the built numbers: they stay ranked.
    assert rows["mass_kg"]["better"] in ("a", "b")


def test_two_runs_of_one_mouth_are_ranked_on_their_own_1d_level(diary_root, tmp_path):
    """The level compared is each run's own simulation, not the best-overall screen.

    ``diary_root``'s two runs carry two mouths (the length moves the mouth with
    the flare), which the mouth sentence answers.  With one mouth the level rows
    are ranked, and the number in them is the one ``simulation_runs[0]`` measured:
    the sealed box the best-overall recommendation shows is another architecture.
    """
    short, long = _ids(diary_root)
    root = tmp_path / "runs"
    for run_id in (short, long):
        shutil.copytree(Path(diary_root) / run_id, root / run_id)
    source = json.loads((Path(diary_root) / short / "state.json").read_text(encoding="utf-8"))
    mouth = source["architecture_candidates"][0]["master"]["mouth_area_m2"]
    target = root / long / "state.json"
    raw = json.loads(target.read_text(encoding="utf-8"))
    raw["architecture_candidates"][0]["master"]["mouth_area_m2"] = mouth
    target.write_text(json.dumps(raw), encoding="utf-8")

    out = diary.compare(root, short, long)
    rows = {row["key"]: row for row in out["rows"]}

    for side, run_id in (("a", short), ("b", long)):
        state = json.loads((Path(diary_root) / run_id / "state.json")
                           .read_text(encoding="utf-8"))
        metrics = state["simulation_runs"][0]["metrics"]
        for key in ("spl_mean_db", "spl_variation_db"):
            assert rows[key][side] == pytest.approx(metrics[key]), (key, side)
    level = rows["spl_mean_db"]
    assert level["better"] in ("a", "b", None)
    assert level["better_text"] in ("A", "B", "even")
    assert level["note"].startswith("at ") and level["note"].endswith(" m")
    assert rows["spl_variation_db"]["note"] == level["note"]
    assert out["note"] is None                      # one mouth: no mouth sentence
    assert out["reason"] is None


@pytest.mark.parametrize("field,value", [
    ("solver", "different-solver"),
    ("solver_version", None),
    ("boundary", "different-boundary"),
    ("radiation_angle_sr", 12.0),
    ("frequency_hz", [60.0, 100.0]),
])
def test_incompatible_or_unknown_model_is_not_ranked(diary_root, field, value):
    from copy import deepcopy
    from hornflow.app.views.build import comparison

    first, _ = _ids(diary_root)
    state = json.loads((Path(diary_root) / first / "state.json").read_text())
    other = deepcopy(state)
    other["simulation_runs"][0][field] = value
    rows = {row["key"]: row for row in comparison(state, other)}
    for key in ("spl_mean_db", "spl_variation_db"):
        assert rows[key]["better"] is None
        assert rows[key]["better_text"] == "not ranked"
        assert rows[key]["note"]


def test_different_metric_bands_are_not_ranked_when_gate_bands_match(diary_root):
    from copy import deepcopy
    from hornflow.app.views.build import comparison

    first, _ = _ids(diary_root)
    state = json.loads((Path(diary_root) / first / "state.json").read_text())
    other = deepcopy(state)
    other["constraints"]["acoustic"]["f_low_hz"] += 10
    assert state["validation"]["excursion"]["band_hz"] == other["validation"]["excursion"]["band_hz"]
    rows = {row["key"]: row for row in comparison(state, other)}
    for key in ("spl_mean_db", "spl_variation_db"):
        assert rows[key]["better"] is None
        assert "frequency band" in rows[key]["note"]


def test_the_compare_route_answers_two_runs(diary_root, live_server_factory):
    short, long = _ids(diary_root)
    srv = live_server_factory(_actions(diary_root, short))
    qa, qb = urllib.parse.quote(short), urllib.parse.quote(long)

    status, text = srv.get_text(f"/api/diary/compare?a={qa}&b={qb}")
    assert status == 200
    body = json.loads(text)
    assert body["a"]["run_id"] == short and body["b"]["run_id"] == long
    assert body["rows"] and body["reason"] is None

    status, text = srv.get_text(f"/api/diary/compare?a={qa}")
    assert status == 400
    assert json.loads(text)["error"]["code"] == "run_id_required"


def test_created_utc_falls_back_to_the_run_id(diary_root, tmp_path):
    root, run_id = _note_run(diary_root, tmp_path)
    a = _actions(root, run_id)
    update_state(a.run_dir / "state.json", lambda st: st.run.pop("created_utc", None))
    row = next(r for r in diary.timeline(root) if r["run_id"] == run_id)
    assert row["created_utc"] and "T" in row["created_utc"]


# The two picks and the clear button, clicked in the page the owner clicks (round 3).
_DIARY_PICKS_PROBE = """(function () {
  // Scoped to the Diary's own pane: the Bench draws the same comparison table
  // through this renderer now, and its copy comes first in the document (HORN-224).
  var pane = document.getElementById('pane-diary');
  var pressedA = pane.querySelector('[data-pick="a"][aria-pressed="true"]');
  var pressedB = pane.querySelector('[data-pick="b"][aria-pressed="true"]');
  var chipA = pane.querySelector('[data-picked="A"]');
  var chipB = pane.querySelector('[data-picked="B"]');
  var table = pane.querySelector('[data-compare="designs"]');
  var note = pane.querySelector('[data-compare="mouth-note"]');
  var clear = pane.querySelector('[data-clear="picks"]');
  var rows = pane.querySelectorAll('[data-compare="designs"] tr[data-metric]');
  var keys = Array.prototype.map.call(rows, function (row) {
    return row.getAttribute('data-metric'); });
  // On the comparison screen the timeline is gone, so the picks bar is the
  // record of what is picked; on the two-column screen the timeline says it.
  return { a: pressedA ? pressedA.textContent
                       : (table && chipA ? chipA.textContent : ''),
           b: pressedB ? pressedB.textContent
                       : (table && chipB ? chipB.textContent : ''),
           clear: !!clear,
           note: note ? note.textContent : '',
           first: keys.length ? keys[0] : null,
           count: keys.length };
}())"""


def test_the_two_picks_and_the_clear_button_change_the_screen(
        two_horns, live_server_factory):
    """Compare A, then Compare B, then Clear: each click changes what is on screen."""
    from dom_support import clicks as _clicks, skip_unless_available

    skip_unless_available()
    brief = next(p for p in Path(two_horns).iterdir()
                 if _snapshot_value(p, "mouth_area") == 16000.0)
    small = next(p for p in Path(two_horns).iterdir()
                 if _snapshot_value(p, "mouth_area") == 9000.0)
    srv = live_server_factory(_actions(two_horns, brief.name))
    url = srv.base + "/viewer/viewer.html?tab=diary"
    pick_a = '.diary-row[data-run="%s"] [data-pick="a"]' % brief.name
    pick_b = '.diary-row[data-run="%s"] [data-pick="b"]' % small.name

    values, errors = _clicks(url, steps=[
        (pick_a, _DIARY_PICKS_PROBE,
         '''!!document.querySelector('[data-picked="A"]')'''),
        (pick_b, _DIARY_PICKS_PROBE,
         '''!!((document.querySelector('#pane-diary [data-compare="mouth-note"]') || {}).textContent)'''),
        ('[data-clear="picks"]', _DIARY_PICKS_PROBE,
         '''!document.querySelector('[data-clear="picks"]')'''),
    ], width=1280)

    picked_a, picked_both, cleared = values
    assert "Chosen as A" in picked_a["a"], picked_a
    assert picked_a["b"] == "", picked_a
    assert picked_a["clear"] is True
    # The comparison screen has no timeline: the picks bar names both runs, and
    # the row above the table carries the mouth sentence (mockup 08, HORN-247).
    assert picked_both["a"].startswith("A:"), picked_both
    assert picked_both["b"].startswith("B:"), picked_both
    assert "different mouths" in picked_both["note"], picked_both
    assert picked_both["first"] == "mean_3d_db", picked_both
    assert picked_both["count"] >= 4, picked_both
    assert cleared["a"] == "" and cleared["b"] == "", cleared
    assert cleared["clear"] is False and cleared["note"] == "", cleared
    assert cleared["count"] == 0, cleared
    assert errors == [], errors
