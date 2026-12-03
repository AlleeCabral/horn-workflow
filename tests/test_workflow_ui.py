"""Phase 2 tests: the nine-stage workflow model and the accordion Workflow tab.

Two layers are checked here:

1. the *model* (`hornflow/app/view.py`) owns the stages, their status, their lock
   reasons and every count - the browser must never derive any of it;
2. the *renderer* (`ui/app.js` / `ui/app.css`) is a static contract, plus a real
   browser smoke test using `chrome --dump-dom` when a browser is available (no
   browser-automation library is added: this reuses the tool the screenshots use).

Run standalone:  python3 tests/test_workflow_ui.py
Under pytest:    python3 -m pytest tests/test_workflow_ui.py -q
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow.app import view as V                                          # noqa: E402
from hornflow.workflow.stages import STAGE_ORDER                            # noqa: E402

EXAMPLE = ROOT / "params" / "horn_jbl_1200b.yaml"
FIXTURE = ROOT / "tests" / "fixtures" / "app_view" / "jbl_state_trimmed.json"
FIXED_NOW = "2026-10-03T00:00:00+00:00"
JS = ROOT / "hornflow" / "viz" / "viewer" / "ui" / "app.js"
CSS = ROOT / "hornflow" / "viz" / "viewer" / "ui" / "app.css"
UI = ROOT / "hornflow" / "viz" / "viewer" / "ui"
SHELL = ROOT / "hornflow" / "viz" / "viewer" / "index.html"


def test_the_page_helpers_live_in_one_file():
    """`el`, `fmt` and `post` are one copy each (plan task 0.6).

    Five scripts had their own `el`, four had their own `fmt` and three their own
    `post`; a fix in one was a bug in the others.
    """
    dom = (UI / "dom.js").read_text(encoding="utf-8")
    assert "window.HornflowDom = { el: el, fmt: fmt, post: post, tiles: tiles," in dom
    assert '<script src="ui/dom.js"></script>' in SHELL.read_text(encoding="utf-8")
    for name in ("bench.js", "diary.js", "build.js", "sound.js", "bend.js"):
        text = (UI / name).read_text(encoding="utf-8")
        assert "function el(tag, attrs, kids)" not in text, name
        assert "window.HornflowDom.el" in text, name
    for name in ("bench.js", "diary.js", "bend.js"):
        text = (UI / name).read_text(encoding="utf-8")
        assert "window.HornflowDom.fmt" in text, name
        assert "window.HornflowDom.post" in text, name


def _state():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _run_view(**kw):
    kw.setdefault("now", FIXED_NOW)
    return V.build_view(_state(), **kw)


def _first_run(brief=None):
    return V.first_run_view(now=FIXED_NOW, brief=brief)


# ---------------------------------------------------------------------------
#  the model: nine stages, in order, with locks derived not invented
# ---------------------------------------------------------------------------
def test_there_are_nine_stages_in_the_documented_order():
    names = [s["name"] for s in V.WORKFLOW_STAGES]
    assert names == [
        "Project and deployment", "Driver and provenance",
        "Safety and electrical limits", "Acoustic target",
        "Envelope and manufacturing", "Architecture selection",
        "Acoustic and folded design", "Verification and AKABAK",
        "Final decision"]
    for label in (_first_run(), _run_view()):
        rows = label["workflow_stages"]
        assert len(rows) == 9
        assert [r["order"] for r in rows] == list(range(9))


def test_every_pipeline_gate_belongs_to_exactly_one_stage():
    """Coverage: no gate may be dropped, none may be owned twice."""
    owned = [g for s in V.WORKFLOW_STAGES for g in s["gates"]]
    assert len(owned) == len(set(owned))
    assert set(owned) == {s.value for s in STAGE_ORDER}


def test_every_question_group_belongs_to_exactly_one_stage():
    owned = [g for s in V.WORKFLOW_STAGES for g in s["groups"]]
    assert len(owned) == len(set(owned))
    assert set(owned) == {q["id"] for q in V.FIRST_RUN_QUESTIONS}


def test_exactly_one_stage_is_open_by_default_and_it_is_the_first_unfinished():
    for label in (_first_run(), _run_view()):
        rows = label["workflow_stages"]
        opened = [r for r in rows if r["open_by_default"]]
        assert len(opened) == 1
        first_unfinished = next(r for r in rows
                                if not r["complete"] and not r["locked"])
        assert opened[0]["id"] == first_unfinished["id"]
        # and the summary names the same stage
        assert label["current_state"]["current_stage"]["id"] == opened[0]["id"]


def test_locked_stages_are_never_open_by_default():
    for label in (_first_run(), _run_view()):
        for r in label["workflow_stages"]:
            if r["locked"]:
                assert r["open_by_default"] is False, r["id"]
                assert r["locked_reason"], r["id"]
                assert r["locked_by"], r["id"]


def test_a_stage_is_never_both_locked_and_complete():
    for label in (_first_run(), _run_view()):
        for r in label["workflow_stages"]:
            assert not (r["locked"] and r["complete"]), r["id"]


def test_locks_cascade_from_the_earlier_stage():
    rows = {r["id"]: r for r in _first_run()["workflow_stages"]}
    assert rows["safety_limits"]["locked_by"] == ["driver_provenance"]
    assert rows["architecture_selection"]["locked_by"] == [
        "acoustic_target", "envelope_manufacturing"]
    assert rows["acoustic_design"]["locked_by"] == ["architecture_selection"]
    assert rows["final_decision"]["locked_by"] == ["verification_bem"]
    assert "driver_provenance" in rows["safety_limits"]["locked_reason"]


def test_a_first_run_has_no_completed_stage():
    label = _first_run()
    assert label["current_state"]["stages_complete"] == 0
    assert label["workflow_stages"][0]["status"] == "needs_input"
    assert not any(r["complete"] for r in label["workflow_stages"])


def test_evidence_beats_the_lock_on_a_real_run():
    """The engineering stages have run, so they are complete, not locked."""
    label = _run_view()
    rows = {r["id"]: r for r in label["workflow_stages"]}
    for sid in ("architecture_selection", "acoustic_design", "verification_bem"):
        assert rows[sid]["complete"] is True, sid
        assert rows[sid]["locked"] is False, sid
        assert rows[sid]["status"] == "complete", sid
        assert rows[sid]["required_total"] == 0
    # ... while the question stages still need input
    for sid in ("project_deployment", "driver_provenance", "safety_limits",
                "acoustic_target", "envelope_manufacturing"):
        assert rows[sid]["status"] == "needs_input", sid
    # the last stage is done when the decision is recorded, not when its gates
    # passed: without a decision there is nothing to hand over (audit S8)
    assert rows["final_decision"]["status"] != "complete"
    assert label["current_state"]["stages_complete"] == 3


def test_stage_answer_counts_match_the_groups_they_own():
    label = _run_view()
    groups = {q["id"]: q for q in label["questions"]}
    for r in label["workflow_stages"]:
        owned = [groups[g] for g in r["group_ids"]]
        assert r["required_total"] == sum(g["required_total"] for g in owned), r["id"]
        assert r["required_answered"] == sum(
            g["required_answered"] for g in owned), r["id"]
        assert r["blocker_count"] == sum(len(g["blocked_by"]) for g in owned), r["id"]
    total_blockers = sum(r["blocker_count"] for r in label["workflow_stages"])
    assert total_blockers == label["completion"]["blocker_count"]


def test_each_stage_reports_only_the_gates_it_owns():
    label = _run_view()
    gate_status = {g["stage"]: g["status"] for g in label["gates"]}
    seen = []
    for r in label["workflow_stages"]:
        for g in r["gates"]:
            assert g["status"] == gate_status[g["stage"]]
            seen.append(g["stage"])
        # a stage that collects no answers is pure pipeline work and must own
        # gates; the three question-only stages own none
        if not r["group_ids"]:
            assert r["gates"], r["id"]
    assert sorted(seen) == sorted(gate_status)


def test_brief_actions_are_disabled_with_a_reason_that_names_the_blocker():
    label = _first_run()
    act = label["brief_actions"]
    assert act["save_draft"]["enabled"] is False
    # the snapshot cannot write, so it names the command that can
    assert "python3 -m hornflow.app" in act["save_draft"]["reason"]
    assert act["freeze_brief"]["enabled"] is False
    assert "20" in act["freeze_brief"]["reason"]        # the blocker count
    assert "missing" in act["freeze_brief"]["reason"]

    done = _first_run(brief={
        "deployment": "test", "boundary": "corner", "operating_orientation": "upright",
        "manufacturer": "JBL", "model": "1200B", "data_source": "measured",
        "ts_set": "datasheet", "Xmax": 11.35, "xmax_convention": "one-way",
        "thermal_power_w": 400, "min_safe_impedance_ohm": 3.0,
        "constraints": {"acoustic": {"f_low_hz": 60, "f_high_hz": 200}},
        "spl_continuous_db": 120, "measurement_distance_m": 1.0,
        "max_width_mm": 600, "max_height_mm": 900, "max_depth_mm": 1500,
        "max_mass_kg": 60, "method": "plywood"})
    assert done["completion"]["complete"] is True
    # a static snapshot can never freeze, however complete the brief is: the
    # reason switches to the affirmative wording, and the button stays disabled
    assert done["brief_actions"]["freeze_brief"]["enabled"] is False
    assert "input hash" in done["brief_actions"]["freeze_brief"]["reason"]
    assert "\u2014" not in done["brief_actions"]["freeze_brief"]["reason"]
    # the local host is what turns it on
    live = V.brief_actions_for(done["completion"], editable=True)
    assert live["freeze_brief"]["enabled"] is True
    assert live["save_draft"]["enabled"] is False       # nothing edited yet
    assert V.brief_actions_for(done["completion"], editable=True,
                               changed=True)["save_draft"]["enabled"] is True


def test_a_fully_answered_brief_completes_every_question_stage():
    done = _first_run(brief={
        "deployment": "test", "boundary": "corner", "operating_orientation": "upright",
        "manufacturer": "JBL", "model": "1200B", "data_source": "measured",
        "ts_set": "datasheet", "Xmax": 11.35, "xmax_convention": "one-way",
        "thermal_power_w": 400, "min_safe_impedance_ohm": 3.0,
        "constraints": {"acoustic": {"f_low_hz": 60, "f_high_hz": 200}},
        "spl_continuous_db": 120, "measurement_distance_m": 1.0,
        "max_width_mm": 600, "max_height_mm": 900, "max_depth_mm": 1500,
        "max_mass_kg": 60, "method": "plywood"})
    rows = {r["id"]: r for r in done["workflow_stages"]}
    for sid in ("project_deployment", "driver_provenance", "acoustic_target",
                "envelope_manufacturing"):
        assert rows[sid]["status"] == "complete", (sid, rows[sid])
    # safety_limits unlocks once its prerequisite is complete
    assert rows["safety_limits"]["locked"] is False
    assert rows["safety_limits"]["complete"] is True
    # the engineering stages now unlock but still need the run
    assert rows["architecture_selection"]["locked"] is False
    assert rows["architecture_selection"]["status"] == "in_progress"


def test_the_manual_bem_step_keeps_verification_unfinished():
    """A run whose gates all passed is still not 'verified' before the GUI solve."""
    state = _state()
    state["validation"]["bem_manual"]["state"] = "GUI_REQUIRED"
    view = V.build_view(state, now=FIXED_NOW)
    rows = {r["id"]: r for r in view["workflow_stages"]}
    assert rows["verification_bem"]["complete"] is False
    assert rows["verification_bem"]["status"] == "in_progress"
    assert rows["verification_bem"]["manual_open"] is True
    assert "AKABAK GUI" in rows["verification_bem"]["note"]
    # once the import decides the state, the stage closes
    state["validation"]["bem_manual"]["state"] = "BEM_VALIDATED"
    rows = {r["id"]: r for r in V.build_view(state, now=FIXED_NOW)["workflow_stages"]}
    assert rows["verification_bem"]["complete"] is True
    assert rows["verification_bem"]["manual_open"] is False
    assert rows["verification_bem"]["note"] is None
    # a rejected import also closes it - the decision was made, honestly
    state["validation"]["bem_manual"]["state"] = "BEM_REJECTED"
    rows = {r["id"]: r for r in V.build_view(state, now=FIXED_NOW)["workflow_stages"]}
    assert rows["verification_bem"]["complete"] is True


def test_every_stage_row_carries_the_manual_and_note_fields():
    for label in (_first_run(), _run_view()):
        for r in label["workflow_stages"]:
            assert "manual_open" in r and "note" in r and "blocked_by_evidence" in r


# ---------------------------------------------------------------------------
#  the renderer: static contract (no browser needed)
# ---------------------------------------------------------------------------
def test_renderer_never_computes_completion_or_stage_status():
    """All arithmetic lives in the model; the renderer only reads."""
    js = JS.read_text(encoding="utf-8")
    for forbidden in ("fields_answered >=", "required_answered ===",
                      "required_total -", "blockers.length === 0",
                      "filter(function (q) { return q.blocking; })"):
        assert forbidden not in js, forbidden
    for required in ("view.completion", "view.workflow_stages", "view.brief_actions",
                     "stage.required_answered", "stage.blocker_count",
                     "stage.locked_reason", "stage.open_by_default"):
        assert required in js, required


def test_accordion_headers_are_real_buttons_with_aria():
    js = JS.read_text(encoding="utf-8")
    assert "'button', { type: 'button', class: 'acc-head'" in js.replace('"', "'")
    assert "'aria-expanded'" in js.replace('"', "'")
    assert "'aria-controls'" in js.replace('"', "'")
    assert "role: 'region'" in js
    assert "'aria-labelledby'" in js.replace('"', "'")
    assert "class: 'acc-icon', 'aria-hidden': 'true'" in js.replace('"', "'")


def test_accordion_is_keyboard_operable():
    js = JS.read_text(encoding="utf-8")
    assert "ArrowDown" in js and "ArrowUp" in js
    assert "ev.key === 'Home'" in js and "ev.key === 'End'" in js
    assert "heads[j].focus()" in js


def test_sections_are_built_once_then_toggled_so_content_survives():
    """Toggling must not re-render, or form contents would be lost."""
    js = JS.read_text(encoding="utf-8")
    assert "body.hidden = !next" in js
    assert "openState[stage.id] = next" in js
    # the accordion body is built once, at construction time, not on click
    click_block = js.split("btn.addEventListener('click'")[1].split("});")[0]
    assert "stageBodyContent" not in click_block


def test_visible_field_text_is_the_human_label_and_the_key_is_only_a_tooltip():
    js = JS.read_text(encoding="utf-8")
    assert "text: f.label" in js
    assert "title: f.key" in js
    # the key must never be rendered as visible text
    assert "text: f.key" not in js


def test_the_pair_field_is_one_text_control_that_sends_two_numbers():
    """The dance floor is one control; the model still decides what a pair is."""
    js = JS.read_text(encoding="utf-8")
    assert "f.type === 'pair'" in js
    assert "pairText(current)" in js
    assert "setField(f.key, pairParse(control.value), false)" in js


def test_the_live_page_offers_the_dance_floor_as_one_pair_input(project,
                                                               live_server_factory):
    """Live host, real browser: the field is one text control, not two numbers."""
    _skip_without_browser()
    from conftest import _actions

    live = live_server_factory(_actions(project))
    dom = _dump_dom(live.base + "/?tab=workflow", budget=8000, width=1280)
    assert "Dance floor size" in dom
    m = re.search(r'<input[^>]*id="f-dance_floor_m"[^>]*>', dom)
    assert m is not None, "the dance floor field has no input on the live page"
    assert 'type="text"' in m.group(0)
    assert 'placeholder="10, 8"' in m.group(0)


def test_layout_is_bounded_to_two_columns_and_cannot_overflow():
    css = CSS.read_text(encoding="utf-8")
    assert "#pane-workflow { padding: 14px 16px 40px; overflow-x: hidden; }" in css
    assert "box-sizing: border-box" in css
    # one column by default, two only above 900 px
    assert ".fields { display: grid; grid-template-columns: minmax(0, 1fr);" in css
    assert ("@media (min-width: 900px) {\n  .fields "
            "{ grid-template-columns: repeat(2, minmax(0, 1fr)); }\n}") in css
    # the copy command wraps instead of scrolling
    assert "white-space: pre-wrap" in css


def test_no_fixed_width_or_nowrap_rule_can_clip_a_label():
    css = CSS.read_text(encoding="utf-8")
    # min-width:0 on the flex children is what lets long labels wrap
    assert ".acc-head .acc-name { font-weight: 600; min-width: 0;" in css
    # The status strip is gone (T1: the run picker replaced it); no other rule
    # may force a label onto one line.
    assert "#strip" not in css
    assert "white-space: nowrap" not in css.split(".acc-head {")[1].split("}")[0]


# ---------------------------------------------------------------------------
#  the renderer: real browser smoke test (chrome --dump-dom; no new dependency)
# ---------------------------------------------------------------------------
def _chrome():
    return shutil.which("google-chrome") or shutil.which("chromium")


def _render(tmp_path, view):
    """A complete, self-contained viewer.html in a temp directory."""
    from hornflow import config, fold
    from hornflow.architecture.front_loaded import build_master
    from hornflow.viz import export as viz_export

    p = config.load(EXAMPLE)
    _, master = build_master(p, "folded_horn")
    cand = fold.StraightFold().generate(master, {"wall_mm": 18.0})[0]
    out = viz_export.write_viewer(cand, Path(tmp_path) / "viewer", app_view=view,
                                  title="workflow ui test")
    return Path(out["viewer"])


def _dump_dom(url, budget=4000, width=None):
    args = [_chrome(), "--headless=new", "--disable-gpu", "--no-sandbox",
            "--virtual-time-budget=%d" % budget]
    if width:
        args.append("--window-size=%d,2000" % width)
    args += ["--dump-dom", url]
    res = subprocess.run(args, capture_output=True, text=True, timeout=240)
    if res.returncode != 0 and not res.stdout.strip():
        # An empty dump used to read as "the page never drew it": fail with the
        # browser's own reason instead (HORN-91).
        raise RuntimeError("chrome --dump-dom failed with code %d: %s"
                           % (res.returncode, (res.stderr or "")[-400:]))
    return res.stdout


def _dom(html_path, tab="workflow", budget=4000):
    from urllib.parse import quote

    return _dump_dom("file://" + quote(str(html_path)) + "?tab=" + tab, budget)


def _skip_without_browser():
    if not _chrome():
        import pytest

        pytest.skip("no headless browser available")


def test_rendered_dom_has_nine_accordions_with_exactly_one_open(tmp_path):
    _skip_without_browser()
    view = _run_view()
    dom = _dom(_render(tmp_path, view))
    assert dom.count('class="acc-head"') == 9
    assert dom.count('aria-expanded="true"') == 1
    assert dom.count('aria-expanded="false"') == 8
    assert dom.count('role="region"') == 9
    # every header controls a body that exists
    for sid in [r["id"] for r in view["workflow_stages"]]:
        assert 'id="acc-b-%s"' % sid in dom
        assert 'id="acc-h-%s"' % sid in dom
    # the page labels itself as a snapshot, in the footer and in the run box
    assert dom.count("Read-only snapshot") >= 1
    assert "no server to act on" in dom


def _rendered_pane(dom, pane="pane-workflow"):
    """The rendered pane only - without the embedded data script, which of course
    contains the internal keys (that is data, not visible text)."""
    body = dom.split('<script id="app_view"')[0] + \
        dom.split("</script>", 1)[-1] if '<script id="app_view"' in dom else dom
    at = body.find('id="%s"' % pane)
    if at < 0:
        return body
    start = body.rindex("<section", 0, at)
    depth, cursor = 0, start
    while True:
        opened = body.find("<section", cursor + 1)
        closed = body.find("</section>", cursor + 1)
        if closed < 0:
            return body[start:]
        if 0 <= opened < closed:
            depth, cursor = depth + 1, opened
        elif depth == 0:
            return body[start:closed + len("</section>")]
        else:
            depth, cursor = depth - 1, closed


def test_rendered_dom_opens_the_stage_the_model_named(tmp_path):
    _skip_without_browser()
    view = _run_view()
    dom = _dom(_render(tmp_path, view))
    current = view["current_state"]["current_stage"]["id"]
    bodies = dict(re.findall(r'<div class="acc-body" id="acc-b-([a-z_]+)"([^>]*)>', dom))
    assert len(bodies) == 9
    open_bodies = [k for k, attrs in bodies.items() if "hidden" not in attrs]
    assert open_bodies == [current], (open_bodies, current)
    # and every other body carries the hidden attribute
    assert dom.count("hidden") >= 8


def test_rendered_dom_shows_human_labels_and_never_the_internal_key_as_text(tmp_path):
    _skip_without_browser()
    view = _first_run()
    dom = _dom(_render(tmp_path, view))
    for label in ("What is it for?", "Where will it stand?",
                  "Excursion limit (Xmax)", "Amplifier minimum safe impedance",
                  "Lowest required frequency", "Manufacturing method"):
        assert label in dom, label
    # In the *rendered markup* the internal key survives only inside a title
    # attribute, never as visible text.
    pane = _rendered_pane(dom)
    assert pane
    for key in ("deployment", "min_safe_impedance_ohm", "spl_continuous_db",
                "max_external_volume_m3", "f_min_hz"):
        assert ">%s<" % key not in pane, key
    assert "text: f.key" not in JS.read_text(encoding="utf-8")


def test_rendered_dom_shows_required_or_optional_not_unknown_chips(tmp_path):
    _skip_without_browser()
    dom = _dom(_render(tmp_path, _first_run()))
    assert ">Required<" in dom and ">Optional<" in dom
    # the noisy chips the redesign removed
    assert ">UNKNOWN<" not in dom
    assert ">unanswered<" not in dom
    assert "wave A complete" not in dom
    # provenance sits under the value
    assert "required ·" in dom or "optional ·" in dom


def test_rendered_dom_disables_freeze_brief_and_says_why(tmp_path):
    _skip_without_browser()
    dom = _dom(_render(tmp_path, _first_run()))
    assert "Freeze brief" in dom and "Save draft" in dom
    assert "20 required answers still missing." in dom
    # generated UI text uses a plain hyphen, never an em dash
    assert "Disabled -" in dom
    assert chr(0x2014) not in dom
    assert "disabled" in dom


def test_rendered_dom_marks_locked_stages_with_a_reason(tmp_path):
    _skip_without_browser()
    view = _first_run()
    dom = _dom(_render(tmp_path, view))
    locked = [r for r in view["workflow_stages"] if r["locked"]]
    assert len(locked) == 5      # safety_limits plus the four engineering stages
    for r in locked:
        assert r["locked_reason"] in dom, r["id"]
        assert r["open_by_default"] is False
    assert ">locked<" in dom

def test_ui_never_reads_verdict_field():
    """The page renders the model's label, tone and allowed set (S9, S10).

    Task 14's owner scope: ``app.js`` stops deriving verdicts.  It used to read
    ``outcome.verdict`` (a field that does not exist, so the accept button never
    appeared) and to build its own banner from ``outcome.bem``.
    """
    js = (ROOT / "hornflow" / "viz" / "viewer" / "ui" / "app.js").read_text(
        encoding="utf-8")
    assert ".verdict" not in js
    assert "oc.allowed_decisions" in js
    assert "oc.label" in js and "oc.tone" in js
    assert "s === 'closed_rejected'" in js
    assert "'Imported and compared: BEM_VALIDATED'" not in js



# ---------------------------------------------------------------------------
#  the tabs that read the model's numbers (T1 moved them out of Results)
# ---------------------------------------------------------------------------
def _bench_pane(dom):
    return _rendered_pane(dom, "pane-bench")


def _sound_pane(dom):
    return _rendered_pane(dom, "pane-sound")


def _diary_pane(dom):
    return _rendered_pane(dom, "pane-diary")


def _build_pane(dom):
    return _rendered_pane(dom, "pane-build")


def _pipeline_view(pipeline_run):
    from hornflow.io.state_store import load_state_file

    state = load_state_file(pipeline_run / "state.json")
    return V.build_view(state, run_dir=pipeline_run, now=FIXED_NOW)


def test_the_bench_draws_the_level_and_travel_charts_with_the_xmax_line(
        tmp_path, pipeline_run):
    """T1 moved the charts to Bench; T2 (HORN-183) replaces the drawing."""
    _skip_without_browser()
    view = _local_view(pipeline_run)
    assert view["curves"] is not None
    pane = _bench_pane(_dom(_render(tmp_path, view), tab="bench"))
    assert pane.count('class="chart"') >= 2
    assert "chart-hline xmax" in pane
    assert "Cone travel (one-way peak, mm)" in pane
    assert "On-axis level (dB)" in pane


def test_the_bench_is_the_mockup_layout(tmp_path, pipeline_run):
    """Item 6: Tune on the left; tiles, both charts and the changes on the right."""
    _skip_without_browser()
    view = _pipeline_view(pipeline_run)
    view["host"] = "local"          # the live pane is the one with the layout
    pane = _rendered_pane(_dom(_render(tmp_path, view), tab="bench"), "pane-bench")

    assert 'class="bench-tune"' in pane and 'class="bench-main"' in pane
    assert pane.count('class="tile"') >= 4
    assert "On-axis level (dB)" in pane and "Cone travel" in pane
    assert "chart-legend" in pane and "your band" in pane
    assert "What changed against " + view["run"]["run_id"] in pane


def test_the_diary_puts_the_timeline_beside_the_comparison(tmp_path, pipeline_run):
    _skip_without_browser()
    view = _pipeline_view(pipeline_run)
    pane = _rendered_pane(_dom(_render(tmp_path, view), tab="diary"), "pane-diary")

    assert 'class="diary-side"' in pane and 'class="diary-main"' in pane
    assert "Timeline" in pane and "This run" not in pane


def test_the_two_column_layout_is_a_desktop_grid():
    css = CSS.read_text(encoding="utf-8")
    assert ".bench { grid-template-columns: 320px minmax(0, 1fr); }" in css
    assert ".diary { grid-template-columns: 360px minmax(0, 1fr); }" in css


# ---------------------------------------------------------------------------
#  whole-phase review, item 6, second round: a control with room to drag, tiles
#  that follow the preview, and screenshots from the live app
# ---------------------------------------------------------------------------
def _dom_at(html_path, tab, width, budget=15000):
    from urllib.parse import quote

    return _dump_dom("file://" + quote(str(html_path)) + "?tab=" + tab, budget,
                     width=width)


def test_bench_controls_are_at_least_150_px_wide_at_1280(tmp_path,
                                                         pipeline_run):
    """A slider that collapses shows only its thumb, and a drag lands on the
    minimum: at 1440 px every control in the Tune panel was a few pixels wide.

    The panel lays each control out as the label and value on one row and the
    input, full width, below it (mockup 01-bench).
    """
    _skip_without_browser()
    probe = ("window.addEventListener('load', function () {"
             " setTimeout(function () {"
             "  var pane = document.getElementById('pane-bench');"
             "  var nodes = pane ? pane.querySelectorAll("
             "    'input[type=\"range\"], select') : [];"
             "  var out = [];"
             "  for (var i = 0; i < nodes.length; i += 1) {"
             "    out.push(Math.round("
             "      nodes[i].getBoundingClientRect().width)); }"
             "  var d = document.createElement('div');"
             "  d.id = 'control-widths';"
             "  d.textContent = out.join(',');"
             "  document.body.appendChild(d);"
             " }, 600); });")
    view = _local_view(pipeline_run)
    html = _render_with(tmp_path, view, probe, at_end=True)
    dom = _dom_at(html, "bench", 1280)

    m = re.search(r'id="control-widths">([^<]*)<', dom)
    assert m, "the width probe did not run"
    widths = [int(w) for w in m.group(1).split(",") if w]
    assert len(widths) == len(view["bench"]["sliders"]), (widths, view["bench"])
    assert min(widths) >= 150, widths


def test_bench_tiles_follow_the_preview(tmp_path, pipeline_run):
    """The four tiles stay on the saved run while the curve answers the preview:
    the mean-level tile still reads the run's number after a drag."""
    _skip_without_browser()
    view = _local_view(pipeline_run)
    saved_mean = [item["value"] for item in view["headline"]
                  if "mean level" in item["label"].lower()]
    assert saved_mean and saved_mean[0] != 118.0, saved_mean

    script = _bench_fetch_script(_preview_body(118.0), action=DRAG_LENGTH,
                                 when=None)
    pane = _rendered_pane(_dom(_render_with(tmp_path, view, script,
                                           at_end=True), tab="bench"),
                          "pane-bench")
    tiles = re.findall(r'tile-value">([^<]*)', pane)
    assert "118.0" in tiles, tiles


