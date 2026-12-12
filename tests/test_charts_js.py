"""Static checks for the Results tab scripts (Phase 1 Task 5).

The rule these tests enforce: the browser never computes physics, verdicts or
completion.  The two new scripts may format a number the model sent and map it to
a pixel; they may not derive it.  `charts.js` marks its coordinate mapping with a
pair of comments so exactly that block is whitelisted, and nothing else is.

Run standalone:   python3 tests/test_charts_js.py
Run under pytest: python3 -m pytest tests/test_charts_js.py -q
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

UI = ROOT / "hornflow" / "viz" / "viewer" / "ui"
NEW_SCRIPTS = [UI / "charts.js", UI / "build.js", UI / "sound.js",
               UI / "bench.js", UI / "diary.js", UI / "colours.js"]

# What "computing physics in the browser" looks like in this codebase.
FORBIDDEN = [r"Math\.sqrt", r"Math\.pow", r"Math\.log\(", r"\*\s*1\.414",
             r"\b20\s*\*", r"\b10\s*\*"]

WHITELIST_START = "HORNFLOW-COORDINATES-ONLY BEGIN"
WHITELIST_END = "HORNFLOW-COORDINATES-ONLY END"


def _without_whitelist(text: str) -> str:
    start = text.find(WHITELIST_START)
    end = text.find(WHITELIST_END)
    if start < 0 or end < 0:
        return text
    return text[:start] + text[end:]


def test_new_js_never_computes_physics():
    for path in NEW_SCRIPTS:
        body = _without_whitelist(path.read_text(encoding="utf-8"))
        for pattern in FORBIDDEN:
            assert not re.search(pattern, body), f"{path.name} matches {pattern}"


def test_charts_whitelists_exactly_its_coordinate_mapping():
    """uPlot owns the line charts now; the ring and the grid map still add up here."""
    text = (UI / "charts.js").read_text(encoding="utf-8")
    blocks = text.split(WHITELIST_START)[1:]
    assert blocks and all(WHITELIST_END in block for block in blocks)
    mapping = "".join(block.split(WHITELIST_END)[0] for block in blocks)
    assert "polarPoint" in mapping and "mapCellRect" in mapping
    assert "Math.PI" in mapping
    # the frequency axis is uPlot's (a log scale), not arithmetic here
    assert "window.uPlot" in text and "distr" in text


def test_the_run_picker_opens_a_run_instead_of_starting_a_new_one():
    """Choosing a run in the picker is a switch, not a new run (HORN-237).

    The picker posted to the start endpoint, so choosing an older run asked for a
    frozen brief and answered "no frozen brief yet: freeze one first".
    """
    text = (UI / "app.js").read_text(encoding="utf-8")
    start = text.index("function wireRunPicker")
    picker = text[start:start + 900]

    assert "/api/run/select" in picker
    assert "'/api/run'" not in picker


def test_a_server_error_tells_the_person_what_to_try():
    """The 500 body is a sentence a person can act on, not a pointer to a log."""
    text = (ROOT / "hornflow" / "app" / "server.py").read_text(encoding="utf-8")
    assert "see the server log" not in text
    assert "try again" in text.lower() or "restart" in text.lower()


def test_build_renders_the_models_words():
    text = (UI / "build.js").read_text(encoding="utf-8")
    # Every row, note and badge is the model's (tables.portable).
    assert "tables" in text and "portable" in text
    assert "data-portable" in text                  # the region's hook, as before
    assert "HornflowBuild" in text
    # The architecture sentence is the model's (tables.winner_note): a tie and
    # "nothing feasible" are different findings (review of HORN-54), and it now
    # sits on the Diary under the run (T1).
    diary = (UI / "diary.js").read_text(encoding="utf-8")
    assert "winner_note" in diary
    assert "No acoustic winner" not in text


def test_the_badge_class_comes_from_the_evidence_label():
    """The class keys on the model's evidence field, not on the badge wording."""
    text = (UI / "dom.js").read_text(encoding="utf-8")
    assert "item.evidence" in text
    assert "EVIDENCE_CLASS" in text
    assert "item.badge === '3-D BEM'" not in text
    for label in ("MEASURED", "BEM_SIMULATION", "ANALYTICAL_ESTIMATE"):
        assert label in text, label


def test_the_charts_use_the_axis_labels_the_page_sends():
    charts = (UI / "charts.js").read_text(encoding="utf-8")
    bench = (UI / "bench.js").read_text(encoding="utf-8")
    sound = (UI / "sound.js").read_text(encoding="utf-8")
    assert bench.count("xLabel:") >= 2 and bench.count("yLabel:") >= 2
    assert "xLabel:" in sound and "yLabel:" in sound
    assert "spec.xLabel" in charts and "spec.yLabel" in charts
    assert "Frequency (Hz)" in bench


def test_app_js_builds_the_tab_list_from_the_page_and_the_registry():
    """No hard-coded tab array: the panes and the registry are the list.

    `register(name, label, render)` also has to use its label; it used to
    ignore it, so a tab could not name itself (review of HORN-54).
    """
    text = (UI / "app.js").read_text(encoding="utf-8")
    assert "['viewer', 'workflow', 'results']" not in text
    assert "#panes .pane" in text
    assert text.count("btn.textContent = label") >= 1
    assert "register: function (name, label, render)" in text


