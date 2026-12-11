"""One Playwright browser per test module, a fresh page per test (T13a).

The rendered-DOM tests used to launch ``google-chrome --dump-dom`` once per
assertion: ``tests/test_workflow_ui.py`` alone took 195 s for 75 tests, which is
more than the 300 s ``tools/task ship`` allows, so UI tasks had to be pushed by
hand.  A real browser, driven by Playwright, keeps one browser process for the
whole module and gives each test its own context and page.

This module is the one place those tests read: it is a support module, not a test
module, so no test module imports another test module and a shard cannot take one
without the other.  A test asks for a page with :func:`render` and then for its
DOM with :func:`dom`; a page that is not this module's own (a live server, or the
two run-switching pages chrome still draws) is read with :func:`dump`.

``tests/conftest.py`` owns the two autouse fixtures that wire the browser up, so a
test declares no fixture of its own.
"""

from __future__ import annotations

import contextvars
import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import quote

MISSING = ("the rendered-DOM tests need playwright's chromium: run "
           "`python -m playwright install chromium`")
CHROME_MISSING = ("the two run-switching tests need chrome: install google-chrome "
                  "or chromium")
FIXED_NOW = "2026-10-03T00:00:00+00:00"
EXAMPLE = Path(__file__).resolve().parents[1] / "params" / "horn_jbl_1200b.yaml"

_CURRENT: contextvars.ContextVar = contextvars.ContextVar("hornflow_dom_page")
_BROWSERS: dict = {}
_LAUNCHERS: dict = {}


# One page file per distinct view: building the fold again for every test was half
# of the 195 s this harness used to take, and the browser reads one page per module.
_PAGE: list = []
_BUILT: dict = {}
_WORKDIR = Path(tempfile.mkdtemp(prefix="horn-wfui-"))


class PageRef:
    """One module page plus the view (and script) this test wants on it.

    The page is written once; a test's view reaches the running app through
    ``window.HORNFLOW_VIEW`` and ``HornflowApplyView`` in a page of its own
    (T13a), which is why no test writes a viewer folder any more.
    """

    __slots__ = ("path", "view", "script", "at_end", "legacy")

    def __init__(self, path: Path, view=None, script: str | None = None,
                 at_end: bool = False, legacy: bool = False) -> None:
        self.path, self.view, self.script = path, view, script
        self.at_end, self.legacy = at_end, legacy

    def __str__(self) -> str:
        return str(self.path)

    def __fspath__(self) -> str:
        return str(self.path)


def candidate():
    """The folded candidate the module page shows, built once."""
    if "cand" not in _BUILT:
        from hornflow import config, fold
        from hornflow.architecture.front_loaded import build_master

        params = config.load(EXAMPLE)
        _, master = build_master(params, "folded_horn")
        _BUILT["cand"] = fold.StraightFold().generate(master, {"wall_mm": 18.0})[0]
    return _BUILT["cand"]


def shared_page() -> Path:
    """The module page every test renders in, written once.

    viewer.html inside a folder called viewer: the scene URL is resolved from the
    page's own path (sceneUrl, index.html).  The view baked in is the first run's;
    a test that renders a view of its own puts that one on the page instead.
    """
    if not _PAGE:
        from hornflow.app import first_run_view
        from hornflow.viz import export as viz_export

        out = viz_export.write_viewer(candidate(), _WORKDIR / "viewer",
                                      app_view=first_run_view(now=FIXED_NOW),
                                      title="workflow ui test")
        page = Path(out["viewer"])
        # The page embeds the scene as base64, and three.js parses it while the
        # document is still loading.  That parse is most of a render's cost, and on a
        # loaded CI shard it pushed DOMContentLoaded past the navigation timeout
        # (2026-12-04, the Bench tab, twice).  These tests read the DOM, not the
        # mesh, so the embedded copy is emptied here and the page's own fallback
        # (fetch the run's scene.glb, refused on file://) takes over.
        text = page.read_text(encoding="utf-8")
        start = text.find('<script id="glb"')
        end = text.find("</script>", start)
        if start >= 0 and end > start:
            text = (text[:start]
                    + '<script id="glb" type="application/octet-stream"></script>'
                    + text[end + len("</script>"):])
            page.write_text(text, encoding="utf-8")
        _PAGE.append(page)
    return _PAGE[0]


def render(view) -> PageRef:
    """The module page, with this test's view applied in the browser."""
    return PageRef(shared_page(), view=view)


def render_with(view, script, at_end=False, legacy=False) -> PageRef:
    """The module page plus this test's view and its probe script.

    ``at_end`` scripts run after the page loaded, the way an end-of-body script
    did; the others run before app.js, so a test can stub its calls.  ``legacy``
    asks for a page of its own under chrome: two tests switch runs mid-page, which
    the shared page cannot show (T13a).
    """
    return PageRef(shared_page(), view=view, script=script, at_end=at_end,
                   legacy=legacy)