def test_the_bend_editor_draws_the_side_view_from_the_models_points(
        tmp_path, pipeline_run):
    """Mockup 02: the path is a 2-D picture with the outside box (task 0.5).

    The outline, the centreline, the handle and the box are the model's; the page
    only scales them into the SVG.  The 3-D view is one click away.
    """
    _skip_without_browser()
    view = _local_view(pipeline_run)
    side = view["bend"]["side_view"]
    assert side["outline"] and side["centreline"] and side["box_m"]
    action = "window.HornflowBend.render(window.HornflowView);"
    dom = _dom(_render_with(tmp_path, view, action, at_end=True), tab="viewer",
               budget=15000)

    assert 'data-side-view="' + side["plane"] + '"' in dom
    assert 'class="bend-side-outline"' in dom
    assert 'class="bend-side-centre"' in dom
    assert 'class="bend-side-handle"' in dom
    assert "driver" in dom and "mouth" in dom
    assert " m outside" in dom
    assert "3-D view" in dom
    assert f"{side['box_m'][0]:.2f} x {side['box_m'][1]:.2f} m outside" in dom


def test_the_viewer_offers_the_run_3d_check_and_its_price(tmp_path, pipeline_run):
    """Mockup 02's Run 3-D button: the label and the price are the model's.

    The button lives in the bend editor, so the page is rendered with the editor
    opened; what is asserted is the model's own text, not a string the page wrote.
    """
    _skip_without_browser()
    view = _local_view(pipeline_run)
    button = view["bend"]["run_3d"]
    action = "window.HornflowBend.render(window.HornflowView);"
    dom = _dom(_render_with(tmp_path, view, action, at_end=True), tab="viewer",
               budget=15000)
    assert 'data-run-3d="check"' in dom
    assert "Run 3-D check" in dom
    assert 'data-run-3d="expected"' in dom
    assert button["expected"] in dom


