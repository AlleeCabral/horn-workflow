"""Phase 2 tests: the nine-stage workflow model and the accordion Workflow tab.

Two layers are checked here:

1. the *model* (`hornflow/app/view.py`) owns the stages, their status, their lock
   reasons and every count - the browser must never derive any of it;
2. the *renderer* (`ui/app.js` / `ui/app.css`) is a static contract, plus a real
   browser smoke test driven by Playwright: one browser per test module and a fresh
   page per test (tests/dom_support.py), because a browser launch per assertion took
   195 s for this file alone (T13a).

Run standalone:  python3 tests/test_workflow_ui.py
Under pytest:    python3 -m pytest tests/test_workflow_ui.py -q
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from dom_support import (dom as _dom, dump as _dump, render as _render,      # noqa: E402
                         render_with as _render_with,
                         skip_unless_available as _skip_without_browser)

from hornflow.app import view as V                                          # noqa: E402
from hornflow.workflow.stages import STAGE_ORDER                            # noqa: E402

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
        "Acoustic and folded design", "3-D check",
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


def test_a_run_that_passed_every_stage_titles_its_open_answers_for_the_next_revision():
    """A finished run is not held back by its brief: those answers come later.

    The count stays the model's own (the freeze rule still needs it); what the
    Workflow tab prints is the model's title instead of "N blocking".
    """
    label = _run_view()
    assert all(g["status"] in ("passed", "skipped") for g in label["gates"])
    comp = label["completion"]
    assert comp["blocker_count"] > 0
    assert comp["blocking"] is False
    assert comp["open_answers_title"] == "Answers for the next brief revision"


def test_a_run_with_a_stage_still_to_run_counts_its_open_answers_as_blocking():
    state = _state()
    state["stages"]["REPORT_AND_EXPORT"]["status"] = "pending"

    comp = V.build_view(state, now=FIXED_NOW)["completion"]

    assert comp["blocker_count"] > 0
    assert comp["blocking"] is True
    assert comp["open_answers_title"] is None


def test_a_first_run_has_no_answers_title():
    comp = _first_run()["completion"]
    assert comp["blocking"] is True
    assert comp["open_answers_title"] is None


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


def test_the_3d_stage_says_when_the_headless_check_has_not_run():
    """The stage explains itself while the headless check has no record (HORN-217)."""
    state = _state()
    state.setdefault("validation", {}).pop("three_d", None)
    view = V.build_view(state, now=FIXED_NOW)
    rows = {r["id"]: r for r in view["workflow_stages"]}
    assert rows["verification_bem"]["name"] == "3-D check"
    assert "3-D solve" in (rows["verification_bem"]["note"] or "")
    # A passing headless record is the stage's own evidence, and the note goes.
    state["validation"]["three_d"] = {
        "status": "passed", "state": "BEM_UNVALIDATED",
        "geometry_sha256": "geometry",
        "badge": "3-D BEM, not validated",
        "cases": {"ground": {}, "free": {}}}
    state["validation"]["design"] = {"geometry_sha256": "geometry"}
    rows = {r["id"]: r for r in V.build_view(state, now=FIXED_NOW)["workflow_stages"]}
    assert rows["verification_bem"]["note"] is None


def test_every_stage_row_carries_the_note_fields():
    for label in (_first_run(), _run_view()):
        for r in label["workflow_stages"]:
            assert "note" in r and "blocked_by_evidence" in r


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
    dom = _dump(live.base + "/?tab=workflow", budget=8000, width=1280)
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
#  the renderer: real browser smoke test (Playwright; one browser per module)
# The page, the test's view and the browser are tests/dom_support.py's (T13a):
# this module reads a page's DOM through it and imports no other test module.


def _sound_pane(dom):
    return _rendered_pane(dom, "pane-sound")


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


def _pipeline_view(pipeline_run):
    from hornflow.io.state_store import load_state_file

    state = load_state_file(pipeline_run / "state.json")
    return V.build_view(state, run_dir=pipeline_run, now=FIXED_NOW)


def test_the_workflow_tab_titles_the_open_answers_instead_of_counting_blockers():
    """The tab prints the model's title, and no blocking count, on a passed run."""
    pane = _rendered_pane(_dom(_render(_run_view()), tab="workflow"))

    assert "Answers for the next brief revision" in pane
    assert "still missing" not in pane
    assert "blocking)" not in pane


def test_the_workflow_tab_still_counts_blockers_on_a_run_that_has_stages_left():
    state = _state()
    state["stages"]["REPORT_AND_EXPORT"]["status"] = "pending"
    pane = _rendered_pane(_dom(_render(V.build_view(state, now=FIXED_NOW)),
                               tab="workflow"))

    assert "still missing" in pane
    assert "Answers for the next brief revision" not in pane


def test_the_summary_band_lists_a_runs_own_warnings():
    """A manufacturing output the pipeline skipped is shown, not only logged.

    The state carries ``manufacturing_warnings``; the summary band counts them
    in ``validation warnings`` and lists the words under it.
    """
    state = _state()
    state["manufacturing_warnings"] = [
        "portable / skeleton build: S00 R4 throat ring wide wall 1/2: a 346 mm "
        "wide piece does not fit this bed even when short: make this part from "
        "plywood"]
    view = V.build_view(state, now=FIXED_NOW)

    assert view["current_state"]["warnings"] == 1
    pane = _rendered_pane(_dom(_render(view), tab="workflow"))
    assert "1 warning on this run" in pane
    assert "make this part from plywood" in pane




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


