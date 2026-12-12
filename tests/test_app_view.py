"""M1-M3 tests: the app view model, the tab shell, and the static Workflow tab.

Run standalone:  python3 tests/test_app_view.py
Under pytest:    python3 -m pytest tests/test_app_view.py -q
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow.app import view as V                                          # noqa: E402
from hornflow.viz import export as viz_export                               # noqa: E402
from hornflow.workflow import run_pipeline                                  # noqa: E402

EXAMPLE = ROOT / "params" / "horn_jbl_1200b.yaml"
FIXTURE = ROOT / "tests" / "fixtures" / "app_view" / "jbl_state_trimmed.json"
FIXED_NOW = "2026-10-03T00:00:00+00:00"


def _state(**over):
    """The trimmed real run state, optionally patched."""
    s = json.loads(FIXTURE.read_text(encoding="utf-8"))
    for dotted, value in over.items():
        keys = dotted.split(".")
        cur = s
        for k in keys[:-1]:
            cur = cur.setdefault(k, {})
        cur[keys[-1]] = value
    return s


def _built(state=None, **kw):
    kw.setdefault("now", FIXED_NOW)
    return V.build_view(state if state is not None else _state(), **kw)


# ---------------------------------------------------------------------------
#  Phase 1b - completion is computed by the model, never by the UI
# ---------------------------------------------------------------------------
# The regression this section locks down: the old W4 showed "wave A complete"
# while several required values were blank, because the model marked a group
# blocking only on a *first run* and counted any non-null value as answered.
def test_wave_a_is_not_complete_while_required_values_are_unanswered():
    """The contradictory-W4 regression fixture.

    The real JBL run resolves 7 of the 20 required answers from the run state.
    The model must therefore say wave A is NOT complete and must name the
    blockers - the old model said the opposite.
    """
    view = _built()
    c = view["completion"]
    assert c["run_exists"] is True
    assert c["complete"] is False
    assert c["wave_a_complete"] is False
    assert c["required_fields_total"] == 20
    assert c["required_fields_answered"] == 7
    assert c["blocker_count"] == 13
    assert all(not q["complete"] for q in view["questions"])
    # every blocker names the group, the internal key and a human label
    for b in c["blockers"]:
        assert b["group"] and b["field"] and b["label"]
    # and the header numbers agree with the group rows
    cs = view["current_state"]
    assert cs["wave_a_complete"] is False
    assert cs["required_fields_answered"] == 7
    assert cs["required_fields_total"] == 20
    assert cs["blocker_count"] == 13


def test_first_run_reports_zero_of_twenty_required():
    view = V.first_run_view(project="JBL 1200B", now=FIXED_NOW)
    c = view["completion"]
    assert c["run_exists"] is False
    assert c["required_fields_answered"] == 0
    assert c["required_fields_total"] == 20
    assert c["complete"] is False and c["wave_a_complete"] is False
    assert c["blocker_count"] == 20
    assert view["current_state"]["questions_complete"] is False


def test_unknown_never_counts_as_answered():
    view = _built()
    for q in view["questions"]:
        for f in q["fields"]:
            if f["status"] == "UNKNOWN":
                assert f["accepted"] is False
                assert f["provenance"] is None
                assert f["source"] is None


def test_group_complete_only_when_every_required_field_is_accepted():
    """A group flips to complete only when its last required field arrives."""
    state = _state()
    partial = _built(state, brief={"constraints": {"acoustic": {
        "f_low_hz": 60.0, "f_high_hz": 200.0}}})["questions"]
    g = {q["id"]: q for q in partial}["Q-TGT-01/02"]
    assert g["required_total"] == 4
    assert g["required_answered"] == 2
    assert g["complete"] is False
    assert g["blocked_by"] == ["spl_continuous_db", "measurement_distance_m"]

    full = _built(state, brief={"constraints": {"acoustic": {
        "f_low_hz": 60.0, "f_high_hz": 200.0}},
        "spl_continuous_db": 120.0,
        "measurement_distance_m": 1.0})["questions"]
    g2 = {q["id"]: q for q in full}["Q-TGT-01/02"]
    assert g2["required_answered"] == 4
    assert g2["complete"] is True
    assert g2["blocked_by"] == []
    assert g2["first_unanswered"] is None
    # and the field-level model agrees
    fields = {f["key"]: f for f in g2["fields"]}
    assert fields["spl_continuous_db"]["accepted"] is True
    assert fields["spl_continuous_db"]["source"] == "brief"
    assert fields["spl_continuous_db"]["provenance"] == "USER_INPUT"
    assert fields["spl_continuous_db"]["confidence"] == 1.0


def test_a_pathless_required_field_is_answerable_from_the_brief():
    """Regression: path-less required fields must not be permanently unanswerable."""
    view = V.first_run_view(now=FIXED_NOW,
                            brief={"max_width_mm": 600.0, "max_height_mm": 900.0,
                                   "max_depth_mm": 1500.0, "max_mass_kg": 60.0,
                                   "method": "plywood"})
    g = {q["id"]: q for q in view["questions"]}["Q-PHY-01/02+Q-MFG-01"]
    assert g["complete"] is True, g["blocked_by"]
    assert g["required_answered"] == 5


def test_optional_blank_does_not_block_completion():
    """Optional blanks never block; a required sibling still does."""
    view = _built()
    by_id = {q["id"]: q for q in view["questions"]}

    proj = by_id["Q-PRJ-01"]
    pf = {f["key"]: f for f in proj["fields"]}
    assert pf["transport_orientation"]["required"] is False
    assert pf["boundary"]["required"] is True
    assert "transport_orientation" not in proj["blocked_by"]
    assert set(proj["blocked_by"]) == {"deployment", "boundary",
                                       "operating_orientation"}

    env = by_id["Q-PHY-01/02+Q-MFG-01"]
    ef = {f["key"]: f for f in env["fields"]}
    assert ef["max_external_volume_m3"]["required"] is False
    assert ef["max_width_mm"]["required"] is True
    assert "max_external_volume_m3" not in env["blocked_by"]
    assert set(env["blocked_by"]) == {"max_width_mm", "max_height_mm",
                                      "max_mass_kg"}
    # 20 required of 23 declared fields: exactly the three optional ones drop out
    assert view["completion"]["required_fields_total"] == 20
    assert sum(len(q["fields"]) for q in view["questions"]) == 23


def test_next_required_field_is_the_first_blocker_with_a_label():
    for view in (_built(), V.first_run_view(now=FIXED_NOW)):
        nxt = view["completion"]["next_required_field"]
        assert nxt == view["completion"]["blockers"][0]
        assert nxt["field"] == "deployment"
        assert nxt["label"] == "What is it for?"


def test_wave_completion_requires_every_required_group():
    c = V.first_run_view(now=FIXED_NOW)["completion"]
    wave = c["waves"]["A"]
    assert wave["required_groups"] == 5
    assert wave["complete_groups"] == 0
    assert wave["complete"] is False
    assert len(wave["blocked_by"]) == 5


def test_completion_is_emitted_by_the_model_not_derived_in_the_ui():
    """The Workflow renderer must read completion, never compute it."""
    js = (ROOT / "hornflow" / "viz" / "viewer" / "ui" / "app.js").read_text(
        encoding="utf-8")
    assert "completion" in js
    for forbidden in ("fields_answered >=", "required_answered ===",
                      "required_total -", "blockers.length === 0"):
        assert forbidden not in js, forbidden

# ---------------------------------------------------------------------------
#  M1 - determinism (the golden contract)
# ---------------------------------------------------------------------------
def test_view_is_byte_identical_for_the_same_state():
    a = V.to_json(_built())
    b = V.to_json(_built())
    assert a == b
    assert a.endswith("\n")


def test_view_json_keys_are_sorted_and_reparse():
    text = V.to_json(_built())
    assert json.loads(text) == _built()
    keys = re.findall(r'^  "([a-z_]+)":', text, re.M)
    assert keys == sorted(keys), keys


def test_generated_utc_does_not_leak_into_the_rest():
    a = _built(now="2026-01-01T00:00:00+00:00")
    b = _built(now="2030-12-31T23:59:59+00:00")
    assert a["generated_utc"] != b["generated_utc"]
    del a["generated_utc"], b["generated_utc"]
    assert a == b


def test_emit_view_round_trips(tmp_path):
    view = _built()
    path = V.emit_view(view, tmp_path / "app_view.json")
    assert path.is_file()
    assert V.to_json(json.loads(path.read_text(encoding="utf-8"))) == V.to_json(view)

# ---------------------------------------------------------------------------
#  M1 - first_run fixture and sections
# ---------------------------------------------------------------------------
def test_first_run_fixture_has_no_run_and_five_blocking_questions():
    view = V.first_run_view(project="demo", now=FIXED_NOW)
    assert view["mode"] == "first_run"
    assert view["run"] is None
    assert len(view["questions"]) == 5
    assert all(q["required"] for q in view["questions"])
    assert all(q["blocking"] for q in view["questions"])
    assert all(f["value"] is None and f["status"] == "UNKNOWN"
               for q in view["questions"] for f in q["fields"])
    assert view["next_action"]["label"] == "Answer the required questions"
    assert len(view["next_action"]["blockers"]) == 5
    assert view["manual_bem"]["available"] is False
    assert view["gates"] and all(g["status"] == "pending" for g in view["gates"])


def test_first_run_is_deterministic():
    assert V.to_json(V.first_run_view(now=FIXED_NOW)) == \
           V.to_json(V.first_run_view(now=FIXED_NOW))


def test_questions_resolve_from_the_run_state():
    view = _built()
    by_id = {q["id"]: q for q in view["questions"]}
    fields = {f["key"]: f for f in by_id["Q-TGT-01/02"]["fields"]}
    assert fields["f_min_hz"]["value"] == 60.0
    assert fields["f_max_hz"]["value"] == 200.0
    assert fields["f_min_hz"]["status"] == "FIXED"
    assert fields["f_min_hz"]["source"] == "run_state"
    assert fields["spl_continuous_db"]["value"] is None      # not in the audit yet


def test_questions_carry_human_labels_and_the_internal_key():
    """The primary label is human-readable; the key stays for a tooltip only."""
    view = _built()
    for q in view["questions"]:
        for f in q["fields"]:
            assert f["label"] and f["label"] != f["key"]
            assert f["key"], "the internal key must survive for a tooltip"
    by_id = {q["id"]: q for q in view["questions"]}
    fields = {f["key"]: f for f in by_id["Q-TGT-01/02"]["fields"]}
    assert fields["f_min_hz"]["label"] == "Lowest required frequency"
    assert fields["f_min_hz"]["unit"] == "Hz"


def test_gates_cover_all_sixteen_stages_and_flag_the_optional_one():
    view = _built()
    assert len(view["gates"]) == 16
    assert [g["stage"] for g in view["gates"] if g["optional"]] == \
        ["THREE_DIMENSIONAL_VERIFICATION"]
    assert view["gates"][0]["stage"] == "INPUT_AUDIT"
    assert view["gates"][-1]["stage"] == "REPORT_AND_EXPORT"


def _state_with_bem(state_name, **extra):
    """The fixture with the manual-solve state forced (the fixture is BEM_VALIDATED)."""
    s = _state()
    s["validation"]["bem_manual"]["state"] = state_name
    s["validation"]["bem_manual"].update(extra)
    return s


def test_mode_and_manual_bem_are_derived_from_the_state():
    view = _built()
    assert view["mode"] == "review"                 # fixture ends BEM_VALIDATED
    mb = view["manual_bem"]
    assert mb["available"] is True and mb["state"] == "BEM_VALIDATED"
    assert mb["chain"][0] == "GUI_REQUIRED" and mb["chain"][-1] == "BEM_VALIDATED"
    assert len(mb["checklist"]) == 9
    assert "GUI" in (mb["reason"] or "")
    # the open (manual) phase is a different mode on the same shape
    assert V.build_view(_state_with_bem("GUI_REQUIRED"), now=FIXED_NOW)["mode"] == \
        "manual_bem"
    # a failed stage wins over everything
    s = _state_with_bem("GUI_REQUIRED")
    s["stages"]["PHYSICAL_FEASIBILITY"] = {"status": "failed", "detail": "FEASIBILITY"}
    assert V.build_view(s, now=FIXED_NOW)["mode"] == "blocked"


def test_an_old_run_with_a_retired_state_reads_as_the_migrated_one():
    """3.9: a state file from before 2026-12-01 loads, and is not rewritten on disk."""
    old = _state_with_bem("MANUAL_SOLVE_COMPLETED")
    view = V.build_view(old, now=FIXED_NOW)

    assert view["manual_bem"]["state"] == "VIPS_IMPORTED"
    assert view["import_panel"]["state"] == "VIPS_IMPORTED"
    # the documented chain is the current one, whatever the file says
    assert view["manual_bem"]["chain"][0] == "GUI_REQUIRED"
    assert "MANUAL_SOLVE_COMPLETED" not in view["manual_bem"]["chain"]
    # reading migrated it in memory only: the caller's state is untouched
    assert old["validation"]["bem_manual"]["state"] == "MANUAL_SOLVE_COMPLETED"
    # the earlier retired name lands on the state it used to precede
    assert V.build_view(_state_with_bem("INPUTS_GENERATED"),
                        now=FIXED_NOW)["manual_bem"]["state"] == "GUI_REQUIRED"


def test_import_panel_carries_the_cli_command():
    ip = _built()["import_panel"]
    assert ip["available"] is False                # the static host cannot mutate
    assert ip["export_dir"].endswith("bem/export")
    assert ip["command"].startswith("python3 -m hornflow.cli import ")
    assert ip["command"].endswith("bem/export")
    assert ip["last_source"] and ip["last_utc"]    # the fixture records a real import
    # ready only while the manual phase is open
    assert V.build_view(_state_with_bem("MANUAL_SOLVE_PENDING"),
                        now=FIXED_NOW)["import_panel"]["ready"] is True
    assert ip["ready"] is False


def test_outcome_reads_checks_and_metrics_from_validation():
    state = _state()
    state["validation"]["bem_manual"] = {
        "state": "BEM_REJECTED", "validation_passed": True, "tolerance_db": 6.0,
        "source": "Akabak-Rad1_23Sept26-Mic1.vips",
        "imported_utc": "2026-10-03T18:00:00+00:00",
        "checks": [{"name": "expected_file_exists", "passed": True, "severity": "hard",
                    "detail": "10 file(s)"}],
        "metrics": {"curve": "Mic1", "n_points": 24, "band_hz": [60.0, 200.0],
                    "mean_diff_db": -8.68, "worst_diff_db": 11.64, "tolerance_db": 6.0},
        "warnings": [],
    }
    view = V.build_view(state, now=FIXED_NOW)
    oc = view["outcome"]
    assert oc["bem"] == "BEM_REJECTED"
    assert oc["exit"] == "re_export_or_relax_tolerance"
    assert oc["evidence"] == "BEM_SIMULATION"
    assert oc["metrics"]["worst_diff_db"] == 11.64
    assert len(oc["checks"]) == 1
    assert view["current_state"]["bem_state"] == "BEM_REJECTED"


def test_next_action_rules_first_match_wins():
    def label(state):
        return V.build_view(state, now=FIXED_NOW)["next_action"]["label"]

    assert label(_state_with_bem("GUI_REQUIRED")) == "Run the 3-D check"
    assert label(_state_with_bem("MANUAL_SOLVE_PENDING")) == "Import & validate (.vips)"
    # the retired name still reads: it is migrated in memory to VIPS_IMPORTED, so the
    # whole-panel answer is the one that state gives (3.9)
    assert label(_state_with_bem("MANUAL_SOLVE_COMPLETED")) == \
        label(_state_with_bem("VIPS_IMPORTED"))

    s = _state_with_bem("BEM_REJECTED", metrics={
        "curve": "Mic1", "n_points": 10, "worst_diff_db": 11.6, "mean_diff_db": -8.7,
        "tolerance_db": 6.0, "band_hz": [60.0, 200.0]})
    assert label(s) == "Re-export and retry"

    assert label(_state()) == "Mark decided"          # fixture is BEM_VALIDATED

    s = _state_with_bem("GUI_REQUIRED")               # a failed stage outranks all
    s["stages"]["PHYSICAL_FEASIBILITY"] = {"status": "failed", "detail": "FEASIBILITY"}
    assert label(s).startswith("Re-run from")


def test_annotations_are_consistent_and_default_to_metres():
    a = V.annotations_for(_state())
    assert a["units"] == "m"
    assert abs(a["path_length_m"] - 1.499) < 1e-6
    # w * h == area and w / h == aspect
    assert abs(a["mouth_width_mm"] * a["mouth_height_mm"] / 1e6
               - a["mouth_area_cm2"] / 1e4) < 1e-6
    assert abs((a["mouth_width_mm"] / a["mouth_height_mm"]) - a["aspect"]) < 1e-9
    assert a["bbox_m"] and len(a["bbox_m"]) == 3
    assert a["bends"] and a["bends"][0]["angle_deg"] > 0


def test_viewer_features_default_to_metres_with_a_visible_mm_toggle():
    feats = _built()["viewer"]["features"]
    assert feats["units"] == "m"
    assert feats["mm_toggle"] is True
    assert feats["dimensions"] is True
    assert feats["compare"] is False           # not in this milestone


# ---------------------------------------------------------------------------
#  M2 - the tab shell (template + generation)
# ---------------------------------------------------------------------------
TEMPLATE = ROOT / "hornflow" / "viz" / "viewer" / "index.html"
EMBED_RE = re.compile(
    r'<script id="app_view" type="application/json">(.*?)</script>', re.S)


def _embedded(html: str):
    m = EMBED_RE.search(html)
    return None if m is None else m.group(1)


def _candidate():
    import numpy as np
    from hornflow import config, fold
    from hornflow.architecture.front_loaded import build_master
    p = config.load(EXAMPLE)
    _, master = build_master(p, "folded_horn")
    return fold.StraightFold().generate(master, {"wall_mm": 18.0})[0]


def test_template_has_the_six_tabs_and_the_placeholders():
    tpl = TEMPLATE.read_text(encoding="utf-8")
    for tab in ('data-pane="bench"', 'data-pane="viewer"', 'data-pane="workflow"',
                'data-pane="diary"', 'data-pane="build"', 'data-pane="sound"'):
        assert tab in tpl, tab
    assert 'data-pane="results"' not in tpl
    assert "__APP_VIEW__" in tpl
    assert '__GLB_B64__' in tpl and "__TITLE__" in tpl
    assert 'src="ui/app.js"' in tpl and 'href="ui/app.css"' in tpl
    for pane in ("bench", "viewer", "workflow", "diary", "build", "sound"):
        assert 'id="pane-%s"' % pane in tpl, pane
    assert 'id="run-picker"' in tpl
    assert 'id="btnDims"' in tpl and 'id="btnUnits"' in tpl


def test_existing_viewer_controls_are_untouched():
    """The viewer's own script and panel must survive the shell addition.

    One control is deliberately gone: the Cutaway button is not built for now
    (mockup 02, HORN-188), so neither its handler nor the clipping plane it drove
    is asserted here.  The renderer keeps the clipping capability.
    """
    tpl = TEMPLATE.read_text(encoding="utf-8")
    for marker in ('renderer.localClippingEnabled = true',
                   'new THREE.GLTFLoader().parse(b64ToArrayBuffer(B64)',
                   "document.getElementById('btnTransparent').onclick",
                   "document.getElementById('btnReset').onclick",
                   '(function loop(){ requestAnimationFrame(loop)',
                   '<div id="view"><div id="info"></div></div>',
                   '<div id="panel">'):
        assert marker in tpl, marker
    assert "btnCut" not in tpl, "the Cutaway button is not built for now"
    # the viewer pane wraps the original markup, in order
    assert tpl.index('<section class="pane" id="pane-viewer"') < tpl.index('<div id="wrap">')


def test_write_viewer_without_app_view_keeps_only_the_viewer(tmp_path):
    out = viz_export.write_viewer(_candidate(), tmp_path / "viewer", title="t")
    html = Path(out["viewer"]).read_text(encoding="utf-8")
    assert _embedded(html) == ""              # empty -> app.js hides the other tabs
    assert (tmp_path / "viewer" / "ui" / "app.js").is_file()
    assert (tmp_path / "viewer" / "ui" / "app.css").is_file()
    assert (tmp_path / "viewer" / "vendor" / "three.min.js").is_file()
    assert (tmp_path / "viewer" / "scene.glb").is_file()


def test_write_viewer_embeds_a_parseable_view_model(tmp_path):
    view = V.first_run_view(project="demo", now=FIXED_NOW)
    out = viz_export.write_viewer(_candidate(), tmp_path / "viewer", app_view=view)
    html = Path(out["viewer"]).read_text(encoding="utf-8")
    embedded = json.loads(_embedded(html))
    assert embedded["view_schema"] == V.VIEW_SCHEMA
    assert embedded["mode"] == "first_run"
    assert len(embedded["questions"]) == 5
    assert embedded["annotations"]["units"] == "m"      # merged in by the writer


def test_embedded_json_cannot_break_out_of_the_script_tag(tmp_path):
    view = V.first_run_view(now=FIXED_NOW)
    view["project"]["name"] = "evil</script><script>alert(1)</script>"
    out = viz_export.write_viewer(_candidate(), tmp_path / "viewer", app_view=view)
    html = Path(out["viewer"]).read_text(encoding="utf-8")
    assert "<\\/script>" in html
    assert html.count('<script id="app_view"') == 1
    assert json.loads(_embedded(html))["project"]["name"].endswith("</script>")


# ---------------------------------------------------------------------------
#  M3 - the static Workflow tab, generated from a real run
# ---------------------------------------------------------------------------
def test_app_js_is_syntactically_valid():
    import shutil
    import subprocess
    node = shutil.which("node")
    if not node:
        return                                    # optional tool: nothing to check
    app_js = ROOT / "hornflow" / "viz" / "viewer" / "ui" / "app.js"
    res = subprocess.run([node, "--check", str(app_js)], capture_output=True)
    assert res.returncode == 0, res.stderr.decode()


def test_pipeline_emits_a_consistent_view_model_and_shell(tmp_path):
    s = run_pipeline(EXAMPLE, out_root=tmp_path, limits={"wall_mm": 18.0})
    vdir = Path(s["run_dir"]) / "deliverables" / "viewer"

    # the standalone model and the embedded copy must agree exactly
    standalone = json.loads((vdir / "app_view.json").read_text(encoding="utf-8"))
    html = (vdir / "viewer.html").read_text(encoding="utf-8")
    embedded = json.loads(_embedded(html))
    assert embedded == standalone

    # the shell assets travel with the run
    assert (vdir / "ui" / "app.js").is_file()
    assert (vdir / "ui" / "app.css").is_file()

    # the Workflow tab has everything it renders from
    for key in ("gates", "questions", "manual_bem", "import_panel", "outcome",
                "current_state", "next_action", "rerun", "artifacts", "annotations"):
        assert key in standalone, key
    assert len(standalone["gates"]) == 16
    assert len(standalone["questions"]) == 5
    assert standalone["mode"] == "manual_bem"          # a fresh run stops at the GUI
    assert standalone["manual_bem"]["state"] == "GUI_REQUIRED"
    assert standalone["next_action"]["label"] == "Run the 3-D check"
    assert standalone["viewer"]["features"]["units"] == "m"
    # read-only: no mutating action is offered by the static host
    assert standalone["import_panel"]["available"] is False


def test_pipeline_state_and_view_agree_on_the_manual_state(tmp_path):
    s = run_pipeline(EXAMPLE, out_root=tmp_path, limits={"wall_mm": 18.0})
    run_dir = Path(s["run_dir"])
    state = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))
    view = json.loads((run_dir / "deliverables" / "viewer"
                       / "app_view.json").read_text(encoding="utf-8"))
    assert view["current_state"]["bem_state"] == state["validation"]["bem_manual"]["state"]
    assert view["current_state"]["run_id"] == state["run"]["run_id"]
    assert view["outcome"]["hard_gates"] == \
        state["final_recommendations"]["hard_gates_passed"]
    staged = {g["stage"]: g["status"] for g in view["gates"]}
    assert set(staged) == set(state["stages"])
    assert all(staged[k] == state["stages"][k]["status"] for k in staged)


def test_app_js_falls_back_to_viewer_only_when_there_is_no_view_model():
    """Backward compatibility: no app_view -> only the Viewer tab is shown."""
    js = (ROOT / "hornflow" / "viz" / "viewer" / "ui" / "app.js").read_text(
        encoding="utf-8")
    assert "if (!raw) { viewerOnly(); return; }" in js
    assert "catch (e) { viewerOnly(); return; }" in js
    assert "if (!view || !view.view_schema) { viewerOnly(); return; }" in js
    # viewerOnly() drops every pane except viewer and activates the viewer
    assert "b.getAttribute('data-pane') !== 'viewer'" in js
    assert "b.parentNode.removeChild(b)" in js
    assert "activate('viewer')" in js


def test_old_runs_without_a_shell_still_open(tmp_path):
    """A viewer.html written before this change has no tabs and must stay valid."""
    html = viz_export.write_viewer(_candidate(), tmp_path / "viewer")["viewer"]
    text = Path(html).read_text(encoding="utf-8")
    # strip the app view the way an old run would have it
    text = EMBED_RE.sub("", text)
    assert "btnDims" in text or "btnTransparent" in text
    assert "renderer.localClippingEnabled" in text
    assert (tmp_path / "viewer" / "scene.glb").is_file()


def test_view_model_survives_a_full_import_cycle(tmp_path):
    """After --bem-import the run re-emits a model that shows the outcome."""
    from hornflow.workflow import bem_import
    s = run_pipeline(EXAMPLE, out_root=tmp_path, limits={"wall_mm": 18.0})
    run_dir = Path(s["run_dir"])
    view = json.loads((run_dir / "deliverables" / "viewer"
                       / "app_view.json").read_text(encoding="utf-8"))
    ref = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))["simulation_runs"][0]

    import numpy as np
    freqs = list(np.asarray(ref["frequency_hz"], dtype=float)[:10])
    spls = list(np.asarray(ref["spl_db"], dtype=float)[:10])
    export = run_dir / "deliverables" / "bem" / "export"
    export.mkdir(parents=True, exist_ok=True)
    rows = [(f, 20e-6 * 1.4142135623730951 * 10 ** ((v + 1.0) / 20.0), 0.0)
            for f, v in zip(freqs, spls)]
    # a faithful AKABAK export: header timestamp, a Graph_Caption naming the Mic,
    # and the Graph_Group the run's provenance is now checked against (audit B4)
    lines = ["// Akabak-Demo   Spectrum Data  1/1/2030 12:00:00 PM",
             "SourceDesc=VACS_Data_Text", "Data_Format=Complex",
             "Data_LevelType=SoundPressure", "Data_AbscUnit=Hz", "Data_BaseUnit=Pa",
             'Data_Legend="Mic1; x=0"',
             'Graph_Caption="Mic Curve (point) - Mic1"',
             'Graph_Group="AKABAK-t $$$ID1$$$"', "Data"]
    lines += [" ".join(f"{x:.10g}" for x in r) for r in rows]
    lines += ["Data_End", ""]
    (export / "Akabak-t-Mic1.vips").write_bytes(
        "\n".join(lines).replace("\n", "\r\n").encode("utf-8"))

    res = bem_import.import_into_run(run_dir, export, tolerance_db=6.0)
    assert res["state"] == "BEM_VALIDATED"

    after = V.build_view(json.loads((run_dir / "state.json").read_text()), now=FIXED_NOW)
    assert after["current_state"]["bem_state"] == "BEM_VALIDATED"
    assert after["mode"] == "review"
    assert after["outcome"]["checks"] and after["outcome"]["metrics"]
    # the two horns tie, so the critic rejects the preference-decided winner, and
    # the report says so; the decision is still the owner's next step (D4)
    critic = {c["check"]: c for c in after["outcome"]["critic"]}
    assert critic["preference_not_decisive"]["passed"] is False
    assert critic["preference_not_decisive"]["severity"] == "reject"
    assert after["next_action"]["label"] == "Mark decided"



# ---------------------------------------------------------------------------
#  --emit-ui: refresh the shell of a finished run without re-running
# ---------------------------------------------------------------------------
def test_emit_ui_refreshes_a_finished_run(tmp_path):
    from hornflow.app import emit as emit_mod
    s = run_pipeline(EXAMPLE, out_root=tmp_path, limits={"wall_mm": 18.0})
    run_dir = Path(s["run_dir"])
    vdir = run_dir / "deliverables" / "viewer"
    glb_before = (vdir / "scene.glb").read_bytes()

    res = emit_mod.emit_ui_for_run(run_dir, now=FIXED_NOW)
    assert Path(res["files"]["viewer"]).is_file()
    assert res["view"]["run"]["run_id"] == s["run_id"]
    # the geometry is reused, not rebuilt
    assert (vdir / "scene.glb").read_bytes() == glb_before
    # and the standalone model still matches the embedded copy
    standalone = json.loads((vdir / "app_view.json").read_text(encoding="utf-8"))
    assert json.loads(_embedded((vdir / "viewer.html").read_text(encoding="utf-8"))) \
        == standalone
    assert standalone["generated_utc"] == FIXED_NOW


def test_emit_ui_does_not_touch_state(tmp_path):
    from hornflow.app import emit as emit_mod
    s = run_pipeline(EXAMPLE, out_root=tmp_path, limits={"wall_mm": 18.0})
    state_path = Path(s["run_dir"]) / "state.json"
    before = state_path.read_bytes()
    emit_mod.emit_ui_for_run(Path(s["run_dir"]))
    assert state_path.read_bytes() == before


def test_emit_ui_requires_a_run(tmp_path):
    from hornflow.app import emit as emit_mod
    try:
        emit_mod.emit_ui_for_run(tmp_path / "nope")
        assert False, "expected FileNotFoundError"
    except FileNotFoundError as exc:
        assert "state.json" in str(exc)

def test_refresh_run_keeps_the_report_when_the_viewer_cannot_be_rebuilt(tmp_path):
    """Either output may be missing; neither may stop the other (review of #22)."""
    from hornflow.app import emit as emit_mod

    s = run_pipeline(EXAMPLE, out_root=tmp_path, limits={"wall_mm": 18.0})
    run_dir = Path(s["run_dir"])
    (run_dir / "deliverables" / "viewer" / "scene.glb").unlink()

    res = emit_mod.refresh_run(run_dir)
    assert res["viewer"] is None
    assert res["errors"] and res["errors"][0]["part"] == "viewer"
    assert res["report"] and Path(res["report"]).is_file()



# ---------------------------------------------------------------------------
#  Phase 1 Task 5 - the tables the Results tab renders, from the model
# ---------------------------------------------------------------------------
def test_view_tables_match_state():
    st = _state()
    st["architecture_candidates"] = [
        {"architecture_id": "folded_horn", "display_name": "Folded folded_horn",
         "feasible": True,
         "metrics": {"spl_mean_db": 100.0, "spl_variation_db": 4.0}},
        {"architecture_id": "sealed_box", "display_name": "Sealed box",
         "feasible": True,
         "metrics": {"spl_mean_db": 97.0, "spl_variation_db": 4.0}},
    ]
    st["sensitivity_runs"] = [{
        "limit": "passband_bottom", "unit": "Hz", "override": "target.f_low",
        "stricter": {"target.f_low": 69.0, "no_effect": False},
        "relaxed": {"target.f_low": 51.0, "no_effect": False},
        "delta_relaxed": {"spl_mean_db_delta": -0.94},
    }]
    tables = V.build_view(st, now=FIXED_NOW)["tables"]
    assert set(tables) == {"architecture", "decisive_winner", "sensitivity",
                           "winner_note"}
    rows = tables["architecture"]
    assert [r["architecture_id"] for r in rows] == ["folded_horn", "sealed_box"]
    for row in rows:
        assert set(row) == {"architecture_id", "display_name", "feasible",
                            "raw_score", "score", "decisive"}
    assert rows[0]["score"] > rows[1]["score"]
    assert tables["decisive_winner"] == "folded_horn"
    assert [r["decisive"] for r in rows] == [True, False]
    sens = tables["sensitivity"][0]
    assert set(sens) == {"limit", "label", "unit", "digits", "stricter", "relaxed",
                         "follows", "delta_relaxed", "no_effect", "note"}
    assert sens["label"] == "Lowest frequency"          # T1: no key on screen
    assert "_" not in sens["label"]
    assert sens["stricter"] == 69.0 and sens["relaxed"] == 51.0
    assert sens["unit"] == "Hz" and sens["digits"] == 0
    assert sens["follows"] is None
    assert sens["no_effect"] is False and sens["note"] is None


def test_the_mouth_area_lever_is_shown_in_m2():
    """The row is named by the quantity its numbers belong to, with the area that
    follows beside it, both as stored (owner ruling, T16)."""
    st = _state()
    st["sensitivity_runs"] = [{
        "limit": "mouth_area", "unit": "Hz", "override": "target.fc",
        "base": {"mouth_area_cm2": 15987.5},
        "stricter": {"target.fc": 71.3,
                     "geometry_changed": {"mouth_area_cm2": 10656.1}},
        "relaxed": {"target.fc": 52.7,
                    "geometry_changed": {"mouth_area_cm2": -6394.2}},
        "delta_relaxed": {"spl_mean_db_delta": -0.2},
    }]

    row = V.build_view(st, now=FIXED_NOW)["tables"]["sensitivity"][0]

    assert row["label"] == "Flare cutoff" and row["unit"] == "Hz"
    assert row["digits"] == 1
    assert row["stricter"] == 71.3 and row["relaxed"] == 52.7
    assert row["follows"]["label"] == "Mouth area"
    assert row["follows"]["unit"] == "m2" and row["follows"]["digits"] == 2
    assert round(row["follows"]["base"], 2) == 1.60
    assert round(row["follows"]["stricter"], 2) == 2.66
    assert round(row["follows"]["relaxed"], 2) == 0.96


def test_the_tables_use_the_stored_decisive_winner():
    """The view reads the pipeline's stored call, not a second opinion (HORN-69)."""
    st = _state()
    st["architecture_candidates"] = [
        {"architecture_id": "folded_horn", "display_name": "Folded", "feasible": True,
         "metrics": {"spl_mean_db": 100.0, "spl_variation_db": 4.0}},
        {"architecture_id": "sealed_box", "display_name": "Sealed", "feasible": True,
         "metrics": {"spl_mean_db": 97.0, "spl_variation_db": 4.0}},
    ]
    st["final_recommendations"] = {"decisive_winner": "sealed_box"}
    tables = V.build_view(st, now=FIXED_NOW)["tables"]
    assert tables["decisive_winner"] == "sealed_box"
    assert [r["decisive"] for r in tables["architecture"]] == [False, True]


def test_the_tables_say_no_winner_on_a_tie():
    st = _state()
    st["architecture_candidates"] = [
        {"architecture_id": "folded_horn", "display_name": "Folded", "feasible": True,
         "metrics": {"spl_mean_db": 100.0, "spl_variation_db": 4.0}},
        {"architecture_id": "sealed_box", "display_name": "Sealed", "feasible": True,
         "metrics": {"spl_mean_db": 100.2, "spl_variation_db": 4.0}},
    ]
    tables = V.build_view(st, now=FIXED_NOW)["tables"]
    assert tables["decisive_winner"] is None
    assert not any(r["decisive"] for r in tables["architecture"])


def test_the_winner_note_is_the_models_sentence():
    """The page prints the model's note; it used to hard-code the tie sentence.

    A tie and "nothing feasible" are different findings, so the sentence comes
    from the same place the verdict does (review of HORN-54).
    """
    st = _state()
    st["architecture_candidates"] = [
        {"architecture_id": "folded_horn", "display_name": "Folded", "feasible": True,
         "metrics": {"spl_mean_db": 100.0, "spl_variation_db": 4.0}},
        {"architecture_id": "sealed_box", "display_name": "Sealed", "feasible": True,
         "metrics": {"spl_mean_db": 100.2, "spl_variation_db": 4.0}},
    ]
    note = V.build_view(st, now=FIXED_NOW)["tables"]["winner_note"]
    assert note.startswith("No acoustic winner: ")
    assert "score within 0.5 points" in note
    assert note.endswith("the order shown is preference only.")

    st["architecture_candidates"] = [
        {"architecture_id": "folded_horn", "display_name": "Folded", "feasible": False,
         "metrics": {"spl_mean_db": 100.0, "spl_variation_db": 4.0}},
    ]
    tables = V.build_view(st, now=FIXED_NOW)["tables"]
    assert tables["decisive_winner"] is None
    assert tables["winner_note"].startswith("No feasible candidate")
    assert "No acoustic winner" not in tables["winner_note"]

    st["architecture_candidates"] = [
        {"architecture_id": "folded_horn", "display_name": "Folded folded_horn",
         "feasible": True,
         "metrics": {"spl_mean_db": 100.0, "spl_variation_db": 4.0}},
        {"architecture_id": "sealed_box", "display_name": "Sealed box",
         "feasible": True,
         "metrics": {"spl_mean_db": 95.0, "spl_variation_db": 4.0}},
    ]
    tables = V.build_view(st, now=FIXED_NOW)["tables"]
    assert tables["decisive_winner"] == "folded_horn"
    assert tables["winner_note"] == "Decisive winner: Folded folded_horn"

    st["architecture_candidates"] = []
    assert V.build_view(st, now=FIXED_NOW)["tables"]["winner_note"] == \
        "No architecture was scored yet."


# ---------------------------------------------------------------------------
#  HORN-64 - an interrupted or failed run is never "running"
# ---------------------------------------------------------------------------
def test_the_view_mode_follows_the_run_status():
    for status in ("failed", "interrupted"):
        st = _state()
        st["run"]["status"] = status
        view = V.build_view(st, now=FIXED_NOW)
        assert view["mode"] == status
        assert view["current_state"]["run_status"] == status
    done = V.build_view(_state(), now=FIXED_NOW)
    assert done["current_state"]["run_status"] == "completed"
    assert done["mode"] not in ("failed", "interrupted")


# ---------------------------------------------------------------------------
#  HORN-67 - the page renders the model's chip class, for every BEM state
# ---------------------------------------------------------------------------
def test_every_bem_state_has_a_chip_class():
    from hornflow.physics.solvers.manual import ManualSolveState

    for state in ManualSolveState:
        st = _state()
        st.setdefault("validation", {})["bem_manual"] = {"state": state.value}
        view = V.build_view(st, now=FIXED_NOW)
        assert view["outcome"]["chip_class"] in {"ok", "warn", "bad"}, state
    st = _state()
    st["validation"]["bem_manual"] = {"state": "BEM_ACCEPTED_WITH_TOLERANCE"}
    assert V.build_view(st, now=FIXED_NOW)["outcome"]["chip_class"] == "warn"


def test_w7_locked_text_comes_from_the_model():
    view = _built()
    assert view["outcome"]["w7_locked_text"] == V.W7_LOCKED_TEXT
    assert "BEM_COMPARISON_COMPLETED" in V.W7_LOCKED_TEXT


def test_a_stalled_run_does_not_read_as_live_progress():
    st = _state()
    st["run"]["status"] = "running"
    st["stages"] = {"INPUT_AUDIT": {"status": "running",
                                    "updated_utc": "2026-01-01T00:00:00+00:00"}}
    view = V.build_view(st, now="2026-01-02T00:00:00+00:00")
    assert view["mode"] == "stalled"
    assert view["next_action"]["id"] == "act.run.stalled"
    st["stages"] = {"INPUT_AUDIT": {"status": "running",
                                    "updated_utc": "2026-01-01T23:59:00+00:00"}}
    assert V.build_view(st, now="2026-01-02T00:00:00+00:00")["mode"] == "running"


def test_the_view_names_the_scene_and_its_run():
    view = _built()
    assert view["viewer"]["scene"] == "viewer/scene.glb"
    assert view["run"]["run_id"]


def test_the_bench_offers_saving_a_variant():
    """Task 7 added POST /api/variant, so the model says the button works."""
    bench = _built()["bench"]
    # the Bench also names its drive and what changed since the last run (HORN-224)
    assert set(bench) == {"sliders", "values", "recommended", "can_save_variant",
                          "drive", "what_changed"}
    assert bench["can_save_variant"] is True
    # the trimmed fixture carries no gate analysis, so nothing is recommended
    assert bench["recommended"] == []


def test_the_static_view_carries_the_current_runs_diary_row(pipeline_run):
    """A file:// page shows the run it was written for, from the model.

    The tab used to say "open the host" and nothing else, though the model knows
    the current run's label, evidence badges and next step (plan Task 8).
    """
    from hornflow.io.state_store import load_state_file

    state = load_state_file(pipeline_run / "state.json")
    view = V.build_view(state, run_dir=pipeline_run, now=FIXED_NOW)
    diary = view["diary"]
    assert [row["run_id"] for row in diary["timeline"]] == [pipeline_run.name]
    row = diary["timeline"][0]
    assert row["label"]
    assert row["status"] == "completed"
    assert row["badges"], "the evidence labels travel with the row"
    assert diary["current"]["run_id"] == pipeline_run.name
    assert diary["current"]["next_step"] == view["next_action"]["label"]


def test_a_view_reads_the_run_on_screen_and_no_other(tmp_path, pipeline_run,
                                                     monkeypatch):
    """HORN-72: every view read every run's state, then rebuilt the card.

    A project with many runs paid a full state read per run on every page render,
    and the card ran a second `build_view` even when the diary was not asked for.
    The page now reads the run on screen, plus the newest completed run for the
    card: two reads, not one per run plus one.
    """
    import shutil

    from hornflow.app import diary as D
    from hornflow.io.state_store import load_state_file

    root = tmp_path / "runs"
    root.mkdir()
    names = ["run_20260101T000000+0000_aaaaaa",
             "run_20260102T000000+0000_bbbbbb",
             "run_20260103T000000+0000_cccccc"]
    for name in names:
        shutil.copytree(pipeline_run, root / name)
    newest = root / names[-1]

    reads = []
    real = D.load_state_file

    def counting(path):
        reads.append(Path(path).parent.name)
        return real(path)

    monkeypatch.setattr(D, "load_state_file", counting)
    # the copied folder is a run of its own: its state names the folder it is in
    state = load_state_file(newest / "state.json").to_dict()
    state["run"]["run_id"] = newest.name
    view = V.build_view(state, run_dir=newest, now=FIXED_NOW)

    assert [row["run_id"] for row in view["diary"]["timeline"]] == [newest.name]
    assert view["diary"]["current"]["run_id"] == newest.name
    # bounded, never one read per run: the run on screen, the newest for the card,
    # and the one previous completed run of the brief the Bench compares with
    # (HORN-224).  The diary's own card reads its run twice, so the count is five
    # for three runs; what it must not do is grow with the folder.
    assert len(reads) <= 5, reads
    assert len(reads) < 2 * len(names), reads


def test_a_view_without_a_run_has_no_diary_rows():
    diary = V.build_view(_state(), now=FIXED_NOW)["diary"]
    assert diary["timeline"] == [] and diary["current"] is None
    # the three top lines describe the design and the questions, not a row (T5)
    assert diary["top"]["current_design"]
    assert diary["top"]["next_step"]


# ---------------------------------------------------------------------------
#  a bent design says its curve is a 1-D result (Phase 2 Task 2.7)
# ---------------------------------------------------------------------------
def _bent_state():
    """The JBL fixture with a bent, medium-risk chosen fold."""
    state = _state()
    fold = dict((state.get("fold_candidates") or [{}])[0])
    fold.update({"fold_id": "j_fold-r0.10-90-ab12", "family": "j_fold",
                 "valid": True,
                 "bends": [{"radius_m": 0.10, "angle_rad": 1.5708,
                            "s0": 0.2, "s1": 0.35, "risk": "medium",
                            "risk_reasons": [{"kind": "radius_ratio",
                                              "value": 1.2, "band": "medium"}]}],
                 "metadata": {}})
    state["fold_candidates"] = [fold]
    state["validation"] = dict(state.get("validation") or {},
                               fold_id=fold["fold_id"],
                               bem_manual={"state": "INPUTS_GENERATED"})
    return state


def test_bending_is_labelled_unchanged_in_one_dimension():
    bent = V.build_view(_bent_state(), now=FIXED_NOW)["acoustics"]
    straight_state = _state()
    # a straight run whose 1-D model ran: it has a label, and no bend
    straight_state["simulation_runs"] = [{"candidate_id": "straight"}]
    straight_state["fold_candidates"] = [
        dict(c, bends=[]) for c in straight_state.get("fold_candidates") or []]
    straight = V.build_view(straight_state, now=FIXED_NOW)["acoustics"]

    assert bent["bent"] is True
    assert bent["label"] == "unchanged by bending (1-D model)"
    assert bent["evidence"] == "ANALYTICAL_ESTIMATE"
    assert straight["bent"] is False
    # The label still speaks about the design: a straight horn has no bend
    # (ADR-0019), and the Sound region stays available rather than saying
    # "not run yet" about a model that did run.
    assert straight["label"] == "the straight horn"
    # a state with no 1-D result has no label at all
    fresh = _state()
    fresh["fold_candidates"] = [dict(c, bends=[]) for c in
                                fresh.get("fold_candidates") or []]
    assert V.build_view(fresh, now=FIXED_NOW)["acoustics"]["label"] is None


def test_a_medium_risk_bend_needs_a_three_dimensional_check():
    medium = V.build_view(_bent_state(), now=FIXED_NOW)["acoustics"]
    assert medium["needs_3d"] is True
    assert medium["reason"] and "3-D check" in medium["reason"]

    low_state = _bent_state()
    low_state["fold_candidates"][0]["bends"][0]["risk"] = "low"
    assert V.build_view(low_state, now=FIXED_NOW)["acoustics"]["needs_3d"] is False

    measured = _bent_state()
    measured["validation"] = dict(measured["validation"],
                                   bem_manual={"metrics": {"worst_diff_db": 1.2}})
    assert V.build_view(measured, now=FIXED_NOW)["acoustics"]["needs_3d"] is False


# ---------------------------------------------------------------------------
#  Phase 3 task 3.8: the ground comparison block
# ---------------------------------------------------------------------------
def _ground_state():
    three_d = {
        "status": "passed", "badge": "3-D BEM, not validated",
        "cases": {
            "free": {"n_elements": 2704, "max_edge_over_lambda": 0.19,
                     "radiation_condition": "free-standing, open mouth (exterior domain)"},
            "ground": {"n_elements": 5408, "max_edge_over_lambda": 0.19,
                       "radiation_condition": "ground, image mesh in the plane x = -1.218 m"},
        },
        "comparison": {
            "band_hz": [60.0, 200.0], "n_frequencies": 24,
            "mean_spl_diff_db": 1.4, "worst_spl_diff_db": 6.4,
            "mean_z_diff_db": 1.2, "badge": "3-D BEM, not validated",
            "offset": {"question": "-8.6 dB offset", "verdict": "not decided",
                       "reason": "3-D BEM not validated (HORN-142)",
                       "tolerance_db": 3.0, "mean_db": -1.9, "worst_db": 2.4},
        },
    }
    return _state(**{"validation.three_d": three_d})


def test_the_ground_block_carries_both_cases_the_difference_and_the_badge():
    """3.8 in the app: two cases, one difference, and the unvalidated badge."""
    g = V.build_view(_ground_state(), now=FIXED_NOW)["ground"]
    assert g["available"] is True
    assert g["badge"] == "3-D BEM, not validated"
    assert g["badge_class"] == "attention"
    assert g["evidence"] == "BEM_SIMULATION"
    assert "Ground reads +1.4 dB" in g["difference"]
    assert "worst 6.4 dB" in g["difference"]
    assert "throat impedance moves +1.2 dB" in g["difference"]
    assert g["verdict"]["state"] == "not decided"
    assert g["verdict"]["question"] == "-8.6 dB offset"
    assert g["verdict"]["text"] == "Not decided: 3-D BEM not validated (HORN-142)."
    for word in ("Closed", "stands", "Open"):
        assert word not in g["verdict"]["text"]
    assert [c["key"] for c in g["cases"]] == ["ground", "free"]
    assert g["cases"][0]["what"] == "stands on the ground"
    assert g["cases"][0]["mesh"] == "5408 elements, longest edge lambda/5.3"
    assert g["cases"][0]["radiation_condition"].startswith("ground, image mesh")
    assert json.loads(V.to_json(V.build_view(_ground_state(), now=FIXED_NOW)))["ground"]


def test_no_verdict_text_appears_while_the_validation_is_parked():
    """HORN-142: the block keeps both cases and the difference, and decides nothing."""
    state = _ground_state()
    # a stale run written before this fix still carried a verdict; the view must
    # not print it, whatever the record says
    state["validation"]["three_d"]["comparison"]["offset"]["verdict"] = "closed"
    g = V.build_view(state, now=FIXED_NOW)["ground"]
    text = " ".join(str(v) for v in (g["difference"], g["verdict"]["text"])).lower()
    for word in ("closed", "kept", "stands", "is not a placement"):
        assert word not in text
    assert "Not decided" in g["verdict"]["text"]
    assert len(g["cases"]) == 2 and "Ground reads" in g["difference"]


def test_the_results_view_carries_the_one_d_note():
    """ADR-0018, D1 as amended: the 1-D model check is the 1-D model's own sentence."""
    from hornflow.physics.oracles import ONE_D_NOTE

    view = V.build_view(_ground_state(), now=FIXED_NOW)
    assert view["one_d_note"] == ONE_D_NOTE
    assert view["one_d_note"].startswith("1-D model: within 3 dB of 3-D")
    assert "86 to 118 Hz" in view["one_d_note"]


def test_a_run_without_a_ground_comparison_says_nothing():
    g = V.build_view(_state(), now=FIXED_NOW)["ground"]
    assert g["available"] is False
    assert g["badge"] is None and g["verdict"] is None
    assert g["cases"] == []


def test_the_diary_top_names_the_design_the_question_and_the_next_step():
    """T5: the three lines the mockup puts on top come from the model."""
    view = V.build_view(_state(), now=FIXED_NOW)

    top = view["diary"]["top"]

    assert top["current_design"].startswith("jbl_1200b_horn_60-200Hz")
    assert "mouth" in top["current_design"] and "path" in top["current_design"]
    assert top["open_question"] == "What is this for, and where will it stand?"
    assert top["next_step"] == view["next_action"]["label"]


def test_the_sound_empty_states_name_the_3d_check_in_plain_words():
    """The sentence a reader is told to run: the build word is not in it (T16)."""
    view = V.sound_view(None, None, None, None)

    words = " ".join(region["produces"] for region in view["regions"])

    assert "headless" not in words
    assert "Run the 3-D check (about 2 minutes)." in words