def test_the_parts_list_is_a_layers_menu(tmp_path, pipeline_run):
    """The parts list moved into a collapsible Layers menu (mockup 02)."""
    _skip_without_browser()
    html = _render(tmp_path, _local_view(pipeline_run))
    dom = _dom(html, tab="viewer", budget=15000)
    assert '<details id="layers">' in dom
    assert "<summary>Layers</summary>" in dom
    assert 'id="legend"' in dom


def test_the_header_fits_one_line_at_1280(tmp_path, pipeline_run):
    """D12: the header is one line at the narrowest supported width (task 0.5)."""
    _skip_without_browser()
    probe = ("window.addEventListener('load', function () {"
             " setTimeout(function () {"
             "  var header = document.getElementById('header');"
             "  var strip = document.getElementById('strip');"
             "  var tabs = document.getElementById('tabs');"
             "  var tops = [];"
             "  var nodes = tabs ? tabs.querySelectorAll('.tab') : [];"
             "  for (var i = 0; i < nodes.length; i += 1) {"
             "    tops.push(Math.round(nodes[i].getBoundingClientRect().top)); }"
             "  var d = document.createElement('div');"
             "  d.id = 'header-probe';"
             "  d.textContent = Math.round(header.getBoundingClientRect().height)"
             "    + '|' + (strip ? Math.round(strip.getBoundingClientRect().height) : 0)"
             "    + '|' + tops.join(',');"
             "  document.body.appendChild(d);"
             " }, 600); });")
    html = _render_with(tmp_path, _local_view(pipeline_run), probe, at_end=True)
    dom = _dom_at(html, "viewer", 1280)

    m = re.search(r'id="header-probe">([^<]*)<', dom)
    assert m, "the header probe did not run"
    height, strip_height, tops = m.group(1).split("|")
    assert int(height) <= 70, m.group(1)
    assert int(strip_height) <= 40, m.group(1)
    assert len(set(tops.split(","))) == 1, m.group(1)