def _bent_view(pipeline_run, **kw):
    """The run with its ranked fold as the design: the Viewer draws a bend."""
    from conftest import fold_design_state

    return V.build_view(fold_design_state(pipeline_run), run_dir=pipeline_run,
                        now=FIXED_NOW, **kw)


def _bent_local_view(pipeline_run):
    return _bent_view(pipeline_run, host="local")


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
    pane = _rendered_pane(_dom(_render_with(_local_view(pipeline_run),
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
    dom = _dom(_render_with(_local_view(pipeline_run), script,
                            at_end=True), tab="bench")
    assert '"simulation.highpass.order":4' in dom


def test_bench_shows_the_mouth_area_readout(tmp_path, pipeline_run):
    _skip_without_browser()
    script = _bench_fetch_script(_preview_body(118.0), action=DRAG_LENGTH,
                                 when=None)
    pane = _rendered_pane(_dom(_render_with(_local_view(pipeline_run),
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
    pane = _rendered_pane(_dom(_render_with(_local_view(pipeline_run),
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
    pane = _rendered_pane(_dom(_render_with(_local_view(pipeline_run),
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
    # chrome helper: this test switches runs inside one page (T13a).
    pane = _rendered_pane(_dom(_render_with(_local_view(pipeline_run),
                                           script, at_end=True, legacy=True),
                               tab="bench", budget=15000), "pane-bench")
    # A new run carries nothing over: the old override is gone and the bench
    # previews the new run once, with every slider where it left them (mockup
    # 01-bench).  The fake answers every preview with 118.0 dB, so the number
    # proves nothing here; the empty override list does.
    assert 'value="1800"' in pane
    assert "Nothing: every slider is where the run left it." in pane
    # The heading names the run in words, not by its id (T16).
    assert "What changed: against" in pane
    assert "run_other" not in pane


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
    html = _render_with(_local_view(pipeline_run), script)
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
    view = _local_view(pipeline_run)
    body = _preview_body(120.0)
    body["curves"]["f_hz"] = view["curves"]["f_hz"]
    body["curves"]["spl_db"] = [120.0] * len(body["curves"]["f_hz"])
    script = _bench_fetch_script(body, action=DRAG_LENGTH,
                                 when=None)
    pane = _rendered_pane(_dom(_render_with(view,
                                           script, at_end=True), tab="bench"),
                          "pane-bench")
    # uPlot draws on a canvas; the legend is the contract the page publishes
    assert "reference (" in pane
    assert "variant (" in pane


def test_bench_does_not_overlay_a_different_frequency_grid(tmp_path, pipeline_run):
    _skip_without_browser()
    script = _bench_fetch_script(_preview_body(120.0), action=DRAG_LENGTH, when=None)
    pane = _rendered_pane(_dom(_render_with(_local_view(pipeline_run),
                                           script, at_end=True), tab="bench"),
                          "pane-bench")
    assert "Reference omitted: its frequency grid differs" in pane
    assert "variant (" in pane
    assert "reference (" not in pane


def test_new_project_starts_on_workflow_and_explicit_tab_is_preserved(
        tmp_path, live_server_factory):
    _skip_without_browser()
    import shutil
    from dom_support import _page
    from hornflow.app.actions import AppActions

    shutil.copytree(ROOT / "params", tmp_path / "params")
    page = _page()
    server = live_server_factory(AppActions(tmp_path))
    page.goto(server.base, wait_until="domcontentloaded")
    assert page.get_by_role("tab", name="Workflow").get_attribute("aria-selected") == "true"
    page.goto(server.base + "/?tab=viewer", wait_until="domcontentloaded")
    assert page.get_by_role("tab", name="Viewer").get_attribute("aria-selected") == "true"


def test_live_bench_variant_can_be_saved_reopened_and_compared(
        project, live_server_factory):
    _skip_without_browser()
    from conftest import _actions
    from dom_support import _page

    actions = _actions(project)
    server = live_server_factory(actions)
    page = _page()
    page.goto(server.base, wait_until="domcontentloaded")
    page.wait_for_function("window.HornflowBench && window.HornflowBench.state.result",
                           timeout=30000)
    assert page.locator("#pane-bench").is_visible()
    for width in (1280, 1440, 1920):
        page.set_viewport_size({"width": width, "height": 900})
        assert page.locator(".bench-shell").evaluate(
            "(e) => e.getBoundingClientRect().right") <= width
        assert page.locator(".bench-tiles").evaluate(
            "(e) => e.getBoundingClientRect().right") <= width
    initial = page.evaluate("window.HornflowBench.state.result.curves.spl_db")
    slider = page.locator('[data-key="horn.length"] input')
    slider.focus()
    with page.expect_response(lambda r: "/api/preview" in r.url and r.status == 200,
                              timeout=30000) as response:
        page.keyboard.press("ArrowRight")
    preview = response.value.json()
    assert preview["overrides"]["horn.length"] != 0
    assert preview["curves"]["spl_db"] != initial
    page.wait_for_function(
        "() => document.querySelector('#pane-bench').textContent.includes('variant (')",
        timeout=30000)
    assert " V" in page.locator('[data-chart="travel"]').inner_text()

    page.get_by_label("Variant name").fill("Longer horn")
    page.get_by_role("button", name="Save as new run").click()
    page.wait_for_function(
        """async () => {
          const progress = await (await fetch('/api/progress')).json();
          if (progress.state === 'failed') throw new Error(progress.error);
          return progress.state === 'done';
        }""", timeout=120000)
    page.wait_for_function(
        """() => [...document.querySelectorAll('#run-picker option')]
          .some(option => option.textContent.includes('Longer horn'))""", timeout=30000)
    variant_id = actions.progress()["run_id"]
    reference_id = project[1]
    page.select_option("#run-picker", reference_id)
    page.wait_for_function("(id) => window.HornflowBench.state.runId === id",
                           arg=reference_id)
    page.select_option("#run-picker", variant_id)
    page.wait_for_function("(id) => window.HornflowBench.state.runId === id",
                           arg=variant_id)
    page.get_by_role("tab", name="Diary", exact=True).click()
    page.locator(f'[data-run="{reference_id}"] [data-pick="a"]').click()
    page.locator(f'[data-run="{variant_id}"] [data-pick="b"]').click()
    page.wait_for_selector('[data-compare="names"]', timeout=30000)
    assert "Longer horn" in page.locator('[data-compare="names"]').inner_text()


def test_poll_refreshes_after_a_fast_run_finishes_between_polls(project, live_server_factory):
    _skip_without_browser()
    import shutil
    from conftest import _actions, update_state
    from dom_support import _page

    actions = _actions(project)
    old_id = project[1]
    actions._run.update(state="done", run_id=old_id, finished_utc="old")
    server = live_server_factory(actions)
    page = _page()
    page.goto(server.base, wait_until="domcontentloaded")
    page.wait_for_function(
        "() => document.querySelector('#app-note')?.textContent.includes('Local host connected')",
        timeout=30000)
    page.wait_for_function("(id) => window.HornflowBench && "
                           "window.HornflowBench.state.runId === id", arg=old_id)

    new_id = "run_fast_variant"
    new_dir = actions.run_root / new_id
    shutil.copytree(actions.run_dir, new_dir)
    update_state(new_dir / "state.json",
                 lambda state: state.run.update(run_id=new_id) or state)
    actions._adopt_run(new_id)
    actions._run.update(state="done", run_id=new_id, finished_utc="new")
    page.evaluate("window.HornflowPoll(true)")
    page.wait_for_function("(id) => window.HornflowBench.state.runId === id",
                           arg=new_id, timeout=30000)


def test_bench_is_read_only_in_static_mode(tmp_path):
    _skip_without_browser()
    pane = _rendered_pane(_dom(_render(_run_view()), tab="bench"),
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
    # Wait for the run switch rather than relying on Chrome virtual time.
    from dom_support import legacy_page, page_url
    ref = _render_with(view, script, legacy=True)
    dom = _dump(page_url(legacy_page(ref), "viewer"),
                wait_for="!!document.getElementById('scene-url')")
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
    html = _render_with(_local_view(pipeline_run),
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
    html = _render_with(_local_view(pipeline_run),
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
    html = _render_with(_local_view(pipeline_run),
                        _diary_script(action), at_end=True)
    pane = _rendered_pane(_dom(html, tab="diary", budget=15000), "pane-diary")
    assert "different frequency grid" in pane
    assert "horn.length" in pane


def test_diary_note_posts_run_id_and_text(tmp_path, pipeline_run):
    _skip_without_browser()
    action = ("window.HornflowDiary.load().then(function () {"
              " window.HornflowDiary.state.note = 'tried 1700 mm';"
              " window.HornflowDiary.saveNote(window.HornflowView); });")
    dom = _dom(_render_with(_local_view(pipeline_run),
                            _diary_script(action), at_end=True), tab="diary")
    assert 'id="posted"' in dom
    assert "run_id" in dom and "tried 1700 mm" in dom


def test_diary_is_read_only_in_static_mode(tmp_path, pipeline_run):
    """The snapshot still shows the run it was written for, from the model."""
    _skip_without_browser()
    view = _pipeline_view(pipeline_run)
    pane = _rendered_pane(_dom(_render(view), tab="diary"), "pane-diary")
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
    html = _render_with(_local_view(pipeline_run),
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
    dom = _dom(_render_with(_local_view(pipeline_run),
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
    html = _render_with(_local_view(pipeline_run),
                        _diary_stale_script(action, newer, older), at_end=True)
    pane = _rendered_pane(_dom(html, tab="diary", budget=15000), "pane-diary")
    assert "1777" in pane
    assert "1666" not in pane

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


def _bend_report(panel_count=14, worst_risk="medium", **kw):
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
             "text": "%s (1.5 to 3 is the band)" % worst_risk, "verdict": "warn"},
            {"key": "outside_size", "label": "Outside size",
             "text": "1.30 x 1.60 x 0.80 m outside the walls", "verdict": "ok"},
            {"key": "panels", "label": "Plywood panels",
             "text": "%d panels, about 48 kg" % panel_count, "verdict": "ok"},
            {"key": "depth_budget", "label": "Depth budget",
             "text": "fits 900 mm", "verdict": "ok"},
        ],
        "clearance_ok": True, "self_intersection": False,
        "bends": [{"index": 1, "angle_deg": 180.0, "radius_m": 0.33,
                   "radius_ratio": 2.2, "point_m": [0.0, 0.0, 0.5],
                   "risk": worst_risk}],
        "worst_risk": worst_risk,
        "risk_bands": {"low_above": 3.0, "medium_above": 1.5,
                       "over": "bend radius / duct hydraulic radius"},
        "min_radius_ok": True, "panel_count": panel_count, "est_mass_kg": 48.3,
        "centreline_length_m": 1.499, "area_law_rms": 0.0001,
        "area_law_max_rel": 0.0002, "depth_limit_mm": 900.0, "fits_depth": True,
        "fold_id": "path-r0.33-180-ab12", "family": "path",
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
    action = ("window.HornflowBend.render(window.HornflowView); "
              "window.HornflowBend.ask(true);")
    # The bend controls belong to a folded design (HORN-244): a straight horn shows
    # none, so this test asks for the editor with the run's ranked fold as the design.
    view = _bent_view(pipeline_run)
    # No skeleton colours: a run that carries them opens on the 3-D picture, and
    # this test is the side drawing and its panel.
    (view.get("viewer") or {}).pop("colours", None)
    # The note's wording is the model's (view.acoustics); the editor prints it.
    view["acoustics"] = {"bent": True,
                         "label": "unchanged by bending (1-D model)",
                         "needs_3d": True,
                         "reason": ("bend 1 is medium risk; only a 3-D check "
                                    "can say what it costs"),
                         "evidence": "ANALYTICAL_ESTIMATE"}
    from dom_support import dump as _dump, page_url as _page_url
    html = _render_with(view, _bend_script(action), at_end=True)
    # The live checks arrive from the preview call, so the page is read once that
    # call has answered (its row is on screen) rather than on a guess about timing.
    dom = _dump(_page_url(html, "viewer"), budget=15000, page_ref=html,
                wait_for="document.body.innerText.indexOf('Area law along path') >= 0")
    pane = _rendered_pane(dom, "pane-viewer")

    assert 'class="bend-toolbar"' in pane
    bar = pane.split('class="bend-toolbar"', 1)[1].split("</div>", 1)[0]
    # mockup 02: Orbit (the 3-D view), Dimensions, Edit bends, then the presets;
    # there is no Cutaway for now (HORN-188)
    for label in ("Orbit", "Dimensions", "Edit bends", "Start from", "Straight",
                  ">J<", ">U<", ">S<", "Position along path"):
        assert label in (pane if label == "Position along path" else bar), label
    # The bend editor offers no Cutaway.  The Viewer's own toolbar is the one place a
    # view control lives, and its Cutaway is drawn disabled until it is built
    # (HORN-221).
    start = pane.find('class="bend-toolbar"')
    assert start >= 0, "the bend editor drew no toolbar"
    assert "Cutaway" not in pane[start:pane.find('</div>', start)]
    assert 'id="bend-orbit"' in bar and 'aria-pressed="true"' in bar
    assert 'id="bend-dims"' in bar
    assert 'class="bend-panel"' in pane
    assert "Bend 1" in pane and "Angle" in pane and "Radius" in pane
    assert "Live checks" in pane
    assert "Area law along path" in pane and "within 0 %" in pane
    assert "Wall clearance" in pane and "Self-intersection" in pane
    assert "Bend risk" in pane
    assert "medium (1.5 to 3 is the band)" in pane
    assert "1.30 x 1.60 x 0.80 m outside the walls" in pane
    assert "14 panels, about 48 kg" in pane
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
    html = _render_with(_local_view(pipeline_run),
                        _bend_script(action, stale={"newer": newer,
                                                    "older": older}),
                        at_end=True)
    dom = _dom(html, tab="viewer", budget=15000)
    pane = _rendered_pane(dom, "pane-viewer")

    assert 'id="bend-done"' in dom, "the page never painted an answer"
    assert "99 panels" not in pane, "the older answer overwrote the newer one"
    assert "14 panels, about 48 kg" in pane


def test_bend_save_posts_the_path_and_the_run(tmp_path, pipeline_run):
    _skip_without_browser()
    action = ("window.HornflowBend.render(window.HornflowView);"
              " window.HornflowBend.saveBend();")
    dom = _dom(_render_with(_bent_local_view(pipeline_run),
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
    view = _bent_view(pipeline_run)
    view["acoustics"] = {"bent": True,
                         "label": "unchanged by bending (1-D model)",
                         "needs_3d": True, "reason": _BENT_REASON,
                         "evidence": "ANALYTICAL_ESTIMATE"}
    pane = _sound_pane(_dom(_render(view), tab="sound"))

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
    pane = _rendered_pane(_dom(_render(view), tab="bench"), "pane-bench")
    assert "unchanged by bending (1-D model)" in pane


def test_the_diary_tab_leads_with_the_design_the_question_and_the_step(tmp_path):
    """T5: the three lines on top of the Diary, from the view model."""
    _skip_without_browser()
    dom = _dom(_render(_run_view()), tab="diary")
    assert 'data-diary="top"' in dom
    for label in ("Current design", "Open question", "Next step"):
        assert label in dom, label
    assert "jbl_1200b_horn_60-200Hz" in dom
    assert "What is this for, and where will it stand?" in dom


# ---------------------------------------------------------------------------
#  the Viewer as mockup 02 draws it (HORN-188)
# ---------------------------------------------------------------------------
# The owner cannot read a screenshot, so the layout is proved by measuring the
# rendered page: label boxes against number boxes, the drawing against its
# column, the canvas against the side panel, at every supported width.
_DRAWING_PROBE = """(function () {
  var root = document.documentElement;
  function box(node) { return node.getBoundingClientRect(); }
  function overlaps(a, b) {
    return a.left < b.right - 0.5 && b.left < a.right - 0.5 &&
           a.top < b.bottom - 0.5 && b.top < a.bottom - 0.5;
  }
  function pairs(list) {
    var nodes = [];
    Array.prototype.forEach.call(list, function (node) { nodes.push(node); });
    return nodes;
  }
  var labels = pairs(document.querySelectorAll(
    '#pane-viewer .bend-label, #pane-viewer .bend-arc-label'));
  var numbers = pairs(document.querySelectorAll('#pane-viewer .bend-dim-label'));
  var collisions = 0, i, j;
  for (i = 0; i < labels.length; i += 1) {
    for (j = 0; j < numbers.length; j += 1) {
      if (overlaps(box(labels[i]), box(numbers[j]))) { collisions += 1; }
    }
  }
  var inside = 1, size = '', s = null, v = null;
  var svg = document.querySelector('#pane-viewer .bend-side');
  var view = document.getElementById('view');
  if (svg && view) {
    s = box(svg); v = box(view);
    inside = (s.left >= v.left - 1 && s.right <= v.right + 1 &&
              s.top >= v.top - 1 && s.bottom <= v.bottom + 1) ? 1 : 0;
    size = Math.round(s.width) + 'x' + Math.round(s.height);
  } else {
    inside = 0;
  }
  var covered = 0;
  var canvas = document.querySelector('#view canvas');
  var panel = document.querySelector('#pane-viewer .bend-panel');
  if (canvas && panel && box(canvas).width > 0) {
    covered = box(canvas).right > box(panel).left + 1 ? 1 : 0;
  }
  root.setAttribute('data-view-probe', 'collisions=' + collisions +
    ';inside=' + inside + ';size=' + size + ';covered=' + covered +
    ';scroll=' + root.scrollWidth);
}());"""


def _drawing_page(pipeline_run, width=1440, action=""):
    """The Viewer, rendered, with the drawing measured once it is on the page.

    The side drawing is the editor's own view: a run with the skeleton colours
    opens on the 3-D picture (mockup 11, HORN-221).  The first render applies that
    opening, the side flag is then set, and the second render paints the drawing
    this test measures.
    """
    view = _bent_local_view(pipeline_run)
    action = action or ("window.HornflowBend.render(window.HornflowView);"
                        " var b = document.getElementById('bend-edit');"
                        " if (b && b.getAttribute('aria-pressed') !== 'true')"
                        " { b.click(); }"
                        " window.HornflowBend.state.side = true;"
                        " window.HornflowBend.render(window.HornflowView);"
                        " window.HornflowBend.ask(true);")
    script = _bend_script(action) + chr(10) + _DRAWING_PROBE
    return view, _dom(_render_with(view, script, at_end=True), tab="viewer",
                      budget=15000, width=width)


def _probe(dom):
    found = re.search(r'data-view-probe="([^"]*)"', dom)
    assert found is not None, "the layout probe did not run"
    return dict(part.split("=", 1) for part in found.group(1).split(";") if part)


def test_the_viewer_draws_the_channel_the_centre_the_bend_and_its_sizes(
        tmp_path, pipeline_run):
    _skip_without_browser()
    view, dom = _drawing_page(pipeline_run)
    pane = _rendered_pane(dom, "pane-viewer")
    picture = view["bend"]["side_view"]

    # the channel is the band between the two walls, as the mockup draws it
    assert pane.count('class="bend-channel"') == 1
    assert 'data-channel="band"' in pane
    assert 'data-wall="outer"' in pane and 'data-wall="inner"' in pane
    assert len(picture["channel"]) == len(picture["outer"]) + len(picture["inner"])
    # the centre path is dashed and the bend is an orange arc with a handle
    assert 'data-centre="path"' in pane
    centre = _rule("bend-centre")
    assert "stroke-dasharray" in centre, centre
    assert 'data-bend="1"' in pane and 'data-handle="1"' in pane
    assert "stroke: var(--accent)" in _rule("bend-arc")
    assert picture["bends"][0]["label"]
    assert picture["bends"][0]["label"] in pane
    # the driver is a box and the mouth carries its size
    assert 'data-driver="box"' in pane and ">driver<" in pane
    assert picture["mouth"]["size_text"] and picture["mouth"]["size_text"] in pane
    # the two dimensions the picture can measure, named, with the numbers the model
    # measured; the depth is across this plane and lives in the caption instead
    for name in ("width", "height"):
        assert 'data-dim="%s"' % name in pane, name
    assert 'data-dim="depth"' not in pane
    assert picture["size"]["labels"]["width"] in pane
    assert picture["size"]["labels"]["height"] in pane
    assert picture["size"]["outside_text"] in pane
    # the hint line under the drawing is the model's, and it has the path length
    assert 'data-hint="drawing"' in pane and picture["hint"] in pane


def test_the_viewer_says_one_outside_size_and_the_smaller_drawing(
        tmp_path, pipeline_run):
    """One source for the outside size, and the drawing's own box labelled apart."""
    _skip_without_browser()
    view, dom = _drawing_page(pipeline_run)
    size = view["bend"]["side_view"]["size"]

    # one string names the outside size, and the drawing's box is named as a view
    assert "outside the walls" in size["outside_text"]
    assert "in this view" in size["drawing_text"]
    # the caption over the drawing carries both, each labelled
    assert dom.count(size["caption"]) == 1, size["caption"]
    assert '<div id="info">%s</div>' % size["caption"] in dom
    assert size["outside_text"] in size["caption"]
    assert size["drawing_text"] in size["caption"]
    # the checks row prints the same outside string, not a second spelling of it
    assert size["outside_text"] in _rendered_pane(dom, "pane-viewer")
    assert size["drawing"][0] < size["outside"][0]
    assert "m wide in this view" in dom and "m tall in this view" in dom


def test_the_viewer_keeps_labels_numbers_and_points_apart(tmp_path, pipeline_run):
    """No label box overlaps a number box, and nothing leaves its column."""
    _skip_without_browser()
    _view, dom = _drawing_page(pipeline_run)
    measured = _probe(dom)

    assert measured["collisions"] == "0", measured
    assert measured["inside"] == "1", measured
    assert measured["covered"] == "0", measured
    assert int(measured["scroll"]) <= 1440, measured


def test_the_viewer_drawing_fits_at_1280_1440_and_1920(tmp_path, pipeline_run):
    """The mockup is fixed at 1440; this drawing is not (HORN-188)."""
    _skip_without_browser()
    for width in (1280, 1440, 1920):
        _view, dom = _drawing_page(pipeline_run, width=width)
        measured = _probe(dom)
        assert measured["inside"] == "1", (width, measured)
        assert measured["collisions"] == "0", (width, measured)
        assert int(measured["scroll"]) <= width, (width, measured)


def test_the_drawn_channel_is_a_band_that_closes_at_the_pinch(tmp_path, pipeline_run):
    """The hook was the drawing; the pinch is the body.

    One offset polygon folded back on itself where the in-plane half height passes
    the bend radius, and drew a hook the duct does not have.  The band runs along
    the outer wall and back along the inner one, so the fill closes at the pinch and
    the model names the closing (test_fold_live holds that sentence).

    Since HORN-209 the run picks the J fold, which clears its bends, so the pinching
    path is the U fold the editor previews; the answer is the model's own, not a
    hand-written one.
    """
    _skip_without_browser()
    answer = _preview_answer(pipeline_run)
    picture = answer["side_view"]

    band = picture["channel"]
    assert len(band) == len(picture["outer"]) + len(picture["inner"])
    assert band[:len(picture["outer"])] == picture["outer"]
    assert picture["pinch"] is not None, "the model did not find the pinch"
    assert picture["pinch"]["mm"] > 0, picture["pinch"]
    action = ("window.HornflowBend.render(window.HornflowView);"
              " window.HornflowBend.ask(true);")
    dom = _dom(_render_with(_local_view(pipeline_run),
                            _bend_script(action, body=answer), at_end=True),
               tab="viewer", budget=15000)
    pane = _rendered_pane(dom, "pane-viewer")
    # the page draws the band once, with both walls stroked
    assert pane.count('class="bend-channel"') == 1
    assert 'fill-rule="evenodd"' in pane


def _rule(name):
    """One rule out of app.css, for the static half of these checks."""
    css = (UI / "app.css").read_text(encoding="utf-8")
    at = css.index(".%s {" % name)
    return css[at:css.index("}", at)]


# ---------------------------------------------------------------------------
#  the drawing's text: the mockup's size, inside its box at a 900 px window
# ---------------------------------------------------------------------------
_TEXT_PROBE = """(function () {
  var root = document.documentElement;
  var svg = document.querySelector('#pane-viewer .bend-side');
  var panel = document.querySelector('#pane-viewer .bend-panel');
  var out = [];
  var texts = svg ? svg.querySelectorAll('text') : [];
  var box = svg ? svg.getBoundingClientRect() : null;
  var outside = 0;
  if (box) {
    Array.prototype.forEach.call(texts, function (node) {
      var b = node.getBoundingClientRect();
      if (b.left < box.left - 0.5 || b.right > box.right + 0.5 ||
          b.top < box.top - 0.5 || b.bottom > box.bottom + 0.5) { outside += 1; }
    });
  }
  var panelOut = 0;
  var panelBox = panel ? panel.getBoundingClientRect() : null;
  if (panelBox) {
    Array.prototype.forEach.call(panel.querySelectorAll('*'), function (node) {
      var text = (node.textContent || '').trim();
      if (!text || node.children.length) { return; }
      var b = node.getBoundingClientRect();
      if (b.width <= 0 || b.height <= 0) { return; }
      if (b.bottom > panelBox.bottom + 0.5 || b.top < panelBox.top - 0.5 ||
          b.right > panelBox.right + 0.5 || b.left < panelBox.left - 0.5) {
        panelOut += 1;
      }
    });
  }
  var drawing = texts.length ? parseFloat(getComputedStyle(texts[0]).fontSize) : 0;
  var inside = panel ? parseFloat(getComputedStyle(panel).fontSize) : 0;
  out.push('texts=' + texts.length, 'outside=' + outside,
           'drawing=' + drawing, 'panel=' + inside, 'panelout=' + panelOut);
  root.setAttribute('data-text-probe', out.join(';'));
}());"""


def test_every_drawing_and_panel_text_stays_in_its_box_at_900(
        tmp_path, pipeline_run):
    """At a 900 px window no text leaves the drawing or the panel, at any width."""
    _skip_without_browser()
    view = _bent_local_view(pipeline_run)
    action = ("window.HornflowBend.render(window.HornflowView);"
              " window.HornflowBend.ask(true);")
    script = _bend_script(action) + chr(10) + _TEXT_PROBE
    measured = {}
    for width in (1280, 1440, 1920):
        dom = _dom(_render_with(view, script, at_end=True), tab="viewer",
                   budget=15000, width=width, height=900)
        found = re.search(r'data-text-probe="([^"]*)"', dom)
        assert found is not None, ("the text probe did not run", width)
        measured[width] = dict(part.split("=", 1)
                               for part in found.group(1).split(";") if part)
        seen = measured[width]
        # the driver, the mouth, the bend label and the two dimension numbers
        assert int(seen["texts"]) >= 5, (width, seen)
        assert seen["outside"] == "0", (width, seen)
        assert seen["panelout"] == "0", (width, seen)
        # the mockup's size, and at most 1.2 times the panel's own text
        assert float(seen["drawing"]) <= 1.2 * float(seen["panel"]), (width, seen)
        assert float(seen["drawing"]) >= 14.0, (width, seen)


def test_the_bend_label_its_slider_and_the_checks_read_one_value_each(pipeline_run):
    """The label, the slider and the checks read the same values, not copies."""
    view = _bent_local_view(pipeline_run)
    picture = view["bend"]["side_view"]
    row = view["bend"]["bends"][0]

    label = picture["bends"][0]["label"]
    assert label == "Bend 1 · %d deg · R %.2f m" % (round(row["angle_deg"]),
                                                   row["radius_m"]), label
    # the outside size is one string: the drawing's caption and the checks agree
    assert "outside the walls" in picture["size"]["outside_text"]
    assert picture["size"]["outside_text"] in picture["size"]["caption"]


# ---------------------------------------------------------------------------
#  one number per value, and every size named (HORN-188)
# ---------------------------------------------------------------------------
def test_the_drawing_and_the_outside_size_are_each_named_for_what_they_measure(
        tmp_path, pipeline_run):
    """The picture is the bend plane; the outside size is the finished box.

    A reader saw "0.91 m tall" beside "Outside size 1.30 x 1.64 x 0.82 m", two
    heights that cannot agree: the drawing's height is the duct's extent in the
    plane the path turns in, and the outside height is the axis this view does not
    show.  Every dimension the drawing prints names its own measure, so the two
    numbers read as two things rather than one mistake (HORN-188).
    """
    _skip_without_browser()
    view, dom = _drawing_page(pipeline_run)
    pane = _rendered_pane(dom, "pane-viewer")
    size = view["bend"]["side_view"]["size"]

    assert size["drawing"][1] != size["outside"][1], "the two heights really differ"
    captions = re.findall(r'class="bend-dim-label"[^>]*>([^<]*)<', pane)
    assert len(captions) == 2, captions
    for text in captions:
        assert re.fullmatch(r"[-\d.]+ m (wide|tall|deep)", text.strip()) is None, text
    assert all("in this view" in text for text in captions), captions
    # the caption over the picture names both sizes, and the checks row prints the
    # outside size, so the two numbers never share a word
    assert size["caption"] in pane
    assert size["outside_text"] in pane


def _preview_answer(pipeline_run):
    """The model's answer to the U fold's preview, without the mesh to carry around.

    A rendered test needs the picture the *model* sends, not a hand-written one: the
    label and the rows in it are what the server wrote, which is the thing under
    test (HORN-188).
    """
    from hornflow import config
    from hornflow.app.bend import bend_preview
    from hornflow.architecture.front_loaded import build_master
    from hornflow.fold import PathSpec
    from hornflow.io.state_store import load_state_file

    state = load_state_file(pipeline_run / "state.json")
    params = config.load(ROOT / "params" / "horn_jbl_1200b.yaml")
    _, master = build_master(params, "folded_horn")
    answer = bend_preview(pipeline_run, state,
                          PathSpec.u_fold(master.length, 0.33).to_dict())
    answer["glb_base64"] = ""
    return answer


def test_the_bend_label_and_the_angle_slider_show_one_number(tmp_path, pipeline_run):
    """Two rendered texts, one bend: the label in the drawing and its slider agree.

    The U fold is asked for 180 deg and the bend the model measures covers a little
    less of the arc than that, so the label read "175 deg" beside a slider reading
    180: two numbers for one bend.  The label is written from the editor's own row.
    """
    _skip_without_browser()
    answer = _preview_answer(pipeline_run)
    action = ("window.HornflowBend.render(window.HornflowView);"
              " window.HornflowBend.ask(true);")
    dom = _dom(_render_with(_local_view(pipeline_run),
                            _bend_script(action, body=answer), at_end=True),
               tab="viewer", budget=15000)
    pane = _rendered_pane(dom, "pane-viewer")

    drawn = re.search(r'class="bend-arc-label"[^>]*>([^<]*)<', pane)
    shown = re.search(r'>Angle</label><span class="bend-value">([^<]*)</span>', pane)
    assert drawn is not None and shown is not None, pane[:600]
    angle = re.search(r"(-?\d+) deg", drawn.group(1))
    slider = re.search(r"(-?\d+) deg", shown.group(1))
    assert angle and slider, (drawn.group(1), shown.group(1))
    assert angle.group(1) == slider.group(1), (drawn.group(1), shown.group(1))
    assert "R %.2f m" % answer["bends"][0]["radius_m"] in drawn.group(1), \
        drawn.group(1)


_CAPTION_PROBE = """(function () {
  var root = document.documentElement, info = document.getElementById('info');
  var before = info ? info.textContent : '';
  if (info) { info.textContent = ''; }
  root.setAttribute('data-caption-probe', 'before=' + (before ? 1 : 0));
  window.HornflowBend.ask(true);
  window.setTimeout(function () {
    var now = info ? info.textContent : '';
    root.setAttribute('data-caption-probe', 'before=' + (before ? 1 : 0) +
                      ';after=' + (now ? 1 : 0));
  }, 500);
}());"""


def test_the_caption_over_the_drawing_is_written_with_the_picture(tmp_path,
                                                                 pipeline_run):
    """Every paint of the tab writes the caption, not only its first render.

    The caption is the one place a reader sees the outside size and the drawing's
    own box together, named apart; a paint that leaves it empty hides that, which
    is what the live host showed while the tests read the first render (HORN-188).
    """
    _skip_without_browser()
    answer = _preview_answer(pipeline_run)
    action = "window.HornflowBend.render(window.HornflowView);"
    script = _bend_script(action, body=answer) + chr(10) + _CAPTION_PROBE
    # The caption is the fold's outside size, so this is a folded design (HORN-244).
    dom = _dom(_render_with(_bent_view(pipeline_run), script, at_end=True),
               tab="viewer", budget=15000)
    found = re.search(r'data-caption-probe="([^"]*)"', dom)
    assert found is not None, "the caption probe did not run"
    seen = dict(part.split("=", 1) for part in found.group(1).split(";") if part)
    assert seen["before"] == "1", seen      # the first render wrote it
    assert seen.get("after") == "1", seen   # and a later paint writes it again


_ACTIONS_PROBE = """(function () {
  var root = document.documentElement;
  function lines(node) {
    var range = document.createRange();
    range.selectNodeContents(node);
    return range.getClientRects().length;
  }
  function lastLine(node) {
    var range = document.createRange();
    range.selectNodeContents(node);
    var rects = range.getClientRects();
    return rects.length ? rects[rects.length - 1] : null;
  }
  var panel = document.querySelector('#pane-viewer .bend-panel');
  var actions = document.querySelector('#pane-viewer .bend-actions');
  var expected = document.querySelector('#pane-viewer .bend-run-3d-expected');
  var buttons = [], most = 0, below = 0, inside = 0;
  Array.prototype.forEach.call(actions ? actions.querySelectorAll('button') : [],
    function (node) {
      buttons.push(node);
      var count = lines(node);
      if (count > most) { most = count; }
    });
  var box = panel ? panel.getBoundingClientRect() : null;
  if (box) {
    buttons.concat(expected ? [expected] : []).forEach(function (node) {
      var last = lastLine(node);
      if (!last) { return; }
      if (last.bottom > box.bottom + 0.5 || last.bottom > window.innerHeight + 0.5) {
        below += 1;
      }
    });
  }
  if (box && expected) {
    var e = expected.getBoundingClientRect();
    inside = (e.left >= box.left - 0.5 && e.right <= box.right + 0.5 &&
              e.top >= box.top - 0.5) ? 1 : 0;
  }
  root.setAttribute('data-actions-probe', 'lines=' + most + ';buttons=' +
                    buttons.length + ';below=' + below + ';inside=' + inside);
}());"""


def test_the_two_bottom_buttons_fit_and_their_sentence_is_not_cut_at_900(
        tmp_path, pipeline_run):
    """At a 900 px window the actions are two buttons and their price, all whole.

    The row was one flex line, so each button broke over three lines and the 3-D
    check's price was squeezed into a third column; at 900 px the panel cut the end
    of that sentence off the bottom of the window (HORN-188).
    """
    _skip_without_browser()
    answer = _preview_answer(pipeline_run)
    action = ("window.HornflowBend.render(window.HornflowView);"
              " window.HornflowBend.ask(true);")
    script = _bend_script(action, body=answer) + chr(10) + _ACTIONS_PROBE
    dom = _dom(_render_with(_local_view(pipeline_run), script, at_end=True),
               tab="viewer", budget=15000, width=1280, height=900)
    found = re.search(r'data-actions-probe="([^"]*)"', dom)
    assert found is not None, "the actions probe did not run"
    seen = dict(part.split("=", 1) for part in found.group(1).split(";") if part)
    assert seen["buttons"] == "2", seen     # both actions are in the row
    assert int(seen["lines"]) <= 2, seen    # a label on one line, two at worst
    assert seen["below"] == "0", seen       # no last line falls past the panel
    assert seen["inside"] == "1", seen      # the price stays inside the panel

