"""The app shell (Phase UI T1, HORN-182).

One shell for every tab: a top bar with the wordmark, a real tablist and the run
picker at the top right; a main area with cards; components declared once in
`app.css`.  The mockups in `docs/ui/mockups/` are the target, in this order:
Bench, Viewer, Workflow, Diary, Build, Sound.

What is checked here:

1. the tablist: six tabs in the mockup order, `role="tab"`, `aria-selected`,
   `aria-controls` and one tabpanel per tab;
2. the run picker: a labelled select at the top right that opens on the run on
   screen (the newest run when the host is started without `--run-dir`);
3. the move: the Results tab is gone and its regions live on Build, Diary and
   Bench;
4. no inline style attribute, in the shell or in the markup the scripts build;
5. no sideways scroll at 1280 on every tab, read from the live layout;
6. no internal name in the rendered text of the tabs this task owns.  The
   Workflow tab's plain-words pass is T7 (HORN-188) and is not checked here.

Run:  python3 -m pytest tests/test_ui_shell.py -q
"""

from __future__ import annotations

import json
import re
import sys
from html import unescape
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from hornflow.app import view as V                                          # noqa: E402
from hornflow.app.view import internal_names as _internal_names             # noqa: E402
from dom_support import (dom as _dom, dump as _dump, render as _render,     # noqa: E402
                         render_with as _render_with,
                         skip_unless_available as _skip_without_browser)

UI = ROOT / "hornflow" / "viz" / "viewer" / "ui"
SHELL = ROOT / "hornflow" / "viz" / "viewer" / "index.html"
FIXED_NOW = "2026-10-03T00:00:00+00:00"

# The mockup order (01-bench, 02-viewer, workflow, 04-diary, 05b-build,
# 03-sound-at-event) and the label each tab carries.
TABS = ("Bench", "Viewer", "Workflow", "Diary", "Build", "Sound")
PANE = {label: label.lower() for label in TABS}

# The tabs this task owns.  Workflow joined them in T7 (HORN-188).
OWNED = ("bench", "viewer", "diary", "build", "sound", "workflow")


# ---------------------------------------------------------------------------
#  static contract
# ---------------------------------------------------------------------------
def test_the_tablist_is_the_six_tabs_in_the_mockup_order():
    html = SHELL.read_text(encoding="utf-8")
    nav = re.search(r'<nav id="tabs"[^>]*>(.*?)</nav>', html, re.S)
    assert nav is not None, "the shell has no tablist"
    assert 'role="tablist"' in nav.group(0)
    found = re.findall(r'<button[^>]*data-pane="([a-z]+)"[^>]*>\s*([A-Za-z]+)\s*'
                       r'</button>', nav.group(1))
    assert [label for _, label in found] == list(TABS)
    assert [pane for pane, _ in found] == [PANE[label] for label in TABS]


def test_every_tab_is_a_tab_and_owns_one_tabpanel():
    html = SHELL.read_text(encoding="utf-8")
    for label in TABS:
        pane = PANE[label]
        button = re.search(r'<button[^>]*data-pane="%s"[^>]*>' % pane, html)
        assert button, label
        tag = button.group(0)
        assert 'role="tab"' in tag, label
        assert 'aria-controls="pane-%s"' % pane in tag, label
        assert re.search(r'aria-selected="(true|false)"', tag), label
        section = re.search(r'<section[^>]*id="pane-%s"[^>]*>' % pane, html)
        assert section, label
        assert 'role="tabpanel"' in section.group(0), label
        assert 'aria-labelledby="tab-%s"' % pane in section.group(0), label


def test_exactly_one_tab_is_selected_and_holds_the_tab_stop():
    html = SHELL.read_text(encoding="utf-8")
    nav = re.search(r'<nav id="tabs"[^>]*>(.*?)</nav>', html, re.S).group(1)
    buttons = re.findall(r"<button[^>]*>", nav)
    assert sum('aria-selected="true"' in b for b in buttons) == 1
    assert sum('tabindex="0"' in b for b in buttons) == 1
    assert sum('tabindex="-1"' in b for b in buttons) == len(buttons) - 1


def test_the_tablist_moves_with_the_arrow_keys():
    js = (UI / "app.js").read_text(encoding="utf-8")
    for key in ("ArrowRight", "ArrowLeft", "Home", "End"):
        assert "'%s'" % key in js, key
    assert "aria-selected" in js and "tabindex" in js