def test_the_static_bench_table_shows_labels_and_an_enum_as_text(tmp_path,
                                                                pipeline_run):
    """The static page is the screenshot of a run on disk: its table reads
    `Cut-off frequency 62 Hz`, never `target.fc NaN`."""
    _skip_without_browser()
    view = _pipeline_view(pipeline_run)          # no host: the static pane
    pane = _rendered_pane(_dom(_render(tmp_path, view), tab="bench"), "pane-bench")

    assert "Cut-off frequency" in pane
    assert "Path length" in pane
    assert "exponential" in pane
    assert "NaN" not in pane


def test_shoot_ui_shoots_the_bench_and_the_diary_from_the_live_app():
    """A screenshot of the static page shows no sliders and no live tiles, so the
    script starts the app, runs one fresh design and shoots over http."""
    script = (ROOT / "tools" / "shoot_ui.sh").read_text(encoding="utf-8")
    assert 'TABS="${TABS:-bench diary}"' in script
    assert "hornflow.app" in script
    assert "run_pipeline.py" in script
    assert "http://127.0.0.1:" in script



def test_a_value_that_does_not_exist_says_not_run_yet(tmp_path, pipeline_run):
    """The 3-D tile said n/a with a green 3-D BEM badge (whole-phase review, item 5)."""
    _skip_without_browser()
    view = _pipeline_view(pipeline_run)
    assert view["headline"][-1]["value"] is None
    pane = _bench_pane(_dom(_render(tmp_path, view), tab="bench"))

    tile = re.search(r'<div class="tile"><div class="tile-label">3-D check[^"]*"'
                     r"(.*?)</div></div>", pane, re.S)
    assert tile, "no 3-D tile in the pane"
    assert "Not run yet" in tile.group(1)
    assert "chip" not in tile.group(1)

def test_the_levels_on_the_page_name_their_drive_and_distance(tmp_path,
                                                              pipeline_run):
    """Results says 24 V (the gate), the Diary 2.83 V (the run), both at 1 m."""
    _skip_without_browser()
    view = _pipeline_view(pipeline_run)
    html = _render(tmp_path, view)

    bench = _bench_pane(_dom(html, tab="bench"))
    diary = _diary_pane(_dom(html, tab="diary"))

    assert "at 24 V rms, 1 m" in bench
    assert "at 2.83 V, 1 m" in diary

def _level_ys(pane_html):
    """The y pixel of every point of the first level series, in data order.

    A level is bigger upwards, so a pixel y grows downwards: the loudest point
    must have the smallest y (review of the whole phase, item 1).  Every chart
    was upside down because yToPx was handed the edges in the other order.
    """
    svg = re.search(r'<svg class="chart"[^>]*aria-label="Level \(dB\) vs [^"]*"'
                    r'[^>]*>(.*?)</svg>', pane_html, re.S)
    assert svg, "no level chart in the pane"
    path = re.search(r'<path class="chart-line [^"]*" d="([^"]+)"', svg.group(1))
    assert path, "the level chart has no series"
    return [float(pair.split()[1])
            for pair in re.findall(r"[ML]([\d.]+ [\d.]+)", path.group(1))]


def test_the_bench_level_chart_puts_the_loudest_point_at_the_top_of_the_static_page(tmp_path,
                                                                 pipeline_run):
    _skip_without_browser()
    view = _pipeline_view(pipeline_run)
    values = view["curves"]["spl_db"]
    ys = _level_ys(_bench_pane(_dom(_render(tmp_path, view), tab="bench")))

    assert len(ys) == len(values)
    assert ys[values.index(max(values))] < ys[values.index(min(values))]


def test_the_bench_level_chart_puts_the_loudest_point_at_the_top(tmp_path,
                                                                pipeline_run):
    _skip_without_browser()
    view = _pipeline_view(pipeline_run)
    view["host"] = "local"          # the live pane draws the ghost of the saved run
    values = view["curves"]["spl_db"]
    ys = _level_ys(_rendered_pane(_dom(_render(tmp_path, view), tab="bench"),
                                  "pane-bench"))

    assert len(ys) == len(values)
    assert ys[values.index(max(values))] < ys[values.index(min(values))]



def test_the_diary_shows_no_acoustic_winner_verbatim(tmp_path):
    _skip_without_browser()
    st = _state()
    st["architecture_candidates"] = [
        {"architecture_id": "folded_horn", "display_name": "Folded",
         "feasible": True,
         "metrics": {"spl_mean_db": 100.0, "spl_variation_db": 4.0}},
        {"architecture_id": "sealed_box", "display_name": "Sealed",
         "feasible": True,
         "metrics": {"spl_mean_db": 100.2, "spl_variation_db": 4.0}},
    ]
    view = V.build_view(st, now=FIXED_NOW)
    assert view["tables"]["decisive_winner"] is None
    pane = _diary_pane(_dom(_render(tmp_path, view), tab="diary"))
    assert "No acoustic winner" in pane


def test_a_tile_that_did_not_run_carries_no_unit(tmp_path, pipeline_run):
    """HORN-104: "Not run yet" sat over a "dB".

    A value that does not exist is not a number, so it gets no unit and no badge;
    a tile that does have a value keeps both.  The count is the assertion: one
    `tile-unit` per tile whose value exists.
    """
    _skip_without_browser()
    view = _pipeline_view(pipeline_run)
    valued = [item for item in view["headline"] if item["value"] is not None]
    assert len(valued) < len(view["headline"]), "no unperformed check to look at"
    pane = _bench_pane(_dom(_render(tmp_path, view), tab="bench"))

    assert "Not run yet" in pane
    assert pane.count('class="tile-unit"') == len(valued)
    assert 'class="tile-unit">dB<' in pane


def test_headline_badges_match_view_evidence(tmp_path, pipeline_run):
    _skip_without_browser()
    view = _pipeline_view(pipeline_run)
    pane = _bench_pane(_dom(_render(tmp_path, view), tab="bench"))
    for item in view["headline"]:
        if item["badge"] is None:          # a check that never ran has no badge
            assert item["text"] in pane, item
            continue
        assert item["badge"] in pane, item
    # the chip class keys on the evidence label, not on the badge wording
    assert 'class="chip running"' in pane      # 1-D simulation
    assert 'class="chip optional"' in pane     # analytical estimate
    # and no chip claims the 3-D check that did not run
    assert 'class="chip validated"' not in pane