def test_apply_view_hands_the_live_view_to_every_tab():
    """`window.HornflowView` was set once at boot, so a tab clicked later drew
    the embedded snapshot under a live host (review of HORN-54)."""
    text = (UI / "app.js").read_text(encoding="utf-8")
    block = text.split("function applyView(v)")[1].split("function poll(")[0]
    assert "window.HornflowView = view;" in block


def test_the_page_styles_a_stalled_run():
    text = (UI / "app.js").read_text(encoding="utf-8")
    css = (UI / "app.css").read_text(encoding="utf-8")
    assert "state === 'stalled'" in text
    assert ".chip.stalled" in css


def test_app_js_exposes_the_tab_registry_and_reads_the_model():
    text = (UI / "app.js").read_text(encoding="utf-8")
    assert "window.HornflowTabs" in text and "register: function" in text
    # The summary reads the model's 3-D words, and the outcome strip the model's
    # critic list; the manual import notice and the W7 text left with HORN-217.
    assert "threeDChipClass(" in text
    assert "cs.three_d_label" in text
    assert "oc.critic" in text


def test_app_js_has_no_dash_escapes():
    text = (UI / "app.js").read_text(encoding="utf-8")
    assert "\\u2013" not in text and "\\u2014" not in text


def test_the_diary_keeps_the_newest_answer_and_never_prints_null():
    """Two picks race; the older diff must not replace the newer comparison.

    A missing value is a gap ("n/a"), and a stored note leaves the box empty
    (review of HORN-57).
    """
    text = (UI / "diary.js").read_text(encoding="utf-8")
    assert "seq !== state.seq" in text
    assert "show(row.a)" in text and "String(row.a)" not in text
    assert "state.note = ''" in text
    assert "(view || {}).diary" in text


def test_the_page_loads_the_scripts_after_app():
    html = (ROOT / "hornflow" / "viz" / "viewer" / "index.html").read_text(
        encoding="utf-8")
    assert html.index("ui/app.js") < html.index("ui/charts.js")
    assert html.index("ui/charts.js") < html.index("ui/build.js")


def test_the_scene_url_and_its_run_guard_come_from_the_model():
    """`viewer/scene.glb` relative to the page was a folder too deep (404).

    The page resolves the scene from `view.viewer` against its own URL, and a
    scene that arrives after a newer run was asked for is not mounted.
    """
    html = (ROOT / "hornflow" / "viz" / "viewer" / "index.html").read_text(
        encoding="utf-8")
    assert "viewer.scene" in html and "viewer.html" in html
    block = html.split("reload: function (runId)")[1].split("};")[0]
    assert "sceneWanted" in block
    assert block.index("sceneWanted") < block.index("mountRoot(gltf.scene)")
    assert html.index("ui/build.js") < html.index("ui/bench.js")
    assert html.index("ui/sound.js") < html.index("ui/bench.js")
    assert html.index("ui/bench.js") < html.index("ui/diary.js")


def test_the_diary_tab_reads_the_model_and_writes_one_note():
    text = (UI / "diary.js").read_text(encoding="utf-8")
    assert "/api/diary" in text and "/api/diary/note" in text
    assert "overlay.refused" in text          # the refusal is the model's sentence
    assert "run_id: runId" in text or "run_id" in text


def test_the_diary_compare_card_draws_what_the_model_says():
    """Two designs side by side: the model's row, badge, delta and better side."""
    text = (UI / "diary.js").read_text(encoding="utf-8")
    assert "/api/diary/compare" in text
    assert "Designs side by side" in text
    assert "compare.reason" in text            # a refusal is the model's sentence
    assert "better_text" in text and "row.badge" in text
    assert "delta" in text


def test_the_bench_reads_the_model_and_guards_its_requests():
    text = (UI / "bench.js").read_text(encoding="utf-8")
    assert "view.bench" in text and "/api/preview" in text
    assert "can_save_variant" in text
    assert "seq <= state.drawn" in text


def test_the_scene_reloads_per_run():
    html = (ROOT / "hornflow" / "viz" / "viewer" / "index.html").read_text(
        encoding="utf-8")
    assert "HornflowScene" in html and "reload: function" in html
    assert 'id="stale"' in html
    app = (UI / "app.js").read_text(encoding="utf-8")
    assert "syncScene" in app and "staleChip" in app


def test_the_stylesheet_has_the_chart_classes():
    css = (UI / "app.css").read_text(encoding="utf-8")
    for name in (".tile", ".chart", ".chart-hline", ".chart-band", ".tile-value",
                 ".table-box"):
        assert name in css, name


def test_the_new_scripts_parse():
    """A missing brace is a page that never boots; `node --check` catches it.

    Skipped where Node is not installed: it is not a project dependency, and the
    Chrome DOM tests in CI are the real gate.  This cheap check runs wherever a
    Node happens to be on PATH, which is where it caught one.
    """
    node = shutil.which("node") or shutil.which("nodejs")
    if not node:
        pytest.skip("no node on PATH")
    for path in NEW_SCRIPTS + [UI / "app.js"]:
        res = subprocess.run([node, "--check", str(path)],
                             capture_output=True, text=True)
        assert res.returncode == 0, f"{path.name}: {res.stderr}"