def test_the_results_tab_is_gone_and_its_regions_moved():
    html = SHELL.read_text(encoding="utf-8")
    assert 'data-pane="results"' not in html and 'id="pane-results"' not in html
    assert "ui/results.js" not in html and not (UI / "results.js").exists()
    assert "data-portable" in (UI / "build.js").read_text(encoding="utf-8")
    diary = (UI / "diary.js").read_text(encoding="utf-8")
    assert "Architecture comparison" in diary and "Sensitivity" in diary
    bench = (UI / "bench.js").read_text(encoding="utf-8")
    assert "data-import" in bench and "Measured against modelled" in bench
    assert html.index("ui/app.js") < html.index("ui/build.js")
    assert html.index("ui/charts.js") < html.index("ui/build.js")


def test_the_run_picker_is_a_labelled_select_at_the_top_right():
    html = SHELL.read_text(encoding="utf-8")
    header = re.search(r'<header id="header">(.*?)</header>', html, re.S).group(1)
    assert '<label for="run-picker">Run</label>' in header
    assert re.search(r'<select[^>]*id="run-picker"[^>]*>', header)
    assert header.index('id="run-picker"') > header.index('id="tabs"')


def test_the_run_picker_opens_on_the_newest_run_and_moves_the_page():
    js = (UI / "app.js").read_text(encoding="utf-8")
    choices = js.split("function runChoices()")[1].split("function buildRunPicker()")[0]
    # the model lists the runs oldest first; the picker shows the newest first,
    # under the label the run list carries (T1b, HORN-190)
    assert "runs_available" in choices and ".reverse()" in choices
    assert "run.label" in choices and "row.label" in choices
    block = js.split("function buildRunPicker()")[1].split("\n  }")[0]
    assert "run.run_id" in block and ".selected = true" in block
    # a pick is a run change: the host selects it, then the page re-reads the view
    assert "post('/api/run'" in js
    assert "window.HornflowApplyView" in js or "applyView(" in js


def test_the_shell_has_no_inline_style_attribute():
    html = SHELL.read_text(encoding="utf-8")
    assert "style=" not in html
    # A CSS declaration, never a chart series' dash style (that key is data).
    declaration = (r"style\s*:\s*['\"](?:margin|padding|width|height|position|top|"
                   r"left|right|bottom|background|border|color|display|font|grid|"
                   r"flex|min-|max-)")
    for path in sorted(UI.glob("*.js")):
        text = path.read_text(encoding="utf-8")
        assert not re.search(declaration, text), path.name
        assert "innerHTML" not in text, path.name
    css = (UI / "app.css").read_text(encoding="utf-8")
    outside = css.split(":root {", 1)[1].split("}", 1)[1]
    assert not re.search(r"#(?:[0-9a-fA-F]{6})\b", outside)


def test_the_main_area_has_a_left_edge_that_is_not_clipped():
    css = (UI / "app.css").read_text(encoding="utf-8")
    assert "--shell-pad" in css
    assert ".pane { padding: var(--shell-pad);" in css
    assert "overflow: hidden" in css.split("#panes {", 1)[1].split("}", 1)[0]


def test_the_components_are_declared_once_in_the_stylesheet():
    """Each component opens one rule of its own; a selector that ends with its name
    (`a.btn-secondary`, beside a button) is not a second declaration (HORN-246)."""
    css = (UI / "app.css").read_text(encoding="utf-8")
    for selector in (".card", ".card-head", "table.data", "table.data .num",
                     ".badge", ".seg", ".btn-primary", ".btn-secondary", "dialog"):
        found = re.findall(r"(?:^|[,\n])\s*" + re.escape(selector) + r"\s*\{", css, re.M)
        assert len(found) == 1, (selector, len(found))


# ---------------------------------------------------------------------------
#  the rendered page (real browser, no automation library)
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def shell_view(pipeline_run):
    """The session's real run, with two older sibling runs beside it."""
    state = json.loads((pipeline_run / "state.json").read_text(encoding="utf-8"))
    run_id = state["run"]["run_id"]
    older = ["run_20260101T000000+0000_aaaaaa", "run_20260102T000000+0000_bbbbbb"]
    return V.build_view(state, run_dir=pipeline_run, now=FIXED_NOW,
                        runs_available=older + [run_id])


def _page(view, tab, width=1280):
    return _dom(_render(view), tab=tab, budget=8000, width=width)


def test_the_rendered_page_exposes_the_six_tabs_and_one_panel(tmp_path, shell_view):
    _skip_without_browser()
    dom = _page(shell_view, "build")
    for label in TABS:
        assert ">%s<" % label in dom, label
    selected = re.findall(r'<button[^>]*role="tab"[^>]*aria-selected="true"[^>]*>'
                          r"\s*([A-Za-z]+)\s*</button>", dom)
    assert selected == ["Build"], selected
    panels = re.findall(r'<section[^>]*id="pane-([a-z]+)"[^>]*role="tabpanel"'
                        r'[^>]*aria-hidden="(true|false)"', dom)
    # The six tabs of the mockups, and the joint page's own panel, which the joint
    # module adds beside them (HORN-223).
    assert len(panels) == 7, panels
    assert [name for name, hidden in panels if hidden == "false"] == ["build"]