# ---------------------------------------------------------------------------
#  Bench tab (Phase 1 Task 6) - sliders in, one live curve out
# ---------------------------------------------------------------------------
def _render_with(tmp_path, view, script, at_end=False):
    """The rendered page with a script injected before app.js (or at the end).

    A script at the end runs after every tab module has registered, which is
    where a test can act on a slider without waiting for a timer.
    """
    html = _render(tmp_path, view)
    text = html.read_text(encoding="utf-8")
    if at_end:
        marker = "</body>"
        text = text.replace(marker, "<script>\n" + script + "\n</script>\n" + marker, 1)
    else:
        marker = '<script src="ui/app.js"></script>'
        text = text.replace(marker, "<script>\n" + script + "\n</script>\n" + marker, 1)
    html.write_text(text, encoding="utf-8")
    return html


def _preview_body(mean):
    return {
        "curves": {"f_hz": [60.0, 120.0, 200.0],
                   "spl_db": [mean, mean, mean],
                   "impedance_ohm": [4.0, 4.0, 4.0],
                   "phase_deg": [0.0, 0.0, 0.0],
                   "group_delay_ms": [0.0, 0.0, 0.0],
                   "excursion_peak_mm": [1.0, 1.0, 1.0],
                   "excursion_peak_hp_mm": None,
                   "xmax_one_way_peak_mm": 11.35, "drive_vrms": 24.0,
                   "band_hz": [60.0, 200.0],
                   "evidence": "ONE_DIMENSIONAL_SIMULATION"},
        "headline": [{"label": "mean level in the band", "value": mean,
                      "unit": "dB", "badge": "1-D model",
                      "evidence": "ONE_DIMENSIONAL_SIMULATION"}],
        "derived": {"mouth_area_cm2": 1452.0, "mouth_area_m2": 0.1452,
                    "mouth_area_buildable": True, "mouth_area_note": None,
                    "length_mm": 1500.0,
                    "outside_size_m": None},
        "evidence": "ONE_DIMENSIONAL_SIMULATION",
        "elapsed_ms": 5.0, "overrides": {},
    }


def _local_view(pipeline_run):
    from hornflow.io.state_store import load_state_file

    state = load_state_file(pipeline_run / "state.json")
    return V.build_view(state, run_dir=pipeline_run, host="local", now=FIXED_NOW)


def _bench_fetch_script(body, *, wait=20, action="", echo_preview=False, when=200):
    """A page script with a fake /api/preview and one action.

    ``when=None`` runs the action as the script is parsed, so the test waits on
    the debounce alone and not on a timer of its own (a loaded machine starves
    timers, and a DOM dump cannot wait for them).
    """
    import json as _json

    echo = ""
    if echo_preview:
        echo = ("      var posted = document.createElement('div');\n"
                "      posted.id = 'posted';\n"
                "      posted.textContent = (opts && opts.body) || '';\n"
                "      document.body.appendChild(posted);\n")
    if when is None:
        tail = "  %s\n" % action
    else:
        # After load, so the tab module exists whatever the parser was doing;
        # the debounce and the fake answer are the only timers left.
        tail = ("  window.addEventListener('load', function () {\n"
                "    setTimeout(function () { %s }, %d);\n"
                "  });\n" % (action, when))
    return """(function () {
  var body = %s;
  window.fetch = function (url, opts) {
    if (String(url).indexOf('/api/preview') === 0) {
%s      return new Promise(function (res) {
        setTimeout(function () {
          res({ ok: true, status: 200, json: function () {
            return Promise.resolve(body); } });
        }, %d);
      });
    }
    return Promise.resolve({ ok: false, status: 404, json: function () {
      return Promise.resolve({}); } });
  };
%s}());""" % (_json.dumps(body), echo, wait, tail)


DRAG_LENGTH = ("var input = document.querySelector("
               "'.bench-row[data-key=\"horn.length\"] input');"
               " if (!input) { return; }"
               " input.value = '1500';"
               " input.setAttribute('data-dragged', 'yes');"
               " input.dispatchEvent(new Event('input'));")


def test_bench_keeps_the_slider_it_is_dragging(tmp_path, pipeline_run):
    """A preview answer repaints the curve, not the controls.

    Rebuilding the slider list on every answer aborted the drag the user was
    making (review of HORN-55): the marker survives only if the node did.
    """
    _skip_without_browser()
    script = _bench_fetch_script(_preview_body(118.0), action=DRAG_LENGTH,
                                 when=None)
    pane = _rendered_pane(_dom(_render_with(tmp_path, _local_view(pipeline_run),
                                           script, at_end=True), tab="bench"),
                          "pane-bench")
    assert 'data-dragged="yes"' in pane
    assert "Preview: mean 118.0 dB" in pane
    assert "NaN" not in pane


def test_bench_posts_the_typed_enum_value(tmp_path, pipeline_run):
    """The select posts the option's own value: `"4"` is not the order 4."""
    _skip_without_browser()
    action = ("var select = document.querySelector("
              "'.bench-row[data-key=\"simulation.highpass.order\"] select');"
              " if (!select) { return; }"
              " select.selectedIndex = select.options.length - 1;"
              " select.dispatchEvent(new Event('change'));")
    script = _bench_fetch_script(_preview_body(118.0), action=action,
                                 echo_preview=True, when=None)
    dom = _dom(_render_with(tmp_path, _local_view(pipeline_run), script,
                            at_end=True), tab="bench")
    assert '"simulation.highpass.order":4' in dom


def test_bench_shows_the_mouth_area_readout(tmp_path, pipeline_run):
    _skip_without_browser()
    script = _bench_fetch_script(_preview_body(118.0), action=DRAG_LENGTH,
                                 when=None)
    pane = _rendered_pane(_dom(_render_with(tmp_path, _local_view(pipeline_run),
                                           script, at_end=True), tab="bench"),
                          "pane-bench")
    assert "mouth area 1452 cm2" in pane


def test_bench_says_when_the_mouth_area_cannot_be_built(tmp_path, pipeline_run):
    """HORN-88 and HORN-103: the readout vanishes without a word, or the model's
    own sentence says it cannot be built."""
    _skip_without_browser()
    body = _preview_body(118.0)
    body["derived"] = {"mouth_area_cm2": None, "mouth_area_m2": None,
                       "mouth_area_buildable": False,
                       "mouth_area_note": ("unbuildable: these inputs give no "
                                           "positive mouth radius"),
                       "length_mm": 1500.0, "outside_size_m": None}
    script = _bench_fetch_script(body, action=DRAG_LENGTH, when=None)
    pane = _rendered_pane(_dom(_render_with(tmp_path, _local_view(pipeline_run),
                                           script, at_end=True), tab="bench"),
                          "pane-bench")
    assert ("unbuildable: these inputs give no positive mouth radius") in pane


def test_bench_shows_the_mouth_area_in_m2_above_one_square_metre(tmp_path,
                                                                pipeline_run):
    """The UI skill: areas read in m2 above 1 m2, cm2 below it (HORN-103)."""
    _skip_without_browser()
    body = _preview_body(118.0)
    body["derived"] = {"mouth_area_cm2": 14520.0, "mouth_area_m2": 1.452,
                       "mouth_area_buildable": True, "mouth_area_note": None,
                       "length_mm": 1500.0, "outside_size_m": None}
    script = _bench_fetch_script(body, action=DRAG_LENGTH, when=None)
    pane = _rendered_pane(_dom(_render_with(tmp_path, _local_view(pipeline_run),
                                           script, at_end=True), tab="bench"),
                          "pane-bench")
    assert "mouth area 1.45 m2" in pane
    assert "14520 cm2" not in pane


def test_bench_resets_overrides_and_the_preview_on_a_run_change(tmp_path,
                                                               pipeline_run):
    _skip_without_browser()
    later = ("window.addEventListener('load', function () {"
             " setTimeout(function () {"
             "   var next = JSON.parse(JSON.stringify(window.HornflowView));"
             "   next.run.run_id = 'run_other';"
             "   next.bench.values['horn.length'] = 1800;"
             "   window.HornflowApplyView(next);"
             " }, 900);"
             "});")
    script = _bench_fetch_script(_preview_body(118.0),
                                 action=DRAG_LENGTH + " " + later, when=None)
    pane = _rendered_pane(_dom(_render_with(tmp_path, _local_view(pipeline_run),
                                           script, at_end=True), tab="bench",
                               budget=15000), "pane-bench")
    # A new run carries nothing over: the old override is gone and the bench
    # previews the new run once, with every slider where it left them (mockup
    # 01-bench).  The fake answers every preview with 118.0 dB, so the number
    # proves nothing here; the empty override list does.
    assert 'value="1800"' in pane
    assert "Nothing: every slider is where the run left it." in pane
    assert "What changed against run_other" in pane


