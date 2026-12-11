"""The Viewer's skeleton colours (HORN-221, mockup 11).

The 3-D view draws the skeleton horn the run stores, one part per section, in the
eight colours mockup 11 names; the panel lists those colours with the span each
part covers, and two toggles turn the colours and the straps off.  The last test
reads real pixels from the rendered canvas at three sections, so a scene that
loses a colour, or paints one part in another's tone, fails here.

Run:  python3 -m pytest tests/test_viewer_colours.py -q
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

from hornflow import config                                              # noqa: E402
from hornflow.app.views.viewer import skeleton_colours, viewer_view      # noqa: E402
from hornflow.manufacturing import skeleton                              # noqa: E402
from hornflow.viz import export as viz_export                            # noqa: E402
from hornflow.viz import skeleton_scene                                  # noqa: E402

import dom_support                                                       # noqa: E402

CSS = ROOT / "hornflow" / "viz" / "viewer" / "ui" / "app.css"
KEYS = ["throat", "sec-1", "sec-2", "sec-3", "sec-4", "sec-5", "straps", "mouth"]


@pytest.fixture(scope="module")
def block():
    return skeleton.block(config.load(ROOT / "params" / "horn_jbl_1200b.yaml"))


@pytest.fixture(scope="module")
def colours(block):
    return skeleton_colours(block)


def _tokens() -> dict:
    css = CSS.read_text(encoding="utf-8")
    root = css.split(":root {", 1)[1].split("}", 1)[0]
    return dict(re.findall(r"--([a-z0-9-]+):\s*(#[0-9A-Fa-f]{6})", root))


def _metres(value) -> str:
    return f"{float(value) / 1e3:.2f}"


def test_the_scene_is_one_part_per_section_and_a_strap_per_joint(block):
    """Mockup 11's pin 1: a mesh group per part, the straps their own group."""
    parts = skeleton_scene.scene_parts(block)
    names = [part["name"] for part in parts]
    expected = ["skeleton-part-%d" % index for index in range(6)]
    for joint in range(1, 6):
        expected.append("skeleton-strap-%d" % joint)
        expected += ["skeleton-caul-%d-%s" % (joint, wall)
                     for wall in ("top", "bottom", "left", "right")]
    expected.append("skeleton-mouth-strap")
    assert names == expected
    for part in parts:
        assert len(part["positions"]) > 0
        assert len(part["indices"]) % 3 == 0


def test_every_part_carries_the_colour_the_stylesheet_declares(block):
    """One palette in two places: the glTF's bytes and app.css's tokens agree."""
    tokens = _tokens()
    assert tokens["sec-throat"].upper() == skeleton_scene.TOKENS["throat"].upper()
    for index in range(1, 6):
        key = "sec-%d" % index
        assert tokens[key].upper() == skeleton_scene.TOKENS[key].upper()
    assert tokens["sec-strap"].upper() == skeleton_scene.TOKENS["straps"].upper()
    assert tokens["sec-mouth"].upper() == skeleton_scene.TOKENS["mouth"].upper()
    parts = {part["name"]: part for part in skeleton_scene.scene_parts(block)}
    for key, name in (("throat", "skeleton-part-0"), ("sec-1", "skeleton-part-1"),
                      ("sec-5", "skeleton-part-5"), ("straps", "skeleton-strap-1"),
                      ("mouth", "skeleton-mouth-strap")):
        rgba = skeleton_scene.colour(key)
        assert list(parts[name]["color"][:3]) == pytest.approx(list(rgba[:3]), abs=1e-6)


def test_the_legend_lists_the_six_parts_the_straps_and_the_mouth(colours):
    """Mockup 11's pin 2: eight rows, each with the span it covers."""
    assert colours["title"] == "Colours"
    assert [row["key"] for row in colours["rows"]] == KEYS
    assert [row["swatch"] for row in colours["rows"]] == KEYS


def test_the_legend_spans_are_the_runs_own_numbers(colours, block):
    side = block["side"]
    sections = side["sections"]
    rows = {row["key"]: row["detail"] for row in colours["rows"]}
    assert rows["throat"] == (
        f"{_metres(sections[0]['from_mm'])} to {_metres(sections[0]['to_mm'])} m, PETG")
    for section in sections[1:]:
        key = "sec-%d" % section["index"]
        assert rows[key] == (f"{_metres(section['from_mm'])} to "
                             f"{_metres(section['to_mm'])} m")
    joints = ", ".join(_metres(joint) for joint in side["joints_mm"])
    assert rows["straps"] == "at " + joints + " and " + _metres(side["mouth_mm"]) + " m"
    mouth = side["mouth"]
    assert rows["mouth"] == f"{_metres(mouth['width_mm'])} x {_metres(mouth['height_mm'])} m"


def test_a_run_without_the_skeleton_block_has_no_legend():
    """An old run keeps the panel it had: no block, no colours card."""
    view = viewer_view({}, "jbl", "straight horn")
    assert view["colours"] is None


def test_the_two_toggles_are_on_by_default(colours):
    toggles = {toggle["key"]: toggle for toggle in colours["toggles"]}
    assert set(toggles) == {"colours", "straps"}
    assert toggles["colours"]["label"] == "Show section colours"
    assert toggles["straps"]["label"] == "Show straps"
    assert all(toggle["on"] for toggle in toggles.values())