def register_module(name: str, launcher) -> None:
    """Hand a module its browser factory; the browser itself starts on first use."""
    _LAUNCHERS[name] = launcher


def unregister_module(name: str) -> None:
    _LAUNCHERS.pop(name, None)
    browser = _BROWSERS.pop(name, None)
    if browser is not None:
        try:
            browser.close()
        except Exception:                      # a broken browser is not a test failure
            pass


def legacy_page(ref) -> Path:
    """A viewer folder of its own, the test's view baked and its script inside."""
    from hornflow.viz import export as viz_export

    key = hashlib.sha1(json.dumps([ref.view, ref.script, ref.at_end],
                                  sort_keys=True, default=str).encode()).hexdigest()[:16]
    page = _WORKDIR / "legacy" / key / "viewer" / "viewer.html"
    if page.exists():
        return page
    out = viz_export.write_viewer(candidate(), page.parent, app_view=ref.view,
                                  title="workflow ui test")
    if ref.script:
        text = page.read_text(encoding="utf-8")
        marker = "</body>" if ref.at_end else "<script src=\"ui/app.js\"></script>"
        run = "<script>" + chr(10) + ref.script + chr(10) + "</script>" + chr(10)
        page.write_text(text.replace(marker, run + marker, 1), encoding="utf-8")
    return Path(out["viewer"])


def page_url(ref, tab: str = "workflow") -> str:
    """The file URL a page reference is read at, on the tab the test asks for."""
    return "file://" + quote(str(ref)) + "?tab=" + tab


def dom(ref, tab: str = "workflow", budget: int = 4000,
        width: int | None = None, height: int | None = None) -> str:
    """The DOM of the page this test rendered, read on the tab it asks for.

    ``budget`` above the default says the page has longer to settle; see
    :func:`dump`.
    """
    if getattr(ref, "legacy", False):
        return _chrome_dom(page_url(legacy_page(ref), tab), budget)
    return dump(page_url(ref, tab), budget=budget, width=width, height=height,
                page_ref=ref)


def _chrome_dom(url, budget=4000, width=None) -> str:
    """chrome --dump-dom, kept for the two run-switching tests (T13a)."""
    import pytest

    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    if chrome is None:
        pytest.skip(CHROME_MISSING)
    args = [chrome, "--headless=new", "--disable-gpu", "--no-sandbox",
            "--virtual-time-budget=%d" % budget]
    if width:
        args.append("--window-size=%d,2000" % width)
    args += ["--dump-dom", url]
    res = subprocess.run(args, capture_output=True, text=True, timeout=240)
    return res.stdout


def clicks(ref, tab: str = "workflow", steps=(), width: int | None = None,
           height: int | None = None, budget: int = 8000):
    """Load the page, click each selector in turn, and read what the page shows.

    ``ref`` is a page reference, or a URL (a live server's page, which already
    carries its own view).  ``steps`` is a list of ``(selector, script)`` pairs with
    an optional third item, a JS expression the click has to make true before the
    probe runs (a fetch the click starts, for instance).  The selector is clicked in
    the real page, then ``script`` runs and returns what the page shows.  Nothing is
    stubbed, so a handler that throws is caught here.  Returns the probe values in
    order and the console errors the page raised after it loaded.

    The errors are read from the moment the page has settled: a file page logs its
    own refused scene fetch while loading, and that is not what a click did.
    """
    page = _page()
    if isinstance(ref, str):
        url = ref
    else:
        _prepare(page, ref)
        url = page_url(ref, tab)
    errors: list = []
    page.on("console", lambda message: errors.append(message.text)
            if message.type == "error" else None)
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    if width:
        page.set_viewport_size({"width": int(width), "height": int(height or 2000)})
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    try:
        page.wait_for_function("document.readyState === 'complete'", timeout=1500)
    except Exception:                              # noqa: BLE001 - a slow page is not a failure
        pass
    page.wait_for_timeout(900 if budget > 4000 else 250)
    errors.clear()
    values = []
    for step in steps:
        selector, script = step[0], step[1]
        wait_for = step[2] if len(step) > 2 else None
        page.click(selector)
        if wait_for:
            page.wait_for_function(wait_for, timeout=15000)
        # the click's own render is the next frame's work, not the click's
        page.wait_for_timeout(250)
        values.append(page.evaluate(script))
    return values, errors


def hold(holder: dict):
    """Make ``holder`` the current test's page holder; returns the reset token."""
    return _CURRENT.set(holder)


