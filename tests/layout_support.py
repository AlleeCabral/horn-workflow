"""Compare a screen's cards with its mockup, in the same browser (HORN-240, Task 3).

A value test proves the numbers on a screen; it cannot see that a card sits in the
wrong column, in the wrong order or a third of the width it should be.  This module
reads both pages in chromium and compares the cards themselves.

:func:`outline` returns one :class:`Box` per visible ``h2`` and ``h3``: the heading's
key and the box of the card it sits in, in pixels.  :func:`assert_layout_matches`
compares a mockup's outline with the app's: every mockup card exists, in the same
reading order, in the same column, with its x and width within a tolerance of the
mockup's.

The key is the heading's text lowercased up to its first digit or colon, so
"Playing: on the ground, 1.50 m" is ``playing`` and "Seal at 24 V rms" is
``seal at``.  A card is the nearest ancestor that draws a border or a background
its parent does not: the mockups' ``.card`` sections and their two asides both are
cards, which is why the same rule can read a mockup and the app.
"""

from __future__ import annotations

import contextlib
import contextvars
from pathlib import Path
from typing import NamedTuple

MISSING = ("the layout tests need playwright's chromium: run "
           "`python -m playwright install chromium`")
COLUMN_SPLIT = 0.70        # a card's centre left of this fraction of the width is left
TOLERANCE = 0.06           # x and width may differ from the mockup's by this much width
SETTLE_MS = 700            # a page's own render is one frame; the 3-D scene is not


class Box(NamedTuple):
    """One heading's key and the card it sits in, in pixels."""

    key: str
    x: float
    y: float
    w: float
    h: float


_PLAYWRIGHT = []
_BROWSERS: dict = {}
_LAUNCHERS: dict = {}
_CURRENT = contextvars.ContextVar("hornflow_layout_module", default=None)

# Every visible heading, its key, and the box of the card around it.  The card is the
# nearest ancestor with a border of its own, or a background its parent does not share.
# ``root`` narrows the read to one element of a mockup (a page's ``main``, so its
# builder notes are not cards of the screen).
_SCRIPT = r"""
([width, rootSelector]) => {
  const out = [];
  const transparent = (value) => !value || value === 'rgba(0, 0, 0, 0)'
                                   || value === 'transparent';
  function cardOf(node) {
    let el = node.parentElement;
    while (el && el !== document.body && el !== document.documentElement) {
      const style = getComputedStyle(el);
      const parent = el.parentElement ? getComputedStyle(el.parentElement) : null;
      const border = ['Top', 'Right', 'Bottom', 'Left'].some(function (side) {
        return (parseFloat(style['border' + side + 'Width']) || 0) > 0
               && style['border' + side + 'Style'] !== 'none';
      });
      const bg = style.backgroundColor;
      const differs = !transparent(bg) && (!parent || bg !== parent.backgroundColor);
      if (border || differs) { return el; }
      el = el.parentElement;
    }
    return null;
  }
  // The screen is the tab that is showing: a strip above the tabs (the app's own
  // summary line) is not a card of the screen being compared (HORN-221).
  const scope = rootSelector ? document.querySelector(rootSelector)
                             : (document.querySelector('.pane:not(.inactive)')
                                || document.body);
  if (!scope) { return out; }
  Array.prototype.forEach.call(scope.querySelectorAll('h2, h3'), function (head) {
    const own = head.getBoundingClientRect();
    if (own.width <= 0 || own.height <= 0) { return; }
    // A tab that is not showing is still laid out: its headings would read as cards
    // of the screen being compared (an inactive pane is visibility:hidden).
    const pane = head.closest('.pane');
    if (pane && pane.classList.contains('inactive')) { return; }
    if (getComputedStyle(head).visibility === 'hidden') { return; }
    const card = cardOf(head);
    const box = (card || head).getBoundingClientRect();
    const text = (head.textContent || '').trim().toLowerCase();
    out.push({key: text.split(/[0-9:]/)[0].trim(),
              x: box.left + window.scrollX, y: box.top + window.scrollY,
              w: box.width, h: box.height});
  });
  return out;
}
"""