def _stale_script(older, newer):
    """Two preview requests whose answers arrive out of order, by construction.

    The page, not a clock, decides when the test is done.  The older answer is
    released only after the page has drawn the newer one, and the page appends
    `#stale-done` once both answers were handled; the test waits for that marker
    instead of trusting a fixed virtual-time budget (HORN-91).  Every step after
    the first waits on `HornflowBench.state.drawn`, a number the page moves when it
    paints, so no step depends on a sleep.
    """
    import json as _json

    return """(function () {
  var older = %s, newer = %s;
  var n = 0, releaseOlder = null;
  function reply(body) {
    return { ok: true, status: 200, json: function () {
      return Promise.resolve(body); } };
  }
  window.fetch = function (url) {
    if (String(url).indexOf('/api/preview') === 0) {
      var mine = n; n += 1;
      if (mine === 0) {
        window.__staleBootAsked = true;
        return new Promise(function (res) {
          releaseOlder = function () { res(reply(older)); };
        });
      }
      return Promise.resolve(reply(newer));
    }
    return Promise.resolve({ ok: false, status: 404, json: function () {
      return Promise.resolve({}); } });
  };
  function when(condition, done) {
    (function check() {
      if (condition()) { done(); return; }
      setTimeout(check, 10);
    }());
  }
  function drawnAtLeast(n) {
    var bench = window.HornflowBench;
    return !!(bench && bench.state && bench.state.drawn >= n);
  }
  function finish() {
    releaseOlder();
    setTimeout(function () {
      var marker = document.createElement('div');
      marker.id = 'stale-done';
      marker.textContent = 'both answers handled';
      document.body.appendChild(marker);
    }, 0);
  }
  window.addEventListener('load', function () {
    // The bench posts one preview on open and holds it: wait until that request
    // exists, so the first slider move cannot cancel its debounce and leave the
    // page waiting on an answer nobody released (HORN-91).
    when(function () { return window.__staleBootAsked === true; },
      function () {
        window.HornflowBench.set('horn.length', 1500);
        when(function () { return drawnAtLeast(2); }, function () {
          window.HornflowBench.set('horn.length', 1700);
          when(function () { return drawnAtLeast(3); }, finish);
        });
      });
  });
}());""" % (_json.dumps(older), _json.dumps(newer))


def test_bench_ignores_stale_preview_responses(tmp_path, pipeline_run):
    _skip_without_browser()
    script = _stale_script(_preview_body(111.0), _preview_body(222.0))
    html = _render_with(tmp_path, _local_view(pipeline_run), script)
    dom = _dom(html, tab="bench", budget=15000)
    # The page says when it handled both answers; without the marker this test
    # would read whatever the clock left on screen (HORN-91).
    assert 'id="stale-done"' in dom, "the page never handled both answers"
    pane = _rendered_pane(dom, "pane-bench")
    assert "mean 222.0 dB" in pane
    assert "mean 111.0 dB" not in pane


def test_bench_draws_ghost_and_live_curve(tmp_path, pipeline_run):
    _skip_without_browser()
    # One immediate answer: the ghost is drawn from the start, the live curve
    # arrives with the first preview.
    script = _bench_fetch_script(_preview_body(120.0), action=DRAG_LENGTH,
                                 when=None)
    pane = _rendered_pane(_dom(_render_with(tmp_path, _local_view(pipeline_run),
                                           script, at_end=True), tab="bench"),
                          "pane-bench")
    assert "chart-line ghost" in pane
    assert "chart-line solid model" in pane
    assert "saved run" in pane or "preview" in pane


def test_bench_is_read_only_in_static_mode(tmp_path):
    _skip_without_browser()
    pane = _rendered_pane(_dom(_render(tmp_path, _run_view()), tab="bench"),
                          "pane-bench")
    assert "python3 -m hornflow.app" in pane
    assert "needs the local host" in pane
    assert "<input" not in pane


def test_the_scene_url_comes_from_the_viewer_model(tmp_path, pipeline_run):
    """The scene sits beside the page, not inside a folder named after it."""
    _skip_without_browser()
    view = _local_view(pipeline_run)
    assert view["viewer"]["scene"] == "viewer/scene.glb"
    script = """(function () {
  window.fetch = function (url) {
    url = String(url);
    if (url.indexOf('scene.glb') >= 0) {
      var probe = document.createElement('div');
      probe.id = 'scene-url';
      probe.textContent = url;
      document.body.appendChild(probe);
      return Promise.reject(new Error('stopped by the test'));
    }
    return Promise.resolve({ ok: false, status: 404, json: function () {
      return Promise.resolve({}); } });
  };
  setTimeout(function () {
    var next = JSON.parse(JSON.stringify(window.HornflowView));
    next.run.run_id = 'run_other';
    window.HornflowApplyView(next);
  }, 300);
}());"""
    dom = _dom(_render_with(tmp_path, view, script), tab="viewer")
    assert 'id="scene-url"' in dom
    url = re.search('id="scene-url">([^<]*)<', dom).group(1)
    assert url.split("?")[0].endswith("/viewer/scene.glb"), url
    assert "viewer/viewer/scene.glb" not in url
    assert "run=run_other" in url
    assert "run_other" in dom


# ---------------------------------------------------------------------------
#  Diary tab (Phase 1 Task 8) - the model's list, refusals and the one write
# ---------------------------------------------------------------------------
def _diary_data():
    return {"timeline": [
        {"run_id": "run_a", "created_utc": "2026-11-30T10:00:00+00:00",
         "status": "completed", "label": "u_fold fold, 60-200 Hz",
         "headline": {"spl_mean_db": 104.5, "outside_mm": 1635},
         "badges": [{"kind": "evidence", "text": "1-D model"}], "note": ""},
        {"run_id": "run_b", "created_utc": "2026-11-30T10:05:00+00:00",
         "status": "completed", "label": "u_fold fold, 1600 mm",
         "headline": {"spl_mean_db": 103.9, "outside_mm": 1700},
         "badges": [], "note": "tried a longer horn"}],
        "current": {"run_id": "run_b", "label": "u_fold fold, 1600 mm",
                    "open_question": "Q-TGT-01",
                    "next_step": "Import the .vips"}}


def _diary_script(action, rows=None, when=None, overlay=None):
    import json as _json

    rows = rows if rows is not None else [{"key": "horn.length", "a": 1499.0,
                                          "b": 1600.0}]
    overlay = overlay if overlay is not None else {
        "series": [], "refused": "run run_b is on a different frequency grid; "
                                 "the curves cannot be shown together"}
    if when is None:
        tail = "  %s\n" % action
    else:
        tail = ("  window.addEventListener('load', function () {\n"
                "    setTimeout(function () { %s }, %d);\n"
                "  });\n" % (action, when))
    return """(function () {
  var data = %s;
  var rows = %s;
  var overlay = %s;
  window.fetch = function (url, opts) {
    url = String(url);
    if (url.indexOf('/api/diary/note') === 0) {
      var echo = document.createElement('div');
      echo.id = 'posted';
      echo.textContent = (opts && opts.body) || '';
      document.body.appendChild(echo);
      return Promise.resolve({ ok: true, status: 200, json: function () {
        return Promise.resolve({ ok: true, note: { text: 'saved' } }); } });
    }
    if (url.indexOf('/api/diary/diff') === 0) {
      return Promise.resolve({ ok: true, status: 200, json: function () {
        return Promise.resolve({ a: 'run_a', b: 'run_b', reason: null,
          code_version: {}, rows: rows }); } });
    }
    if (url.indexOf('/api/diary/overlay') === 0) {
      return Promise.resolve({ ok: true, status: 200, json: function () {
        return Promise.resolve(overlay); } });
    }
    if (url.indexOf('/api/diary') === 0) {
      return Promise.resolve({ ok: true, status: 200, json: function () {
        return Promise.resolve(data); } });
    }
    return Promise.resolve({ ok: false, status: 404, json: function () {
      return Promise.resolve({}); } });
  };
%s}());""" % (_json.dumps(_diary_data()), _json.dumps(rows),
             _json.dumps(overlay), tail)


def _diary_stale_script(action, newer_rows, older_rows):
    """Two diff answers out of order, by construction (see `_stale_script`)."""
    import json as _json

    return """(function () {
  var data = %s, newer = %s, older = %s;
  var diffs = 0, releaseOlder = null;
  function reply(body) {
    return { ok: true, status: 200, json: function () {
      return Promise.resolve(body); } };
  }
  function diff(rows) {
    return { a: 'run_a', b: 'run_b', reason: null, code_version: {}, rows: rows };
  }
  window.fetch = function (url) {
    url = String(url);
    if (url.indexOf('/api/diary/diff') === 0) {
      diffs += 1;
      if (diffs === 1) {
        return new Promise(function (res) {
          releaseOlder = function () { res(reply(diff(older))); };
        });
      }
      return Promise.resolve(reply(diff(newer))).then(function (r) {
        setTimeout(function () { if (releaseOlder) { releaseOlder(); } }, 0);
        return r;
      });
    }
    if (url.indexOf('/api/diary/overlay') === 0) {
      return Promise.resolve(reply({ series: [] }));
    }
    if (url.indexOf('/api/diary') === 0) {
      return Promise.resolve(reply(data));
    }
    return Promise.resolve({ ok: false, status: 404, json: function () {
      return Promise.resolve({}); } });
  };
  %s
}());""" % (_json.dumps(_diary_data()), _json.dumps(newer_rows),
             _json.dumps(older_rows), action)


def _diary_late_diff_script(action, rows):
    """One diff answer that lands 400 ms after the pick that asked for it."""
    import json as _json

    return """(function () {
  function reply(body) { return { ok: true, status: 200, json: function () {
    return Promise.resolve(body); } }; }
  window.fetch = function (url) {
    url = String(url);
    if (url.indexOf('/api/diary/diff') === 0) {
      return new Promise(function (res) {
        setTimeout(function () {
          res(reply({ a: 'run_a', b: 'run_b', reason: null, code_version: {},
                      rows: %s }));
        }, 400);
      });
    }
    if (url.indexOf('/api/diary/overlay') === 0) {
      return Promise.resolve(reply({ series: [] }));
    }
    if (url.indexOf('/api/diary') === 0) {
      return Promise.resolve(reply(%s));
    }
    return Promise.resolve({ ok: false, status: 404, json: function () {
      return Promise.resolve({}); } });
  };
  %s
}());""" % (_json.dumps(rows), _json.dumps(_diary_data()), action)


