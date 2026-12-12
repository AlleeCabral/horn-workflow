"""Every screen-text claim runs on a real run, not on a trimmed fixture.

The reviewer's 1440 run on main showed GUI_REQUIRED and "u_fold fold" on Diary,
which the trimmed fixture the shell tests carry never had.  This test builds the
view from a pipeline run of the shipped example, so the text a person sees is the
text that was measured (T16 follow-up, HORN-204).
"""

from __future__ import annotations

import re
import sys
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from hornflow.app import view as V                                   # noqa: E402
from hornflow.io.state_store import load_state_file                  # noqa: E402
from dom_support import (dom as _dom, render as _render,             # noqa: E402
                         skip_unless_available as _skip_without_browser)

INTERNAL = ("GUI_REQUIRED", "u_fold", "headless", "pending_external", "n/a dB",
            "ONE_DIMENSIONAL_SIMULATION", "J_FOLD", "BEM_VALIDATED")


def _real_view(run_dir, host="local", fold=False):
    """The view a person would open: the run's own artifacts, no trimmed copy.

    ``fold`` says the ranked fold is the design, which is the one state in which
    the app draws and labels a bend (ADR-0019).
    """
    if fold:
        from conftest import fold_design_state

        state = fold_design_state(run_dir)
    else:
        state = load_state_file(Path(run_dir) / "state.json")
    return V.build_view(state, run_dir=Path(run_dir), host=host,
                        runs_available=[Path(run_dir).name])


def _context(dom: str, word: str) -> str:
    """The text around the first occurrence, so a failure names the spot."""
    at = dom.find(word)
    return "" if at < 0 else dom[max(0, at - 160):at + 80]


def _visible_text(dom: str) -> str:
    """What a reader reads: no scripts, no styles, no attributes."""
    stripped = re.sub(r"<(script|style)\b.*?</\1>", " ", dom, flags=re.S | re.I)
    return unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", stripped)))


def test_the_diary_timeline_speaks_plain_words(project):
    """The line the reviewer read on Diary: a plain design name, a plain badge."""
    from hornflow.app.actions import AppActions

    proj, run_id = project
    app = AppActions(proj, base_definition=proj / "params" / "horn_jbl_1200b.yaml",
                     run_dir=proj / "runs" / run_id)

    row = app.diary()["timeline"][0]

    assert "u_fold" not in row["label"] and "fold fold" not in row["label"]
    for badge in row["badges"]:
        for word in ("GUI_REQUIRED", "u_fold", "pending_external"):
            assert word not in badge["text"], badge["text"]


def test_no_internal_name_on_a_real_runs_diary_tab(pipeline_run):
    """The tab the reviewer read, from a pipeline run: one page, at 1440.

    The six-tab sweep over the trimmed fixture is test_ui_shell's; this one pays
    for the page the reviewer actually looked at (T16).
    """
    _skip_without_browser()
    page = _render(_real_view(pipeline_run, "static"))
    text = _visible_text(_dom(page, tab="diary", budget=6000, width=1440))
    for word in INTERNAL:
        assert word not in text, "%s on the diary tab of a real run: %s" % (
            word, _context(text, word))


def test_no_served_text_names_the_retired_program(project):
    """HORN-217: the app serves no AKABAK or .vips text, in any asset or view.

    The view JSON is what /api/view serves, the shell is the page itself, and the
    UI scripts are served beside them; every one is checked, so a sentence that
    slipped back into a screen fails here.
    """
    from hornflow.app.actions import AppActions
    from hornflow.viz import export

    proj, run_id = project
    app = AppActions(proj, base_definition=proj / "params" / "horn_jbl_1200b.yaml",
                     run_dir=proj / "runs" / run_id)
    view = app.view()
    served = [V.to_json(view), export.render_shell(title="t", app_view=view)]
    ui = ROOT / "hornflow" / "viz" / "viewer" / "ui"
    served += [(ui / name).read_text(encoding="utf-8")
               for name in ("app.js", "bench.js", "diary.js", "build.js",
                            "bend.js", "sound.js", "joint.js")]
    for text in served:
        for word in ("AKABAK", "akabak", ".vips"):
            assert word not in text, "the app still serves %r" % word


def test_build_says_the_rings_mass_the_material_and_the_l_size(pipeline_run):
    """The Make region's words and the L explanation, from a real run (T16)."""
    view = _real_view(pipeline_run, "static")
    build = view["tables"]["portable"]["build"]

    # one row per part now, so a row is found by what it is, not by where it sits
    # (HORN-227)
    rings = [row for row in build["parts"] if row["label"] == "throat ring"]
    l_parts = [row for row in build["parts"] if row["label"] != "throat ring"]
    assert rings and l_parts
    assert all(row["mass"] == "not weighed yet" for row in rings)
    for l_part in l_parts:
        assert "polycarbonate" in l_part["note"] and "_" not in l_part["note"]
    assert "910 x 1299" in build["l_size_note"]
    assert "two flats" in build["l_size_note"]