def register_module(name: str, launcher) -> None:
    """Hand a test module its browser factory; the browser starts on first use."""
    _LAUNCHERS[name] = launcher


def unregister_module(name: str) -> None:
    """Forget a module's browser, closing it if this run started one."""
    _LAUNCHERS.pop(name, None)
    browser_ = _BROWSERS.pop(name, None)
    if browser_ is not None:
        with contextlib.suppress(Exception):        # a broken browser is not a failure
            browser_.close()


def hold(name: str):
    """Make ``name`` this test's module; returns the token that puts it back."""
    return _CURRENT.set(name)


def release(token) -> None:
    _CURRENT.reset(token)


def browser():
    """The chromium the tests registered, or one this module launches itself."""
    import pytest

    name = _CURRENT.get()
    if name in _BROWSERS:
        return _BROWSERS[name]
    launcher = _LAUNCHERS.get(name)
    if launcher is not None:
        _BROWSERS[name] = launcher()
        return _BROWSERS[name]
    # No module registered one: a page this module reads on its own, such as a mockup.
    try:
        from playwright.sync_api import sync_playwright

        if not _PLAYWRIGHT:
            _PLAYWRIGHT.append(sync_playwright().start())
        _BROWSERS[name or ""] = _PLAYWRIGHT[0].chromium.launch()
        return _BROWSERS[name or ""]
    except Exception as exc:                        # noqa: BLE001 - any failure skips
        pytest.skip(f"{MISSING} ({exc.__class__.__name__})")


def close_browser() -> None:
    """Close every browser this module launched, if it launched any."""
    while _BROWSERS:
        with contextlib.suppress(Exception):
            _BROWSERS.popitem()[1].close()
    while _PLAYWRIGHT:
        with contextlib.suppress(Exception):
            _PLAYWRIGHT.pop().stop()


def page_url(path, tab: str | None = None) -> str:
    """A local file as a ``file://`` URL, with the tab a page asks for."""
    from urllib.parse import quote

    url = "file://" + quote(str(Path(path).resolve()))
    if tab:
        url += ("&" if "?" in url else "?") + "tab=" + quote(tab)
    return url


def outline(url: str, width: int, height: int = 900, *, view=None,
            wait_for: str | None = None, settle_ms: int = SETTLE_MS,
            root: str | None = None, after: str | None = None) -> list:
    """Every visible ``h2`` and ``h3`` and the box of the card it sits in.

    ``view`` is applied the way the rendered-DOM tests apply one: as
    ``window.HORNFLOW_VIEW`` plus the small shim ``app.js`` reads it through, so the
    page draws the test's own run and not the fixture's.

    ``root`` reads only that element (a mockup's ``main``).  ``after`` runs once the
    page has settled, for a screen a reader has to act on first (two runs picked);
    ``wait_for`` is then retried, because the action's own render is the next frame's
    work.
    """
    from dom_support import _APPLY

    context = browser().new_context(viewport={"width": int(width), "height": int(height)})
    try:
        if view is not None:
            import json

            context.add_init_script("window.HORNFLOW_VIEW = %s;"
                                    % json.dumps(view, default=str))
            context.add_init_script(_APPLY)
        page = context.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
        if wait_for and after is None:
            with contextlib.suppress(Exception):     # the read says what it saw
                page.wait_for_function(wait_for, timeout=15000)
        page.wait_for_timeout(settle_ms)
        if after:
            page.evaluate(after)
            page.wait_for_timeout(250)
            if wait_for:
                with contextlib.suppress(Exception):
                    page.wait_for_function(wait_for, timeout=15000)
        rows = page.evaluate(_SCRIPT, [int(width), root])
    finally:
        context.close()
    return [Box(row["key"], float(row["x"]), float(row["y"]), float(row["w"]),
                float(row["h"])) for row in rows]