def test_diary_drops_an_answer_when_a_pick_starts_no_comparison(tmp_path,
                                                               pipeline_run):
    """HORN-75: a pick that leaves A == B must still invalidate the answer in
    flight, or an earlier comparison lands on screen as if it described this pick.
    """
    _skip_without_browser()
    action = ("window.HornflowDiary.load().then(function () {"
              " window.HornflowDiary.pick('a', 'run_a');"
              " window.HornflowDiary.pick('b', 'run_b');"
              " window.HornflowDiary.pick('b', 'run_a'); });")
    rows = [{"key": "horn.length", "a": 1499.0, "b": 1666.0}]
    html = _render_with(tmp_path, _local_view(pipeline_run),
                        _diary_late_diff_script(action, rows), at_end=True)
    pane = _rendered_pane(_dom(html, tab="diary", budget=8000), "pane-diary")
    assert "1666" not in pane


def _overlay_payload():
    """What `/api/diary/overlay` answers for two comparable runs (HORN-102)."""
    return {
        "title": "Level at 24 V rms, 1 m",
        "x_label": "Frequency (Hz)", "y_label": "Level (dB)", "refused": None,
        "series": [
            {"run_id": "run_a", "label": "u_fold fold, 60-200 Hz", "drive_vrms": 24.0,
             "distance_m": 1.0, "f_hz": [20.0, 50.0, 100.0],
             "spl_db": [90.0, 95.0, 100.0], "evidence": "ONE_DIMENSIONAL_SIMULATION"},
            {"run_id": "run_b", "label": "u_fold fold, 1600 mm", "drive_vrms": 24.0,
             "distance_m": 1.0, "f_hz": [20.0, 50.0, 100.0],
             "spl_db": [89.0, 94.0, 99.0], "evidence": "ONE_DIMENSIONAL_SIMULATION"},
        ],
    }


def test_the_overlay_names_its_axes_its_drive_and_which_curve_is_which(tmp_path,
                                                                     pipeline_run):
    """HORN-102: the overlay said "Level, both runs", with no axes and no A/B."""
    _skip_without_browser()
    action = ("window.HornflowDiary.load().then(function () {"
              " window.HornflowDiary.pick('a', 'run_a');"
              " window.HornflowDiary.pick('b', 'run_b'); });")
    html = _render_with(tmp_path, _local_view(pipeline_run),
                        _diary_script(action, overlay=_overlay_payload()), at_end=True)
    pane = _rendered_pane(_dom(html, tab="diary", budget=15000), "pane-diary")

    assert "Level at 24 V rms, 1 m" in pane
    assert "Frequency (Hz)" in pane and "Level (dB)" in pane
    assert "A · u_fold fold, 60-200 Hz" in pane
    assert "B · u_fold fold, 1600 mm" in pane


def test_diary_shows_refusal_text_for_mismatched_grids(tmp_path, pipeline_run):
    _skip_without_browser()
    action = ("window.HornflowDiary.load().then(function () {"
              " window.HornflowDiary.pick('a', 'run_a');"
              " window.HornflowDiary.pick('b', 'run_b'); });")
    html = _render_with(tmp_path, _local_view(pipeline_run),
                        _diary_script(action), at_end=True)
    pane = _rendered_pane(_dom(html, tab="diary", budget=15000), "pane-diary")
    assert "different frequency grid" in pane
    assert "horn.length" in pane


def test_diary_note_posts_run_id_and_text(tmp_path, pipeline_run):
    _skip_without_browser()
    action = ("window.HornflowDiary.load().then(function () {"
              " window.HornflowDiary.state.note = 'tried 1700 mm';"
              " window.HornflowDiary.saveNote(window.HornflowView); });")
    dom = _dom(_render_with(tmp_path, _local_view(pipeline_run),
                            _diary_script(action), at_end=True), tab="diary")
    assert 'id="posted"' in dom
    assert "run_id" in dom and "tried 1700 mm" in dom


def test_diary_is_read_only_in_static_mode(tmp_path, pipeline_run):
    """The snapshot still shows the run it was written for, from the model."""
    _skip_without_browser()
    view = _pipeline_view(pipeline_run)
    pane = _rendered_pane(_dom(_render(tmp_path, view), tab="diary"), "pane-diary")
    assert "python3 -m hornflow.app" in pane
    assert pipeline_run.name in pane
    assert view["diary"]["timeline"][0]["label"] in pane
    # comparing two runs and adding a note need the host, so neither is offered
    assert "Compare" not in pane
    assert "<textarea" not in pane


def test_diary_diff_shows_a_missing_value_as_na(tmp_path, pipeline_run):
    _skip_without_browser()
    action = ("window.HornflowDiary.load().then(function () {"
              " window.HornflowDiary.pick('a', 'run_a');"
              " window.HornflowDiary.pick('b', 'run_b'); });")
    rows = [{"key": "horn.length", "a": None, "b": 1600.0}]
    html = _render_with(tmp_path, _local_view(pipeline_run),
                        _diary_script(action, rows=rows), at_end=True)
    pane = _rendered_pane(_dom(html, tab="diary"), "pane-diary")
    assert "n/a" in pane
    assert ">null<" not in pane


def test_diary_clears_the_note_after_a_successful_save(tmp_path, pipeline_run):
    _skip_without_browser()
    action = ("window.HornflowDiary.load().then(function () {"
              " window.HornflowDiary.state.note = 'tried 1700 mm';"
              " return window.HornflowDiary.saveNote(window.HornflowView);"
              "}).then(function () {"
              " return window.HornflowDiary.load();"
              "}).then(function () {"
              " var area = document.querySelector('.diary-text');"
              " var probe = document.createElement('div');"
              " probe.id = 'note-value';"
              " probe.textContent = '[' + ((area && area.value) || '') + ']';"
              " document.body.appendChild(probe); });")
    dom = _dom(_render_with(tmp_path, _local_view(pipeline_run),
                            _diary_script(action), at_end=True), tab="diary")
    assert 'id="posted"' in dom and "tried 1700 mm" in dom
    assert 'id="note-value">[]<' in dom


def test_diary_ignores_a_stale_diff_answer(tmp_path, pipeline_run):
    """Two picks: the older diff must not replace the newer comparison."""
    _skip_without_browser()
    action = ("window.HornflowDiary.load().then(function () {"
              " window.HornflowDiary.pick('a', 'run_a');"
              " window.HornflowDiary.pick('b', 'run_b');"
              "}).then(function () {"
              " window.HornflowDiary.pick('b', 'run_c'); });")
    newer = [{"key": "horn.length", "a": 1499.0, "b": 1777.0}]
    older = [{"key": "horn.length", "a": 1499.0, "b": 1666.0}]
    html = _render_with(tmp_path, _local_view(pipeline_run),
                        _diary_stale_script(action, newer, older), at_end=True)
    pane = _rendered_pane(_dom(html, tab="diary", budget=15000), "pane-diary")
    assert "1777" in pane
    assert "1666" not in pane

def test_a_live_boot_hands_the_live_view_to_a_registered_tab(project,
                                                             live_server_factory):
    """Boot live, then open Workflow from the tab bar.

    A registered renderer reads `window.HornflowView`, which used to be set
    once at boot: a tab clicked under a live host drew the embedded snapshot.
    The page is the run's own and the project name moved after it was written,
    so the live and the embedded views differ by that one word (review of
    HORN-54; the tile on Bench is no longer a witness: the live preview answer
    owns the tiles, so the summary row is the sharper one).
    """
    _skip_without_browser()
    from conftest import _actions, update_state

    actions = _actions(project)
    page = actions.run_dir / "deliverables" / "viewer" / "viewer.html"
    marker = '<script src="ui/app.js"></script>'
    # The probe waits for the live note itself (a MutationObserver, not a
    # polling timer: virtual time can pass an interval before the fetch
    # resolves), then opens Workflow the way a click does.
    probe = ("<script>(function () {"
             " var done = false;"
             " function open() {"
             "   if (done) { return; }"
             "   done = true;"
             "   var btn = document.querySelector('#tabs .tab[data-pane=workflow]');"
             "   if (btn) { btn.click(); }"
             " }"
             " var observer = new MutationObserver(function () {"
             "   var note = document.getElementById('app-note');"
             "   if (note && /Local host connected/.test(note.textContent)) { open(); }"
             " });"
             " observer.observe(document.documentElement, { childList: true,"
             "   subtree: true, characterData: true });"
             " setTimeout(open, 5000);"
             "}());</script>" "\n")
    text = page.read_text(encoding="utf-8")
    assert marker in text
    page.write_text(text.replace(marker, probe + marker, 1), encoding="utf-8")

    def rename_the_project(state):
        state.project["name"] = "renamed after the page was written"
        return state

    update_state(actions.run_dir / "state.json", rename_the_project)
    server = live_server_factory(actions)
    dom = _dump_dom(server.base + "/viewer/viewer.html?tab=viewer", 8000)

    assert "Local host connected" in dom
    pane = _rendered_pane(dom, "pane-workflow")
    assert "renamed after the page was written" in pane


# ---------------------------------------------------------------------------
#  the bend editor on the Viewer tab (Phase 2 Task 2.6)
# ---------------------------------------------------------------------------
def test_bend_editor_never_computes_physics():
    """HORN-97: the editor posts a path and draws the reply (ADR-0013).

    The only geometry allowed is placing a handle at a point the model sent, so
    the arithmetic that would make this file a second physics path is banned.
    """
    js = (ROOT / "hornflow" / "viz" / "viewer" / "ui" / "bend.js").read_text(
        encoding="utf-8")
    for forbidden in ("Math.sqrt", "Math.pow", "Math.PI", "20 *", "Math.log",
                      "Math.atan", "Math.cos(", "Math.sin("):
        assert forbidden not in js, forbidden
    for required in ("/api/bend/preview", "/api/bend/save", "view.bend",
                     "report.checks", "presets", "out.bends"):
        assert required in js, required


