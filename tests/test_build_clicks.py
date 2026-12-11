"""The Build tab's controls, clicked in a real browser page (HORN-222, round 3).

A control counts only when a click changes the screen.  These tests load the page
the owner loads, click, and read what changed; the console is read too, because a
handler that throws leaves the screen as it was.

Run:  python3 -m pytest tests/test_build_clicks.py -q
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from dom_support import (clicks as _clicks, dom as _dom, render as _render,  # noqa: E402
                         skip_unless_available as _skip_without_browser)
from hornflow import config                                              # noqa: E402
from hornflow.app import view as V                                       # noqa: E402
from hornflow.architecture.front_loaded import build_master               # noqa: E402
from hornflow.manufacturing import skeleton                              # noqa: E402
from hornflow.manufacturing.portable import report                       # noqa: E402

PARAMS = ROOT / "params" / "horn_jbl_1200b.yaml"
FIXTURE = ROOT / "tests" / "fixtures" / "app_view" / "jbl_state_trimmed.json"

# What one click on a cut sheet tab leaves on screen: the pressed tab, the sheet
# the grid is drawn from, the parts it draws, and the sheet's own note.
_SHEET_PROBE = """(function () {
  var on = document.querySelector('[data-sheet-tab][aria-pressed="true"]');
  var grid = document.querySelector('.build-parts-grid[data-sheet]');
  var parts = grid ? Array.prototype.map.call(grid.querySelectorAll('[data-part]'),
    function (node) { return node.getAttribute('data-part'); }) : [];
  return { pressed: on ? on.getAttribute('data-sheet-tab') : null,
           sheet: grid ? grid.getAttribute('data-sheet') : null,
           parts: parts.join('|'),
           note: ((document.querySelector('[data-sheet="note"]') || {}).textContent || '') };
}())"""

# What one click on a mouth size leaves on screen: the pressed size, the selected
# line, and the cells the row marks as chosen.
_SIZE_PROBE = """(function () {
  var seg = document.querySelector('[aria-label="Mouth size"]');
  var pressed = seg ? seg.querySelector('button[aria-pressed="true"]') : null;
  var chosen = document.querySelectorAll('[data-chosen="true"]');
  return { selected: pressed ? pressed.getAttribute('data-area') : null,
           label: ((document.querySelector('[data-chosen-label]') || {}).textContent || ''),
           chosen: chosen.length };
}())"""


def _build_view() -> dict:
    """The Build view of a real run: the skeleton block and the mouth decision."""
    params = config.load(PARAMS)
    _design, master = build_master(params, "folded_horn")
    state = json.loads(FIXTURE.read_text(encoding="utf-8"))
    state["portable"] = report.portable_block(params, master)
    state["portable"]["skeleton"] = skeleton.block(params)
    return V.build_view(state)



def test_the_cut_sheet_tabs_redraw_their_own_parts_in_their_own_parent():
    """A click on a tab changes the pressed tab and the drawings, with no error.

    The handler used to replace the card in the page's main column while the card
    sat in the See group, so the browser threw and the screen stayed as it was.
    """
    _skip_without_browser()
    page = _render(_build_view())

    dom = _dom(page, tab="build", width=1280)
    assert 'data-sheet-tab="tiles"' in dom
    assert "9 printed rings" not in dom

    values, errors = _clicks(page, "build",
                             [('[data-sheet-tab="frames"]', _SHEET_PROBE),
                              ('[data-sheet-tab="printed"]', _SHEET_PROBE)],
                             width=1280)

    frames, printed = values
    for value, key in ((frames, "frames"), (printed, "printed")):
        assert value["pressed"] == key, value
        assert value["sheet"] == key, value
        assert value["parts"], value
        assert value["note"], value
    assert frames["note"] != printed["note"]
    assert frames["parts"] != printed["parts"]
    assert errors == [], errors


def test_the_second_and_third_tab_each_draw_their_own_parts():
    """Frames, then the printed throat, then back to the tiles: three drawings."""
    _skip_without_browser()
    page = _render(_build_view())

    values, errors = _clicks(page, "build",
                             [('[data-sheet-tab="frames"]', _SHEET_PROBE),
                              ('[data-sheet-tab="printed"]', _SHEET_PROBE),
                              ('[data-sheet-tab="tiles"]', _SHEET_PROBE)],
                             width=1280)

    pressed = [value["pressed"] for value in values]
    assert pressed == ["frames", "printed", "tiles"], pressed
    assert len({value["parts"] for value in values}) == 3, values
    assert errors == [], errors


def test_the_mouth_size_buttons_change_the_selected_size_on_the_button_row():
    """A click on a size changes the pressed button and the selected line."""
    _skip_without_browser()
    page = _render(_build_view())

    values, errors = _clicks(page, "build",
                             [('[aria-label="Mouth size"] button[data-area="1.2"]',
                               _SIZE_PROBE),
                              ('[aria-label="Mouth size"] button[data-area="0.9"]',
                               _SIZE_PROBE)],
                             width=1280)

    first, second = values
    assert first["selected"] == "1.2" and first["label"].endswith("1.20 m2"), first
    assert second["selected"] == "0.9" and second["label"].endswith("0.90 m2"), second
    assert first["chosen"] == second["chosen"] > 0
    assert errors == [], errors


def test_the_confirmation_and_the_selected_size_sit_on_the_buttons_row():
    """The line the model prints after the click belongs beside the button."""
    _skip_without_browser()
    page = _render(_build_view())

    dom = _dom(page, tab="build", width=1280)
    row = re.search(r'<div class="mouth-actions">(.*?)</div>', dom, re.S)
    assert row is not None, "the mouth size buttons have no row"
    block = row.group(1)
    assert "data-chosen-label" in block
    assert "Use the selected size" in block
    assert "data-started" in block