def test_the_run_picker_renders_newest_first_with_the_run_on_screen_selected(
        tmp_path, shell_view):
    _skip_without_browser()
    dom = _page(shell_view, "bench")
    select = re.search(r'<select[^>]*id="run-picker"[^>]*>(.*?)</select>', dom, re.S)
    assert select is not None, "no run picker on the page"
    options = re.findall(r'<option[^>]*value="([^"]+)"([^>]*)>', select.group(1))
    runs = list(shell_view["run"]["runs_available"])
    assert [value for value, _ in options] == list(reversed(runs))
    chosen = [value for value, attrs in options if "selected" in attrs]
    assert chosen == [shell_view["run"]["run_id"]]


_SWEEP_PROBE = """(function () {
  var root = document.documentElement, out = [];
  ['bench', 'viewer', 'workflow', 'diary', 'build', 'sound'].forEach(function (name) {
    window.HornflowTabs.activate(name);
    out.push(name + '=' + root.scrollWidth);
  });
  root.setAttribute('data-scroll-sweep', out.join(';'));
}());"""


def test_no_tab_scrolls_sideways_at_1280(shell_view):
    """Six tabs, one page: each is activated in turn and the layout measured.

    A page per tab cost six renders for the same answer; activating a tab is what
    the reader does, and the width is read straight after it with no animation in
    the way.
    """
    _skip_without_browser()
    dom = _dom(_render_with(shell_view, _SWEEP_PROBE, at_end=True), tab="workflow",
               budget=8000, width=1280)
    found = re.search(r'data-scroll-sweep="([^"]*)"', dom)
    assert found is not None, "the layout sweep did not run"
    measured = dict(part.split("=", 1) for part in found.group(1).split(";") if part)
    assert sorted(measured) == sorted(PANE.values()), measured
    for tab, width in measured.items():
        assert int(width) <= 1280, (tab, width)


# The tab rule (HORN-214): ?tab= in the URL wins over the tab the browser
# stored, and a click on a tab writes both.  A file page has no localStorage
# worth reading, so these two read the served page, which is also the page the
# owner clicks.
_STORE_WORKFLOW = "window.localStorage.setItem('hornflow.tab', 'workflow');"
_CLICK_VIEWER = """(function () {
  document.getElementById('tab-viewer').click();
  var root = document.documentElement;
  root.setAttribute('data-click-url', window.location.search);
  root.setAttribute('data-click-store', window.localStorage.getItem('hornflow.tab') || '');
}());"""


def _actions(project, **kw):
    from conftest import _actions as build

    return build(project, **kw)


def _active_pane(dom: str) -> str:
    panels = re.findall(r'<section[^>]*id="pane-([a-z]+)"[^>]*role="tabpanel"'
                        r'[^>]*aria-hidden="(true|false)"', dom)
    return [name for name, hidden in panels if hidden == "false"][0] \
        if panels else ""


def test_the_url_tab_wins_over_the_stored_tab(project, live_server_factory):
    """The owner's rule: a link to ?tab=bench opens Bench, whatever is stored."""
    _skip_without_browser()
    server = live_server_factory(_actions(project))

    dom = _dump(server.base + "/viewer/viewer.html?tab=bench", budget=8000,
                width=1280, script=_STORE_WORKFLOW)

    selected = re.findall(r'<button[^>]*role="tab"[^>]*aria-selected="true"[^>]*>'
                          r"\s*([A-Za-z]+)\s*</button>", dom)
    assert selected == ["Bench"], selected
    assert _active_pane(dom) == "bench"


def test_clicking_a_tab_writes_the_url_and_the_stored_tab(project, live_server_factory):
    """A click is the one place the two move together, so neither can win later."""
    _skip_without_browser()
    server = live_server_factory(_actions(project))

    dom = _dump(server.base + "/viewer/viewer.html?tab=bench", budget=8000,
                width=1280, after=_CLICK_VIEWER)

    url = re.search(r'data-click-url="([^"]*)"', dom)
    stored = re.search(r'data-click-store="([^"]*)"', dom)
    assert url is not None and stored is not None, "the click probe did not run"
    assert "tab=viewer" in url.group(1), url.group(1)
    assert stored.group(1) == "viewer", stored.group(1)
    assert _active_pane(dom) == "viewer"