def mockup_outline(name: str, width: int, height: int = 900, *,
                   root: str | None = None) -> list:
    """A mockup under ``docs/ui/mockups/`` read at ``width``."""
    root_path = Path(__file__).resolve().parents[1] / "docs" / "ui" / "mockups"
    return outline(page_url(root_path / name), width, height, root=root)



def reading_order(boxes, width: int | None = None) -> list:
    """The keys of ``boxes`` as a reader meets them: a column at a time, top to bottom.

    A two column screen is read one column at a time, and the aside of a mockup starts
    above the first card of the main column, so a plain top to bottom sort would read
    the right column first.  ``width`` says where the column split is (0.70 of it);
    without it the boxes' own x values still order the columns left first.
    """
    split = COLUMN_SPLIT * width if width else None

    def key(box):
        left = 0 if split is None or (box.x + box.w / 2.0) < split else 1
        return (left, round(box.y), round(box.x))

    return [box.key for box in sorted(boxes, key=key)]


def _is_subsequence(short: list, long: list) -> bool:
    remaining = list(long)
    for key in short:
        if key not in remaining:
            return False
        remaining = remaining[remaining.index(key) + 1:]
    return True


def assert_layout_matches(mock, app, width: int, tol: float = TOLERANCE) -> None:
    """The app's cards are the mockup's: same keys, order, column, x and width.

    Extra app cards are allowed below the last mockup card, because the app may hold a
    card the mockup drew elsewhere; nothing may sit above it and nothing may be missing.
    The message names the key and the numbers, so a reader can see the drift.
    """
    mock, app = list(mock), list(app)
    if not mock:
        raise AssertionError(f"the mockup has no h2 or h3 at {width} px: nothing to compare")
    if not app:
        raise AssertionError(f"the app has no h2 or h3 at {width} px: no card to compare")

    limit = tol * float(width)
    problems = []
    app_keys = [box.key for box in app]
    for box in mock:
        if box.key not in app_keys:
            problems.append(f"{box.key}: the app has no card with this heading "
                            f"(mockup card at x {box.x:.0f}, y {box.y:.0f}, "
                            f"w {box.w:.0f})")

    mock_order, app_order = (reading_order(mock, width), reading_order(app, width))
    if not _is_subsequence(mock_order, app_order):
        problems.append("reading order: the mockup reads " + ", ".join(mock_order)
                        + "; the app reads " + ", ".join(app_order))

    for mock_box in mock:
        found = [box for box in app if box.key == mock_box.key]
        if not found:
            continue
        app_box = found[0]
        mock_left = (mock_box.x + mock_box.w / 2.0) < COLUMN_SPLIT * width
        app_left = (app_box.x + app_box.w / 2.0) < COLUMN_SPLIT * width
        if mock_left != app_left:
            problems.append(
                f"{mock_box.key}: the mockup puts it in the "
                f"{'left' if mock_left else 'right'} column, the app in the "
                f"{'left' if app_left else 'right'} (centres "
                f"{mock_box.x + mock_box.w / 2.0:.0f} and "
                f"{app_box.x + app_box.w / 2.0:.0f} px at {width} px wide)")
        if abs(app_box.x - mock_box.x) > limit:
            problems.append(f"{mock_box.key}: x {app_box.x:.0f} px, mockup "
                            f"{mock_box.x:.0f} px (allowed {limit:.0f})")
        if abs(app_box.w - mock_box.w) > limit:
            problems.append(f"{mock_box.key}: width {app_box.w:.0f} px, mockup "
                            f"{mock_box.w:.0f} px (allowed {limit:.0f})")

    last_mock = max(box.y for box in mock)
    mock_keys = {box.key for box in mock}
    for app_box in app:
        if app_box.key in mock_keys:
            continue
        if app_box.y < last_mock:
            problems.append(f"{app_box.key}: an extra card above the last mockup card "
                            f"(y {app_box.y:.0f}, the last mockup card at {last_mock:.0f})")

    if problems:
        raise AssertionError(f"the layout differs from the mockup at {width} px:\n  "
                             + "\n  ".join(problems))
