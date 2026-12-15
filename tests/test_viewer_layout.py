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
    """Two tabs, one design: every number in the panel is the block Build reads."""
    view = build_view()
    summary = view["viewer"]["skeleton"]["summary"]
    block = view["tables"]["skeleton"]

    assert summary["mass_kg"] == block["mass_kg"]["total"]
    assert summary["outside_mm"] == [1499, 1599, 1000]     # the brief's 1499 mm
    assert summary["length_m"] == 1.5
    assert summary["mouth_m"] == [1.6, 1.0]
    assert summary["tiles"] == block["counts"]["tiles"] == 20
    dom = _dom(_render(view), tab="viewer", width=1440)
    panel = dom.split('data-viewer="summary"')[1].split("</p>")[0]
    assert "1.50 m long" in panel
    assert "1.60 x 1.00 m at the mouth" in panel
    assert "20 tiles" in panel
    assert "Same numbers Build shows" in panel or "same numbers Build shows" in panel
    assert "1.04 x 1.64" not in dom and "plywood panels" not in dom


def test_the_panel_names_the_joint_the_selected_section_closes_at():
    view = build_view()
    sections = view["viewer"]["skeleton"]["sections"]
    rows = {section["label"]: section["joint"] for section in sections}

    assert rows["Printed throat"]["label"] == "J1"
    assert rows["Section 1"]["label"] == "J2"
    assert rows["Section 4"]["label"] == "J5"
    assert rows["Section 5"]["label"] == "Mouth"
    assert rows["Section 5"]["lap_mm"] is None and rows["Section 5"]["seal"] is False
    lap = rows["Section 1"]
    assert lap["lap_mm"] == 40.0 and lap["strap"] == 1
    # the panel opens on the last section, whose joint is the mouth's strap; picking
    # Section 1 shows J2's 40 mm lap and its strap
    dom = _dom(_render(view), tab="viewer", width=1440)
    assert "Mouth: 1 strap, no lap and no seal" in dom
    _skip_without_browser()
    values, errors = _clicks(_render(view), "viewer",
                             [('[data-section-pick="S1"]', _PROBE)],
                             width=1440, height=900)
    assert values[0]["rows"]["Joint"].endswith("J2: 40 mm lap, 1 strap")
    assert errors == [], errors


def test_the_right_column_ends_with_the_joint_and_the_glb():
    dom = _dom(_render(build_view()), tab="viewer", width=1440)

    panel = dom.split('id="skeleton-panel"')[1].split("</section>")[0]
    assert 'data-open="joint"' in panel and "Open joint" in panel
    assert 'class="btn-primary"' in panel
    assert 'data-export="glb"' in panel and "Export scene (GLB)" in panel
    assert "viewer/scene.glb" in panel


def test_the_scene_laps_and_carries_a_strap_and_four_cauls_at_every_joint():
    from hornflow.viz import skeleton_scene

    block = build_view()["tables"]["skeleton"]
    names = [part["name"] for part in skeleton_scene.scene_parts(block)]

    assert names[:6] == ["skeleton-part-%d" % index for index in range(6)]
    assert sorted(name for name in names if name.startswith("skeleton-strap-")) == [
        "skeleton-strap-%d" % index for index in range(1, 6)]
    assert "skeleton-mouth-strap" in names
    for joint in range(1, 6):
        for wall in ("top", "bottom", "left", "right"):
            assert f"skeleton-caul-{joint}-{wall}" in names
    # the lap: a plywood section's tube starts 40 mm before its own span
    parts = {part["name"]: part for part in skeleton_scene.scene_parts(block)}
    stations = block["side"]["sections"][2]["from_mm"]
    throat_end = max(point[0] for point in parts["skeleton-part-2"]["positions"])
    assert round(-throat_end * 1e3, 1) == round(stations - 40.0, 1)


def test_both_view_buttons_do_something():
    """Exploded and Cutaway are built, not drawn disabled (HORN-221)."""
    _skip_without_browser()
    dom = _dom(_render(build_view()), tab="viewer", width=1440)

    assert 'data-view="exploded"' in dom and "disabled" not in dom.split(
        'data-view="exploded"')[1].split(">")[0]
    assert 'data-camera="cutaway"' in dom and "disabled" not in dom.split(
        'data-camera="cutaway"')[1].split(">")[0]
    assert 'data-spread="gap"' in dom


def test_the_bend_editor_is_for_folded_designs_only():
    """HORN-244: a straight design shows no bend control, a fold does."""
    straight = build_view()
    assert straight["design"]["kind"] != "fold"
    dom = _dom(_render(straight), tab="viewer", width=1440)
    assert "bend-toolbar" not in dom
    assert "Edit bends" not in dom

    folded = json.loads(json.dumps(build_view(), default=str))
    folded["design"]["kind"] = "fold"
    folded["design"]["label"] = "Design: your saved path"
    dom = _dom(_render(folded), tab="viewer", width=1440)
    assert "bend-toolbar" in dom and "Edit bends" in dom


def test_a_run_with_no_skeleton_block_says_so_and_keeps_its_canvas():
    view = json.loads(json.dumps(build_view(), default=str))
    view["viewer"].pop("skeleton", None)

    dom = _dom(_render(view), tab="viewer", width=1440)

    assert 'data-viewer="no-skeleton"' in dom
    assert "no skeleton horn block" in dom
    assert 'id="view"' in dom