# The header states the design the whole app shows (ADR-0019).  The words are the
# model's: the page places view.design.label in the header and build_note on Build.
def test_the_header_states_the_design_and_build_names_the_parts(tmp_path, shell_view):
    _skip_without_browser()
    dom = _page(shell_view, "build")

    label = re.search(r'<div class="design" id="design"[^>]*>([^<]*)</div>', dom)
    assert label is not None, "the header has no design line"
    assert label.group(1).strip() == "Design: straight", label.group(1)
    note = re.search(r'data-design="straight"[^>]*>([^<]*)</p>', dom)
    assert note is not None, "Build does not say which design its parts are"
    assert "Design: straight" in note.group(1), note.group(1)
    # The sentence names the build from the run's own skeleton block (HORN-222).
    assert "Printed throat to 0.29 m" in note.group(1), note.group(1)
    assert "5 plywood sections" in note.group(1), note.group(1)


def test_the_header_shows_a_saved_fold_and_the_day_it_was_saved(tmp_path, shell_view):
    _skip_without_browser()
    view = json.loads(json.dumps(shell_view))
    view["design"] = {
        "kind": "fold", "fold_id": "p1", "name": "your saved path",
        "saved": "10 Dec 2026",
        "label": "Design: your saved path, saved 10 Dec 2026",
        "build_note": ("Design: your saved path, saved 10 Dec 2026. Printed throat "
                       "to 0.29 m, then 5 plywood sections to a 1.599 by 1.000 m "
                       "mouth, on your saved path.")}
    dom = _page(view, "build")

    label = re.search(r'<div class="design" id="design"[^>]*>([^<]*)</div>', dom)
    assert label is not None, "the header has no design line"
    assert label.group(1).strip() == "Design: your saved path, saved 10 Dec 2026"
    assert 'data-design="fold"' in dom
    assert "Printed throat to 0.29 m" in _visible_text(dom)


def _visible_text(dom: str) -> str:
    """The text a reader sees: no tags, no scripts, no attribute values."""
    dom = re.sub(r"<script.*?</script>", " ", dom, flags=re.S)
    dom = re.sub(r"<style.*?</style>", " ", dom, flags=re.S)
    return unescape(re.sub(r"<[^>]+>", " ", dom))


def _section(dom: str, name: str) -> str:
    """One pane, up to its matching close tag (panes nest cards)."""
    at = dom.index('id="pane-%s"' % name)
    start = dom.rindex("<section", 0, at)
    depth, cursor = 0, start
    while True:
        opened = dom.find("<section", cursor + 1)
        closed = dom.find("</section>", cursor + 1)
        if closed < 0:
            return dom[start:]
        if 0 <= opened < closed:
            depth, cursor = depth + 1, opened
        elif depth == 0:
            return dom[start:closed + len("</section>")]
        else:
            depth, cursor = depth - 1, closed


# The list is the point: these words are the model's, not the reader's.  The model
# computes it from the view it just built (`view.internal_names`), so a tab's guard
# sweeps the addresses this run actually carries and no test keeps its own copy
# (HORN-204).
def _names(view) -> list:
    return list(_internal_names(view))


_PLAIN_DOM: dict = {}


@pytest.fixture()
def plain_page(shell_view):
    """The page the six per-tab sweeps share, rendered once.

    The sweeps stay one test per tab so a failure names its own screen, but six
    renders of the same page would cost more than the rest of this module put
    together; every pane is on the page, so one read serves all six.  It is a
    function fixture (the browser holder is one) that caches, not a module fixture:
    asking for a page before the holder exists skips the test instead of running it.
    """
    _skip_without_browser()
    if "dom" not in _PLAIN_DOM:
        _PLAIN_DOM["dom"] = _page(shell_view, "workflow")
    return _PLAIN_DOM["dom"]


def _assert_tab_is_plain(dom, shell_view, tab):
    """One tab of the shared page: its own text carries no model name."""
    names = _names(shell_view)
    assert len(names) > 10, names
    header = re.search(r'<header id="header".*?</header>', dom, re.S).group(0)
    text = _visible_text(header) + " " + _visible_text(_section(dom, tab))
    for word in names:
        assert word not in text, "internal name on the %s tab: %s" % (tab, word)


def test_no_internal_name_on_the_bench_tab(plain_page, shell_view):
    _assert_tab_is_plain(plain_page, shell_view, "bench")


def test_no_internal_name_on_the_viewer_tab(plain_page, shell_view):
    _assert_tab_is_plain(plain_page, shell_view, "viewer")


def test_no_internal_name_on_the_workflow_tab(plain_page, shell_view):
    _assert_tab_is_plain(plain_page, shell_view, "workflow")


def test_no_internal_name_on_the_diary_tab(plain_page, shell_view):
    _assert_tab_is_plain(plain_page, shell_view, "diary")


def test_no_internal_name_on_the_build_tab(plain_page, shell_view):
    _assert_tab_is_plain(plain_page, shell_view, "build")


def test_no_internal_name_on_the_sound_tab(plain_page, shell_view):
    _assert_tab_is_plain(plain_page, shell_view, "sound")
