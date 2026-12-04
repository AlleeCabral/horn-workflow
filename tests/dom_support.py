"""One Playwright browser per test module, a fresh page per test (T13a).

The rendered-DOM tests used to launch ``google-chrome --dump-dom`` once per
assertion: ``tests/test_workflow_ui.py`` alone took 195 s for 75 tests, which is
more than the 300 s ``tools/task ship`` allows, so UI tasks had to be pushed by
hand.  A real browser, driven by Playwright, keeps one browser process for the
whole module and gives each test its own context and page.

``tests/conftest.py`` owns the two autouse fixtures that wire this up; nothing
else has to declare a fixture, so the call sites keep asking for a page's DOM the
way they always did through ``tests/test_workflow_ui.py``'s helpers.
"""

from __future__ import annotations

import contextvars
import json

MISSING = ("the rendered-DOM tests need playwright's chromium: run "
           "`python -m playwright install chromium`")

_CURRENT: contextvars.ContextVar = contextvars.ContextVar("hornflow_dom_page")
_BROWSERS: dict = {}
_LAUNCHERS: dict = {}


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
         page_ref=None) -> str:
    """The page's DOM after it loaded, from a page this test owns.

    ``budget`` used to be chrome's virtual-time allowance.  A probe script that
    waits for timers passes a budget above the default, and that is what says how
    long the page is given to run those timers here.
    """
    page = _page()
    if page_ref is not None:
        _prepare(page, page_ref)
    if width:
        page.set_viewport_size({"width": int(width), "height": 2000})
    # domcontentloaded, not load: a page whose scene fetch is refused on file://
    # never finishes loading, and the DOM is what these tests read anyway.
    page.goto(url, wait_until="domcontentloaded", timeout=15000)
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
    script = getattr(page_ref, "script", None)
    if script and getattr(page_ref, "at_end", False):
        page.evaluate(script)
    page.wait_for_timeout(floor)
    return page.content()
