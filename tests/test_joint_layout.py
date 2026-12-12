"""The joint page: drawing 14 B, and the seal every joint needs (HORN-223).

The layout target is mockup 07b (cards, columns, order); the joint it drew is the
retired frame joint A, and the drawing now is part B of 14-joint-lap.png.

Run:  python3 -m pytest tests/test_joint_layout.py -q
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
from dom_support import dom as _dom, render as _render, shared_page        # noqa: E402

from hornflow import config                                               # noqa: E402
from hornflow.app import view as V                                        # noqa: E402
from hornflow.architecture.front_loaded import build_master                # noqa: E402
from hornflow.manufacturing import skeleton                               # noqa: E402
from hornflow.manufacturing.portable import report                        # noqa: E402

PARAMS = ROOT / "params" / "horn_jbl_1200b.yaml"
FIXTURE = ROOT / "tests" / "fixtures" / "app_view" / "jbl_state_trimmed.json"
MOCKUP = "07b-joint-frames.html"
WIDTHS = (1280, 1440, 1920)
_CACHE: dict = {}


def build_view() -> dict:
    if "view" not in _CACHE:
        params = config.load(PARAMS)
        _design, master = build_master(params, "folded_horn")
        state = json.loads(FIXTURE.read_text(encoding="utf-8"))
        state["portable"] = report.portable_block(params, master)
        state["portable"]["skeleton"] = skeleton.block(params)
        _CACHE["view"] = V.build_view(state)
    return _CACHE["view"]


def detail() -> dict:
    return build_view()["joint_detail"]


@pytest.mark.parametrize("width", WIDTHS)
def test_joint_matches_07b(width):
    """The drawing, the seal table and the aside are where the mockup puts them."""
    mock = L.mockup_outline(MOCKUP, width)
    app = L.outline(L.page_url(shared_page(), "joint"), width, view=build_view(),
                    settle_ms=900)

    L.assert_layout_matches(mock, app, width)


def test_the_joint_has_no_tab_of_its_own():
    """No Joint tab in the top bar: Build's button opens it and Build stays lit."""
    dom = _dom(_render(build_view()), tab="build", width=1440)

    assert 'data-pane="joint"' not in dom.split('id="tabs"')[1].split("</nav>")[0]
    assert 'id="pane-joint"' in dom
    assert 'data-open="joint"' in dom


def test_the_page_opens_on_the_hardest_joint_and_its_picker_lists_every_joint():
    rows = detail()["seal_rows"]
    dom = _dom(_render(build_view()), tab="joint", width=1440)

    assert [row["label"] for row in rows] == ["J1", "J2", "J3", "J4", "J5", "Mouth"]
    assert detail()["selected"] in [row["label"] for row in rows]
    picker = dom.split('data-joint="picker"')[1].split('</select>')[0]
    picked = re.search(r'<option value="([^"]+)"[^>]*selected', picker)
    assert picked and picked.group(1) == detail()["selected"]
    for label in ("J1", "J2", "J3", "J4", "J5", "Mouth"):
        assert f'value="{label}"' in dom, label


def test_the_drawing_is_the_lap_and_names_the_picked_joints_parts():
    """Drawing 14 B: the tile end, its stiff bar, the foam, the lap, the caul, the strap."""
    rows = detail()["seal_rows"]
    dom = _dom(_render(build_view()), tab="joint", width=1440)

    for part in ("smaller tile", "stiff bar", "foam strip", "bigger tile", "caul",
                 "strap"):
        assert f'data-joint-part="{part}"' in dom, part
    assert "frame" not in re.findall(r'data-joint-part="([^"]+)"', dom)
    picked = [row for row in rows if row["label"] == detail()["selected"]][0]
    assert f'data-joint-label="{picked["smaller"]}"' in dom
    assert f'data-joint-label="{picked["bigger"]}"' in dom
    assert "bore steps outward" in dom


def test_the_mouth_draws_the_strap_alone_and_says_there_is_no_seal():
    mouth = [row for row in detail()["seal_rows"] if row["label"] == "Mouth"][0]

    assert mouth["seal"] is False and mouth["cauls"] == 0
    assert "no seal" in mouth["bigger"]


def test_the_seal_rows_are_the_cut_lists_joints():
    """One row per joint, at the cut list's own positions, in order from the throat."""
    from hornflow import theory

    dom = _dom(_render(build_view()), tab="joint", width=1440)
    positions = [float(value) for value in re.findall(r'data-seal-x="([\d.]+)"', dom)]
    params = config.load(PARAMS)
    design = theory.solve_design(params.horn, params.target, c=params.simulation.c,
                                 rho=params.simulation.rho)
    joints = skeleton.joint_positions(design)

    assert positions == pytest.approx(joints, abs=1e-3)
    assert [row["x_m"] for row in detail()["seal_rows"]] == pytest.approx(joints, abs=1e-3)


def test_one_badge_in_the_header_not_one_under_every_value():
    dom = _dom(_render(build_view()), tab="joint", width=1440)

    rows = re.findall(r'<tr data-seal-row="[^"]+".*?</tr>', dom, re.S)
    assert len(rows) == len(detail()["seal_rows"])
    for row in rows:
        assert "estimate" not in row
    assert dom.count('data-joint="badge"') == 1
    assert "estimate" in dom.split('data-joint="seal-table"')[1].split("</tr>")[0]