def release(token) -> None:
    _CURRENT.reset(token)


def _page():
    holder = _CURRENT.get()
    page = holder.get("page")
    if page is not None:
        return page
    launcher = _LAUNCHERS.get(holder["module"])
    if launcher is None:
        raise RuntimeError(f"no browser registered for {holder['module']}")
    browser = _BROWSERS.get(holder["module"])
    if browser is None:
        browser = launcher()
        _BROWSERS[holder["module"]] = browser
    context = browser.new_context()
    holder["context"] = context
    page = context.new_page()
    holder["page"] = page
    return page


def skip_unless_available() -> None:
    """Skip the test when the browser is not installed, instead of erroring."""
    import pytest

    try:
        _page()
    except Exception as exc:                   # noqa: BLE001 - any launch failure skips
        pytest.skip(f"{MISSING} ({exc.__class__.__name__})")


_APPLY = """(function () {
  // The view must be the one app.js reads at parse time, so the page renders the
  // test's run from its first frame (T13a): app.js asks getElementById('app_view').
  var text = JSON.stringify(window.HORNFLOW_VIEW);
  var real = document.getElementById.bind(document);
  document.getElementById = function (id) {
    if (id === 'app_view') { return { textContent: text }; }
    return real(id);
  };
}());"""


def _prepare(page, page_ref) -> None:
    """Give this page the test's view and, before app.js, its script.

    One rendered page serves the whole module (T13a): the view arrives as
    ``window.HORNFLOW_VIEW`` and the app applies it through ``HornflowApplyView``,
    which is the entry point the run-change tests already drive.
    """
    view = getattr(page_ref, "view", None)
    script = getattr(page_ref, "script", None)
    if view is not None:
        page.add_init_script("window.HORNFLOW_VIEW = %s;"
                             % json.dumps(view, default=str))
        page.add_init_script(_APPLY)
    if script and not getattr(page_ref, "at_end", False):
        page.add_init_script(script)


def dump(url: str, budget: int = 4000, width: int | None = None,
         height: int | None = None, page_ref=None, script: str | None = None,
         after: str | None = None, wait_for: str | None = None) -> str:
    """The page's DOM after it loaded, from a page this test owns.

    ``budget`` used to be chrome's virtual-time allowance.  A probe script that
    waits for timers passes a budget above the default, and that is what says how
    long the page is given to run those timers here.

    ``script`` runs before the page's own scripts, the way an initialization
    script does; ``after`` runs once the page has settled, for a probe that acts
    on the page and writes what it saw back into the DOM.  ``wait_for`` is a
    JavaScript expression the page must make true first, for a probe that reads
    something the page builds after its own load (the 3-D scene, HORN-221): the
    read is retried by the browser, not by a sleep here.
    """
    page = _page()
    if page_ref is not None:
        _prepare(page, page_ref)
    if script:
        page.add_init_script(script)
    if width:
        # The window's width and height are the state a layout test reads; 2000 px is
        # the tall default a DOM dump has always used, and a test that cares about a
        # real window height (the Viewer at 900 px, HORN-188) passes its own.
        page.set_viewport_size({"width": int(width), "height": int(height or 2000)})
    # domcontentloaded, not load: a page whose scene fetch is refused on file://
    # never finishes loading, and the DOM is what these tests read anyway.  The
    # ceiling is generous on purpose: the page is a local file and answers in well
    # under a second, so the wait is only reached by a machine that is swapping.  A
    # CI shard that parses the embedded GLB on four browsers at once did reach 30 s
    # twice on the Bench tab (2026-12-04), and a slow answer is worth more than a
    # red check that only says "Page.goto".
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    if wait_for:
        try:
            page.wait_for_function(wait_for, timeout=20000)
        except Exception:                          # noqa: BLE001 - the read says why
            pass
    # Let the page settle.  A probe script or a preview fetch finishes after the
    # document is ready, and chrome's virtual time used to advance those timers for
    # us; a real page needs the wall clock.  ``budget`` above the default is how a
    # probe says it needs longer.
    floor = 900 if budget > 4000 else 250
    try:
        # A probe that waits for the load event never runs if the page cannot
        # finish loading; give it a moment, then read the DOM as it stands.
        page.wait_for_function("document.readyState === 'complete'", timeout=1500)
    except Exception:                              # noqa: BLE001 - a slow page is not a failure
        pass
    end_script = getattr(page_ref, "script", None)
    if end_script and getattr(page_ref, "at_end", False):
        page.evaluate(end_script)
    page.wait_for_timeout(floor)
    if after:
        page.evaluate(after)
        # a probe that clicks a tab asks the page to render one, and the render is
        # the next frame's work, not the click's.
        page.wait_for_timeout(250)
    return page.content()
