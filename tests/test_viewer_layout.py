"""The Viewer against mockup 06b, and the numbers its panel prints (HORN-221).

Run:  python3 -m pytest tests/test_viewer_layout.py -q
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import layout_support as L                                                # noqa: E402
from dom_support import clicks as _clicks, dom as _dom, render as _render, \
    shared_page, skip_unless_available as _skip_without_browser               # noqa: E402

from hornflow import config                                               # noqa: E402
from hornflow.app import view as V                                        # noqa: E402
from hornflow.architecture.front_loaded import build_master                # noqa: E402
from hornflow.manufacturing import skeleton                               # noqa: E402
from hornflow.manufacturing.portable import report                        # noqa: E402

PARAMS = ROOT / "params" / "horn_jbl_1200b.yaml"
FIXTURE = ROOT / "tests" / "fixtures" / "app_view" / "jbl_state_trimmed.json"
MOCKUP = "06b-viewer-skeleton-3d.html"
WIDTHS = (1280, 1440, 1920)
_CACHE: dict = {}

_PROBE = """(function () {
  var rows = {};
  Array.prototype.forEach.call(document.querySelectorAll('[data-viewer-row]'),
    function (node) { rows[node.getAttribute('data-viewer-row')] = node.textContent; });
  return { selected: (document.querySelector('[data-selected]') || {}).textContent || '',
           rows: rows,
           pressed: document.querySelectorAll('.viewer-toolbar [aria-pressed="true"]').length };
}())"""


def build_view() -> dict:
    if "view" not in _CACHE:
        params = config.load(PARAMS)
        _design, master = build_master(params, "folded_horn")
        state = json.loads(FIXTURE.read_text(encoding="utf-8"))
        state["portable"] = report.portable_block(params, master)
        state["portable"]["skeleton"] = skeleton.block(params)
        _CACHE["view"] = V.build_view(state)
    return _CACHE["view"]


@pytest.mark.parametrize("width", WIDTHS)
def test_viewer_matches_06b(width):
    """The toolbar, the canvas and the selected section's panel at three widths."""
    mock = L.mockup_outline(MOCKUP, width)
    app = L.outline(L.page_url(shared_page(), "viewer"), width, view=build_view(),
                    settle_ms=1200)

    L.assert_layout_matches(mock, app, width)


def test_exactly_one_view_button_is_pressed_at_a_time():
    """The toolbar is one state, not three buttons that each think they are on."""
    _skip_without_browser()
    page = _render(build_view())

    values, errors = _clicks(page, "viewer",
                             [('[data-camera="top"]', _PROBE),
                              ('[data-camera="side"]', _PROBE),
                              ('[data-camera="orbit"]', _PROBE)],
                             width=1440, height=900)

    assert [value["pressed"] for value in values] == [1, 1, 1], values
    assert errors == [], errors


def test_clicking_a_section_shows_its_row_numbers():
    """A selection is a section of the run, not a card of the panel."""
    _skip_without_browser()
    view = build_view()
    page = _render(view)
    wanted = view["viewer"]["skeleton"]["sections"][1]

    values, errors = _clicks(page, "viewer",
                             [('[data-section-pick="%s"]' % wanted["id"], _PROBE)],
                             width=1440, height=900)

    shown = values[0]
    assert wanted["label"] in shown["selected"], shown["selected"]
    assert f'{wanted["x0_m"]:.2f} to {wanted["x1_m"]:.2f} m' in shown["rows"]["Along the horn"]
    assert errors == [], errors


def test_the_viewer_and_build_show_one_mass_and_one_outside_size():
    """Two tabs, one design: the numbers cannot disagree (plan review focus 3)."""
    view = build_view()
    summary = view["viewer"]["skeleton"]["summary"]
    block = view["tables"]["skeleton"]

    assert summary["mass_kg"] == block["mass_kg"]["total"]
    assert summary["outside_mm"][0] == block["side"]["length_mm"]
    assert summary["outside_mm"][1] == block["side"]["mouth"]["width_mm"]
    dom = _dom(_render(view), tab="viewer", width=1440)
    assert "the same numbers Build shows" in dom


def test_a_run_with_no_skeleton_block_says_so_and_keeps_its_canvas():
    view = json.loads(json.dumps(build_view(), default=str))
    view["viewer"].pop("skeleton", None)

    dom = _dom(_render(view), tab="viewer", width=1440)

    assert 'data-viewer="no-skeleton"' in dom
    assert "no skeleton horn block" in dom
    assert 'id="view"' in dom