def test_build_lists_the_skeleton_horn_and_no_l_rows(pipeline_run):
    """The Build tab's parts are the skeleton horn's, by section and ring (HORN-222)."""
    view = _real_view(pipeline_run, "static")
    skeleton = view["tables"]["skeleton"]

    assert skeleton["sections"] == 5 and skeleton["printed_to_m"] == 0.29
    assert skeleton["joints_m"] == [0.29, 0.532, 0.774, 1.015, 1.257]
    assert skeleton["mouth_m"] == 1.499
    names = [row["name"] for row in skeleton["parts"]]
    assert any(name.startswith("S00 ") for name in names)      # the printed throat
    assert any(row["first_mode_hz"] for row in skeleton["parts"])
    assert skeleton["joint_b"]["screws"] == 0
    # The L rows left the default view; their data is still in the state.
    assert view["tables"]["portable"]["pieces"] == []

    page = _render(view)
    text = _visible_text(_dom(page, tab="build", budget=8000, width=1280))
    assert "S10 R1 ne" not in text
    assert "Joint B" in text and "no screws" in text
    # One summary row per section, opened to show its parts (round 2)
    for label in ("Printed throat", "Section 1", "Section 5", "Stiff bars"):
        assert label in text, label
    assert "Cut sheets" in text and "Plywood tiles" in text
    assert "These parts are the straight horn" not in text


def test_sound_says_the_run_carries_its_3d_mouth_results(pipeline_run):
    """A run with the mouth record does not pretend the 3-D check never ran (T16)."""
    view = _real_view(pipeline_run, "static")

    ground = next(region for region in view["sound"]["regions"]
                  if region["key"] == "ground")

    assert ground["available"] is True
    assert "record in Build" in ground["empty"]


def test_the_bench_marks_the_gates_high_pass_recommendation(pipeline_run):
    """A run with no high-pass block shows the gate's corner and order, marked.

    The shipped definitions have no ``simulation.highpass``, so these two sliders
    used to read "not set".  The recommendation is the model's, it is the curve the
    travel chart already draws with, and the page says so beside the number
    (T16 follow-up, HORN-204).
    """
    _skip_without_browser()
    state = load_state_file(Path(pipeline_run) / "state.json").to_dict()
    gate = next(row for row in state["validation"]["excursion"]["highpass_recommendation"]
                if row.get("feasible"))

    view = _real_view(pipeline_run, "local")
    bench = view["bench"]
    assert bench["values"]["simulation.highpass.fc_hz"] == gate["fc_hz"]
    assert bench["values"]["simulation.highpass.order"] == gate["order"]
    assert set(bench["recommended"]) == {"simulation.highpass.fc_hz",
                                          "simulation.highpass.order"}

    dom = _dom(_render(view), tab="bench", budget=8000, width=1440)
    for key in ("simulation.highpass.fc_hz", "simulation.highpass.order"):
        row = re.search(r'<label class="bench-row" data-key="%s".*?</label>'
                        % re.escape(key), dom, re.S)
        assert row is not None, key
        block = row.group(0)
        shown = re.search(r'<span class="bench-value">([^<]*)</span>', block).group(1)
        assert shown.strip() not in ("", "not set"), (key, block)
        mark = re.search(r'<span class="chip optional bench-recommended"[^>]*>', block)
        assert mark is not None and "hidden" not in mark.group(0), (key, block)
        assert "recommended" in block, key


def test_the_bend_line_is_plain_words_and_one_wording_for_the_check(pipeline_run):
    """Bend 1's risk without a bracket inside a bracket, and one label (HORN-204).

    The old line read "high (phase skew 290 deg at 200 Hz is high (medium above 30
    deg, high above 90))".  The reader gets the bend, its band, the number and what
    only a 3-D check can add; the button that starts it is called the same thing
    everywhere.
    """
    view = _real_view(pipeline_run, "static", fold=True)

    reason = view["acoustics"]["reason"]
    assert reason.startswith("Bend 1: ")
    assert "(" not in reason and ")" not in reason
    assert "out of step across the bend at" in reason
    assert "only the 3-D check can say what it costs" in reason

    assert view["bend"]["run_3d"]["label"] == "Run the 3-D check"
    # the wording, wherever the tab prints it (the model's own list of forbidden
    # words is data, not screen text, so it is not what this reads)
    printed = [view["acoustics"]["reason"], view["bend"]["run_3d"]["label"],
               view["bend"]["run_3d"]["expected"], view["bend"]["run_3d"]["why"]]
    printed += [region["produces"] for region in view["sound"]["regions"]]
    printed += [region["empty"] for region in view["sound"]["regions"]]
    everything = " ".join(printed)
    assert "headless" not in everything
    assert "Run 3-D" not in everything
    assert "3-D stage" not in everything
    for region in view["sound"]["regions"]:
        assert "3-D stage" not in region["produces"]