_EXPLODE_DEFAULT_PROBE = """(function () {
  var slider = document.querySelector('[data-spread="gap"]');
  var root = window.HORNFLOW_ROOT;
  var part = root ? root.getObjectByName('skeleton-part-2') : null;
  return {value: slider ? slider.value : null, x: part ? part.position.x : null};
}())"""



_EXPLODE_PROBE = """(function () {
  var slider = document.querySelector('[data-spread=\"gap\"]');
  if (slider) { slider.value = '300'; slider.dispatchEvent(new Event('input')); }
  var root = window.HORNFLOW_ROOT;
  var part = root ? root.getObjectByName('skeleton-part-2') : null;
  return {x: part ? part.position.x : null,
          spread: !!(slider && !document.querySelector('[data-spread=\"wrap\"]').hidden)};
}())"""

_CUTAWAY_PROBE = """(function () {
  var root = window.HORNFLOW_ROOT;
  var part = root ? root.getObjectByName('skeleton-part-2') : null;
  var planes = part && part.material ? part.material.clippingPlanes : null;
  return {planes: planes ? planes.length : 0,
          pressed: (document.querySelector('[data-camera=\"cutaway\"]') || {})
                     .getAttribute ? document.querySelector('[data-camera=\"cutaway\"]')
                     .getAttribute('aria-pressed') : null};
}())"""


def test_exploded_spreads_the_sections_and_cutaway_takes_a_wall_away(tmp_path):
    """Both buttons act on the picture: no button without an action (HORN-221).

    The probe needs the run's scene on screen, so this test writes the viewer the
    way a run does and drives that page, not the static shell.
    """
    _skip_without_browser()
    from hornflow.viz import export as viz_export
    import dom_support

    view = build_view()
    block = view["tables"]["skeleton"]
    out = tmp_path / "viewer"
    viz_export.write_viewer(dom_support.candidate(), out, title="exploded",
                            app_view={"view_schema": "1", "mode": "run",
                                      "run": {"run_id": "exploded"},
                                      "viewer": view["viewer"],
                                      "design": view["design"]},
                            skeleton=block)
    page = "file://" + str(out / "viewer.html") + "?tab=viewer"

    values, errors = _clicks(page, "viewer",
                             [('[data-view="exploded"]', _EXPLODE_DEFAULT_PROBE),
                              ('[data-view="exploded"]', _EXPLODE_PROBE),
                              ('[data-camera="cutaway"]', _CUTAWAY_PROBE)],
                             width=1440, height=900)

    first, exploded, cut = values
    assert errors == [], errors
    # The gap starts at 0.16 m, so the first click already differs from Assembled.
    assert first["value"] == "160"
    assert first["x"] == pytest.approx(-0.32, abs=0.02)   # two sections, 160 mm apart
    assert exploded["spread"] is True
    assert exploded["x"] == pytest.approx(-0.6, abs=0.02)   # two sections, 300 mm apart
    assert cut["pressed"] == "true"
    assert cut["planes"] == 1

_JOINT_BUTTON_PROBE = """(function () {
  var b = document.querySelector('#skeleton-panel [data-open="joint"]');
  return b ? b.textContent.trim() : null;
}())"""


def test_the_joint_button_names_the_two_sections_it_lies_between():
    """HORN-248: S4's joint is J5, and the button says so with both sections."""
    view = build_view()
    sections = view["viewer"]["skeleton"]["sections"]
    pairs = {section["label"]: (section.get("joint") or {}).get("pair")
             for section in sections}

    assert pairs["Printed throat"] == "printed to S1"
    assert pairs["Section 4"] == "S4 to S5"
    assert pairs["Section 5"] == "S5 to mouth"

    _skip_without_browser()
    values, errors = _clicks(_render(view), "viewer",
                             [('[data-section-pick="S4"]', _JOINT_BUTTON_PROBE)],
                             width=1440, height=900)
    assert errors == [], errors
    assert values[0] == "Open joint J5 (S4 to S5)"


_SELECT_PROBE = """(function () {
  if (!window.HornflowViewer) { return 'no viewer'; }
  window.HornflowViewer.select('skeleton-part-3');
  var node = document.querySelector('#skeleton-panel [data-selected]');
  return node ? node.textContent.trim() : null;
}())"""


def test_a_click_on_a_part_selects_its_section():
    """HORN-248: the picture and the S1 to S5 buttons select the same thing."""
    _skip_without_browser()
    values, errors = _clicks(_render(build_view()), "viewer",
                             [('[data-view="assembled"]', _SELECT_PROBE)],
                             width=1440, height=900)

    assert errors == [], errors
    assert values[0] == "Selected: Section 3"
    # the page turns the pointer into a ray and hands the name to app.js
    html = (ROOT / "hornflow" / "viz" / "viewer" / "index.html").read_text(encoding="utf-8")
    assert "HornflowViewer.select(hit.object.name)" in html


def test_the_cauls_carry_the_straps_own_tone():
    """HORN-248: a caul belongs to the strap, and the legend's strap row finds it."""
    from hornflow.viz import skeleton_scene

    block = build_view()["tables"]["skeleton"]
    parts = {part["name"]: part for part in skeleton_scene.scene_parts(block)}

    strap = parts["skeleton-strap-1"]["color"]
    for wall in ("top", "bottom", "left", "right"):
        assert parts["skeleton-caul-1-%s" % wall]["color"] == strap, wall