def test_the_joint_column_reads_at_the_body_text_size():
    css = (ROOT / "hornflow" / "viz" / "viewer" / "ui" / "app.css").read_text(
        encoding="utf-8")

    assert ".joint-table .joint-name { font-size: 11px; }" not in css
    rule = re.search(r"\.joint-table \.joint-name \{([^}]*)\}", css)
    assert rule and "font-size: 13px" in rule.group(1), rule


def test_this_joint_prints_the_numbers_and_the_corner_rails_pull():
    block = build_view()["tables"]["skeleton"]
    corners = block["corner_rails"]
    dom = _dom(_render(build_view()), tab="joint", width=1440)

    this = dom.split('data-joint="this-joint"')[1].split("</div></div>")[0]
    assert "40 mm, over the foam" in this
    assert "3.00 mm closed cell EPDM" in this
    assert "11.1 mm" in this
    assert "4 rails" in this
    assert corners["latch_text"] in this        # the one number Build prints


def test_the_test_lap_button_is_the_primary_one_and_the_gap_is_not_measured():
    dom = _dom(_render(build_view()), tab="joint", width=1440)

    assert 'class="btn-primary"' in dom and "Build one test lap first" in dom
    assert "not measured yet" in dom
    assert 'class="check"' in dom and "term-warn" in dom


def test_the_drawing_labels_are_15_px_and_inside_their_card():
    """A label that leaves the drawing or shrinks is a label nobody can read."""
    dom = _dom(_render(build_view()), tab="joint", width=1440)

    labels = re.findall(r'<text x="([\d.]+)" y="([\d.]+)" class="joint-label([^"]*)"'
                        r'[^>]*data-joint-label="([^"]+)"', dom)
    assert len(labels) >= 7, labels
    for x, y, classes, text in labels:
        if "note" in classes:
            continue
        # a label this long would leave the 960 px box, leader and all
        assert len(text) <= 34, text
        assert 0.0 <= float(x) <= 960.0 and 0.0 <= float(y) <= 360.0, (text, x, y)
    css = (ROOT / "hornflow" / "viz" / "viewer" / "ui" / "app.css").read_text(
        encoding="utf-8")
    rule = re.search(r"\.joint-label \{([^}]*)\}", css)
    assert rule and "15px" in rule.group(1), rule


def test_a_run_with_no_skeleton_block_says_so_in_one_sentence():
    view = json.loads(json.dumps(build_view(), default=str))
    view["joint_detail"] = {}

    dom = _dom(_render(view), tab="joint", width=1440)

    assert 'data-no-joint="sentence"' in dom
    assert "no joint to draw" in dom
    assert 'data-joint="drawing"' not in dom

_CLICK_PROBE = """(function () {
  var tab = document.querySelector('#tabs .tab.active');
  var pane = document.getElementById('pane-joint');
  return JSON.stringify({
    tab: tab ? tab.getAttribute('data-pane') : null,
    joint: !!(pane && !pane.classList.contains('inactive')),
    picker: !!document.querySelector('[data-joint=\"picker\"]')
  });
}());"""


def test_builds_joint_button_opens_the_joint_and_build_stays_the_tab():
    """The one way in: Build's button, with Build highlighted (HORN-223)."""
    from dom_support import clicks as _clicks, render as _render, skip_unless_available

    skip_unless_available()
    page = _render(build_view())

    # The Viewer's aside draws its own "Open joint" button on an earlier pane, so the
    # click names Build's (it landed after the Viewer's on main, HORN-221).
    values, errors = _clicks(page, "build", [('#pane-build [data-open="joint"]', _CLICK_PROBE)],
                             width=1440)

    assert errors == [], errors
    seen = json.loads(values[0])
    assert seen["joint"] is True
    assert seen["tab"] == "build"
    assert seen["picker"] is True


_PART_BOX_PROBE = """(function () {
  var svg = document.querySelector('[data-joint="drawing"] svg');
  var parts = svg ? svg.querySelectorAll('[data-joint-part]') : [];
  var box = null;
  Array.prototype.forEach.call(parts, function (part) {
    var r = part.getBBox();
    if (!box) { box = {l: r.x, t: r.y, r: r.x + r.width, b: r.y + r.height}; }
    box.l = Math.min(box.l, r.x);
    box.t = Math.min(box.t, r.y);
    box.r = Math.max(box.r, r.x + r.width);
    box.b = Math.max(box.b, r.y + r.height);
  });
  document.documentElement.setAttribute('data-parts',
    box ? [Math.round(box.r - box.l), Math.round(box.b - box.t)].join(';') : 'none');
}());"""


def test_the_joint_drawing_fills_its_card():
    """HORN-248: the parts are 700 by 190 units, not the 560 by 146 of old."""
    from dom_support import render_with

    dom = _dom(render_with(build_view(), _PART_BOX_PROBE, at_end=True), tab="joint",
               width=1440)
    found = re.search(r'data-parts="([^"]*)"', dom)
    assert found is not None and found.group(1) != "none", "the drawing has no parts"
    width, height = (int(value) for value in found.group(1).split(";"))

    assert width >= 700, (width, height)
    assert height >= 190, (width, height)