# The probe reads the picture the page drew: the legend's rows, then one real
# pixel per section.  The pixel is chosen by casting a ray from the camera at a
# grid of screen points and keeping a point whose frontmost visible part is the
# section and whose four neighbours are the same part, so an anti-aliased edge
# is not mistaken for the part's colour.  Then both toggles are clicked and the
# same pixel is read again (the plain shape) and the straps' visibility checked.
PROBE = """(function () {
  var s3d = window.HornflowScene3D;
  var THREE = s3d.THREE;
  var scene = s3d.scene, camera = s3d.camera, renderer = s3d.renderer;
  var canvas = renderer.domElement;
  var wanted = ['skeleton-part-1', 'skeleton-part-2', 'skeleton-part-3'];
  var out = {rows: [], pixels: {}, plain: null, straps_visible: null};
  var card = document.getElementById('colours');
  out.card = !!card;
  out.visible = !!(card && card.offsetParent !== null);
  if (card) {
    out.rows = Array.prototype.map.call(card.querySelectorAll('.colours-row'),
      function (row) { return row.getAttribute('data-colour'); });
  }
  var gl = renderer.getContext();
  var scaleX = gl.drawingBufferWidth / canvas.clientWidth;
  var scaleY = gl.drawingBufferHeight / canvas.clientHeight;
  function readPixel(x, y) {
    var px = new Uint8Array(4);
    gl.readPixels(Math.round(x * scaleX), gl.drawingBufferHeight - Math.round(y * scaleY) - 1,
                  1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
    return [px[0], px[1], px[2]];
  }
  var ray = new THREE.Raycaster();
  function frontAt(x, y) {
    var ndc = new THREE.Vector2((x / canvas.clientWidth) * 2 - 1,
                                -(y / canvas.clientHeight) * 2 + 1);
    ray.setFromCamera(ndc, camera);
    var hits = ray.intersectObjects(scene.children, true);
    for (var i = 0; i < hits.length; i += 1) {
      if (hits[i].object.visible && hits[i].object.name) { return hits[i].object.name; }
    }
    return null;
  }
  function inside(x, y, name) {
    return frontAt(x, y) === name && frontAt(x + 3, y) === name &&
      frontAt(x - 3, y) === name && frontAt(x, y + 3) === name &&
      frontAt(x, y - 3) === name;
  }
  var points = {};
  renderer.render(scene, camera);
  for (var y = 4; y < canvas.clientHeight && Object.keys(points).length < wanted.length; y += 5) {
    for (var x = 4; x < canvas.clientWidth; x += 5) {
      var name = frontAt(x, y);
      if (wanted.indexOf(name) < 0 || points[name]) { continue; }
      if (inside(x, y, name)) { points[name] = [x, y]; }
    }
  }
  wanted.forEach(function (name) {
    out.pixels[name] = points[name] ? readPixel(points[name][0], points[name][1]) : null;
  });
  var colours = document.querySelector('[data-toggle="colours"] input');
  if (colours) { colours.click(); }
  renderer.render(scene, camera);
  out.plain = points[wanted[0]] ? readPixel(points[wanted[0]][0], points[wanted[0]][1]) : null;
  var straps = document.querySelector('[data-toggle="straps"] input');
  if (straps) { straps.click(); }
  var strap = scene.getObjectByName('skeleton-strap-1');
  out.straps_visible = strap ? strap.visible : null;
  document.title = JSON.stringify(out);
}());"""


def test_the_viewer_draws_three_sections_in_their_own_colours(tmp_path, block):
    """Mockup 11's pin 4: the legend is there, and the pixels are the colours."""
    dom_support.skip_unless_available()
    view = {"view_schema": "1", "mode": "run", "run": {"run_id": "colours"},
            "viewer": viewer_view({"portable": {"skeleton": block}}, "jbl",
                                  "straight horn")}
    out = tmp_path / "viewer"
    viz_export.write_viewer(dom_support.candidate(), out, title="colours",
                            app_view=view, skeleton=block)
    html = dom_support.dump(
        "file://" + str(out / "viewer.html"), budget=8000,
        wait_for=("!!(window.HornflowScene3D && window.HornflowScene3D.scene && "
                  "window.HornflowScene3D.scene.getObjectByName('skeleton-part-3'))"),
        after=PROBE)
    match = re.search(r"<title>(.*?)</title>", html, re.S)
    assert match, "the probe did not write its reading into the page"
    read = json.loads(match.group(1))
    assert read["visible"] is True, "the colours card is not on screen"
    assert read["rows"] == KEYS
    for name, key in (("skeleton-part-1", "sec-1"), ("skeleton-part-2", "sec-2"),
                      ("skeleton-part-3", "sec-3")):
        pixel = read["pixels"][name]
        expected = [round(channel * 255) for channel in skeleton_scene.colour(key)[:3]]
        assert pixel is not None, f"no pixel of {name} is in the picture"
        assert all(abs(got - want) <= 3 for got, want in zip(pixel, expected)), \
            f"{name}: the picture shows {pixel}, its colour is {expected}"
    plain = [round(channel * 255) for channel in _text_colour()]
    assert all(abs(got - want) <= 3 for got, want in zip(read["plain"], plain)), \
        read["plain"]
    assert read["straps_visible"] is False


def _text_colour() -> tuple:
    """The plain shape's colour: the `--text` token, read from app.css."""
    tokens = _tokens()
    text = tokens["text"].lstrip("#")
    return tuple(int(text[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