def test_the_bend_panel_compares_no_report_number_itself():
    """Every verdict is the model's: ok/bad comes from `report.checks` (0.3).

    A threshold in this file is a second place the verdict can be decided, and
    the two can disagree.  The static rule bans a report field compared with a
    numeric literal; the checks list in `_bend_report` is the shape the panel
    prints.
    """
    import re

    js = (ROOT / "hornflow" / "viz" / "viewer" / "ui" / "bend.js").read_text(
        encoding="utf-8")
    assert re.search(r"report\.\w+\s*(<=|>=|<|>|===|!==)\s*[\d.]", js) is None
    assert "state.length / 6" not in js
    assert "Math.min(0.33" not in js
    assert "worst_risk +" not in js          # the word is printed, not assembled


def _bend_report(**kw):
    report = {
        "ok": True, "reasons": [], "bbox_m": [1.30, 1.60, 0.80],
        "fits_length": True,
        "checks": [
            {"key": "area_law", "label": "Area law along path",
             "text": "within 0 %", "verdict": "ok"},
            {"key": "clearance", "label": "Wall clearance", "text": "ok",
             "verdict": "ok"},
            {"key": "self_intersection", "label": "Self-intersection",
             "text": "none", "verdict": "ok"},
            {"key": "risk", "label": "Bend risk",
             "text": "medium (1.5 to 3 is the band)", "verdict": "warn"},
            {"key": "outside_size", "label": "Outside size",
             "text": "1.30 x 1.60 x 0.80 m", "verdict": "ok"},
            {"key": "panels", "label": "Plywood panels",
             "text": "14 - about 48 kg", "verdict": "ok"},
            {"key": "depth_budget", "label": "Depth budget",
             "text": "fits 900 mm", "verdict": "ok"},
        ],
        "clearance_ok": True, "self_intersection": False,
        "bends": [{"index": 1, "angle_deg": 175.0, "radius_m": 0.33,
                   "radius_ratio": 2.2, "point_m": [0.0, 0.0, 0.5],
                   "risk": "medium"}],
        "worst_risk": "medium",
        "risk_bands": {"low_above": 3.0, "medium_above": 1.5,
                       "over": "bend radius / duct hydraulic radius"},
        "min_radius_ok": True, "panel_count": 14, "est_mass_kg": 48.3,
        "centreline_length_m": 1.499, "area_law_rms": 0.0001,
        "area_law_max_rel": 0.0002, "depth_limit_mm": 900.0, "fits_depth": True,
        "fold_id": "path-r0.33-175-ab12", "family": "path",
        "evidence": "ANALYTICAL_ESTIMATE",
    }
    report.update(kw)
    return report


def _bend_body(**kw):
    return {"report": _bend_report(**kw), "glb_base64": "", "elapsed_ms": 12.0,
            "path_spec": {"parts": [{"leg_m": 0.2},
                                    {"radius_m": 0.33, "angle_deg": 180.0,
                                     "plane_deg": 0.0},
                                    {"leg_m": 0.1}],
                          "length_m": 1.499},
            "bends": [{"leg_before_m": 0.2, "angle_deg": 180.0,
                       "radius_m": 0.33, "plane_deg": 0.0}],
            "tail_m": 0.1, "length_m": 1.499}


def _bend_script(action="", body=None, stale=None):
    """A page script with a fake /api/bend/preview and one action.

    ``stale`` = {"newer": ..., "older": ...} releases two answers out of order:
    the older one is let go only once the newer one is on its way, so a loaded
    machine cannot decide the verdict (the discipline HORN-91 installed).
    """
    import json as _json

    body = body if body is not None else _bend_body()
    return _BEND_JS % (_json.dumps(body), _json.dumps(stale), action)


_BEND_JS = """(function () {
  var body = %s, stale = %s, calls = 0, releaseOlder = null;
  function reply(payload) { return { ok: true, status: 200, json: function () {
    return Promise.resolve(payload); } }; }
  window.fetch = function (url, opts) {
    url = String(url);
    if (url.indexOf('/api/bend/preview') === 0) {
      calls += 1;
      if (stale && calls === 1) {
        return new Promise(function (res) {
          releaseOlder = function () { res(reply(stale.older)); };
        });
      }
      if (stale) {
        return Promise.resolve(reply(stale.newer)).then(function (r) {
          setTimeout(function () { if (releaseOlder) { releaseOlder(); } }, 0);
          return r;
        });
      }
      return Promise.resolve(reply(body));
    }
    if (url.indexOf('/api/bend/save') === 0) {
      var echo = document.createElement('div');
      echo.id = 'bend-saved';
      echo.textContent = (opts && opts.body) || '';
      document.body.appendChild(echo);
      return Promise.resolve(reply({ ok: true, definition: 'x.yaml' }));
    }
    return Promise.resolve({ ok: false, status: 404, json: function () {
      return Promise.resolve({}); } });
  };
  %s
}());"""


def test_the_viewer_offers_the_bend_editor_and_draws_the_live_checks(
        tmp_path, pipeline_run):
    _skip_without_browser()
    action = "window.HornflowBend.render(window.HornflowView);"
    view = _local_view(pipeline_run)
    # The note's wording is the model's (view.acoustics); the editor prints it.
    view["acoustics"] = {"bent": True,
                         "label": "unchanged by bending (1-D model)",
                         "needs_3d": True,
                         "reason": ("bend 1 is medium risk; only a 3-D check "
                                    "can say what it costs"),
                         "evidence": "ANALYTICAL_ESTIMATE"}
    html = _render_with(tmp_path, view, _bend_script(action), at_end=True)
    pane = _rendered_pane(_dom(html, tab="viewer", budget=15000), "pane-viewer")

    assert 'class="bend-toolbar"' in pane
    bar = pane.split('class="bend-toolbar"', 1)[1].split("</div>", 1)[0]
    for label in ("Edit bends", "Start from", "Straight", ">J<", ">U<", ">S<"):
        assert label in bar, label
    for gone in ("Orbit", "Cutaway", "Dimensions"):
        assert gone not in bar, gone
    assert 'class="bend-panel"' in pane
    assert "Bend 1" in pane and "Angle" in pane and "Radius" in pane
    assert "Leg before" in pane
    assert "Live checks" in pane
    assert "Area law along path" in pane and "within 0 %" in pane
    assert "Wall clearance" in pane and "Self-intersection" in pane
    assert "Bend risk" in pane
    assert "medium (1.5 to 3 is the band)" in pane
    assert "1.30 x 1.60 x 0.80 m" in pane
    assert "14 - about 48 kg" in pane
    assert "needs a 3-D check" in pane
    assert "Save as fold candidate" in pane
    assert 'id="bend-done"' in _dom(html, tab="viewer", budget=15000)


def test_bend_ignores_a_stale_answer(tmp_path, pipeline_run):
    """Two drags, the older answer released last: the newer one stays painted."""
    _skip_without_browser()
    newer = _bend_body(panel_count=14, worst_risk="low")
    older = _bend_body(panel_count=99, worst_risk="high")
    action = ("window.HornflowBend.render(window.HornflowView);"
              " window.HornflowBend.ask(true);"
              " window.HornflowBend.ask(true);")
    html = _render_with(tmp_path, _local_view(pipeline_run),
                        _bend_script(action, stale={"newer": newer,
                                                    "older": older}),
                        at_end=True)
    dom = _dom(html, tab="viewer", budget=15000)
    pane = _rendered_pane(dom, "pane-viewer")

    assert 'id="bend-done"' in dom, "the page never painted an answer"
    assert "99 - about" not in pane, "the older answer overwrote the newer one"
    assert "14 - about" in pane


def test_bend_save_posts_the_path_and_the_run(tmp_path, pipeline_run):
    _skip_without_browser()
    action = ("window.HornflowBend.render(window.HornflowView);"
              " window.HornflowBend.saveBend();")
    dom = _dom(_render_with(tmp_path, _local_view(pipeline_run),
                            _bend_script(action), at_end=True), tab="viewer",
               budget=15000)
    assert 'id="bend-saved"' in dom
    assert "path_spec" in dom and "radius_m" in dom and "run_id" in dom


# ---------------------------------------------------------------------------
#  a bent curve says it is a 1-D result (Phase 2 Task 2.7)
# ---------------------------------------------------------------------------
_BENT_REASON = ("bend 1 is medium risk (radius 0.10 m against the duct's "
                "hydraulic radius); only a 3-D check can say what it costs")


def test_sound_says_a_bent_curve_is_a_one_dimensional_result(tmp_path,
                                                              pipeline_run):
    _skip_without_browser()
    view = _pipeline_view(pipeline_run)
    view["acoustics"] = {"bent": True,
                         "label": "unchanged by bending (1-D model)",
                         "needs_3d": True, "reason": _BENT_REASON,
                         "evidence": "ANALYTICAL_ESTIMATE"}
    pane = _sound_pane(_dom(_render(tmp_path, view), tab="sound"))

    assert "unchanged by bending (1-D model)" in pane
    assert "1-D model" in pane
    assert _BENT_REASON in pane


def test_the_bench_prints_the_bent_label_from_the_model(tmp_path, pipeline_run):
    _skip_without_browser()
    view = _local_view(pipeline_run)
    view["acoustics"] = {"bent": True,
                         "label": "unchanged by bending (1-D model)",
                         "needs_3d": False, "reason": None,
                         "evidence": "ANALYTICAL_ESTIMATE"}
    pane = _rendered_pane(_dom(_render(tmp_path, view), tab="bench"), "pane-bench")
    assert "unchanged by bending (1-D model)" in pane
