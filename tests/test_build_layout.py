"""The Build tab against mockup 05c, and the numbers it prints (HORN-242).

The layout test is the one a text only reader needs: it says whether a card is in the
mockup's column, order and width.  The value tests hold the numbers on those cards to
the run: frames to the cut list's joints, sections to the block's masses and modes,
one latch pull, and a legible Throat label.

Run:  python3 -m pytest tests/test_build_layout.py -q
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
MOCKUP = "05c-build-skeleton.html"
WIDTHS = (1280, 1440, 1920)
_CACHE: dict = {}


def build_view() -> dict:
    """The Build view of a fresh JBL run: the skeleton block and the mouth decision."""
    if "view" not in _CACHE:
        params = config.load(PARAMS)
        _design, master = build_master(params, "folded_horn")
        state = json.loads(FIXTURE.read_text(encoding="utf-8"))
        state["portable"] = report.portable_block(params, master)
        state["portable"]["skeleton"] = skeleton.block(params)
        _CACHE["view"] = V.build_view(state)
    return _CACHE["view"]


def block() -> dict:
    return build_view()["tables"]["skeleton"]


@pytest.mark.parametrize("width", WIDTHS)
def test_build_matches_05c(width):
    """Every card the mockup draws is in the app, in its column, order and width."""
    mock = L.mockup_outline(MOCKUP, width)
    app = L.outline(L.page_url(shared_page(), "build"), width, view=build_view(),
                    settle_ms=900)

    L.assert_layout_matches(mock, app, width)


def test_the_joint_labels_are_the_cut_lists_stations():
    """J1 to J5 are the laps the cut list builds, and the mouth is the sixth strap."""
    from hornflow import theory

    dom = _dom(_render(build_view()), tab="build", width=1440)
    marks = re.findall(r'data-joint="([^"]+)"[^>]*data-joint-m="([\d.]+)"', dom)
    assert marks, "the drawing marks no joint"

    params = config.load(PARAMS)
    design = theory.solve_design(params.horn, params.target, c=params.simulation.c,
                                 rho=params.simulation.rho)
    positions = skeleton.joint_positions(design)
    assert [label for label, _ in marks] == [f"J{index}" for index in range(1, 6)] + [
        "Mouth"]
    assert [float(value) for _, value in marks] == pytest.approx(positions, abs=1e-3)


def test_every_joint_carries_a_strap_and_each_lap_two_cauls():
    """6 straps and 20 cauls on the drawing, the mouth's strap with no caul."""
    dom = _dom(_render(build_view()), tab="build", width=1440)
    counts = block()["counts"]

    straps = re.findall(r'data-strap="([^"]+)"', dom)
    cauls = re.findall(r'data-caul="([^"]+)"', dom)
    assert sorted(set(straps)) == ["J1", "J2", "J3", "J4", "J5", "Mouth"]
    assert sorted(set(cauls)) == ["J1", "J2", "J3", "J4", "J5"]
    assert len(straps) == counts["straps"]          # one line across the horn per joint
    # two cauls are drawn per joint; the count is the model's
    assert counts["cauls"] == 5 * 4


_SIDE_PROBE = """(function () {
  var svg = document.querySelector('[data-playing="card"] svg');
  var paths = svg ? svg.querySelectorAll('[data-section] path') : [];
  var box = null;
  Array.prototype.forEach.call(paths, function (path) {
    var r = path.getBBox();
    if (!box) { box = {x: r.x, y: r.y, w: 0, h: 0}; }
    box.x = Math.min(box.x, r.x);
    box.y = Math.min(box.y, r.y);
    box.w = Math.max(box.w, r.x + r.width - box.x);
    box.h = Math.max(box.h, r.y + r.height - box.y);
  });
  function marks(attr) {
    var out = [];
    Array.prototype.forEach.call(svg ? svg.querySelectorAll('rect[' + attr + ']') : [],
      function (rect) {
        out.push([rect.getAttribute(attr), rect.getAttribute('x'), rect.getAttribute('y'),
                  rect.getAttribute('width'), rect.getAttribute('height')].join(' '));
      });
    return out.join('/');
  }
  document.documentElement.setAttribute('data-side',
    (box ? box.w.toFixed(1) + ' ' + box.h.toFixed(1) : 'none') + ';' +
    marks('data-strap') + ';' + marks('data-caul'));
}());"""


def _bars(rows: str) -> dict:
    """The `label x y width height` rows the probe read, keyed by label."""
    out: dict = {}
    for row in rows.split("/"):
        label, x, y, width, height = row.split()
        out.setdefault(label, []).append(
            (float(x), float(y), float(width), float(height)))
    return out


def test_the_side_view_has_one_scale_and_its_marks_sit_on_the_walls():
    """HORN-246: the mouth is 1.00 m tall against 1.50 m long, and so is the drawing."""
    from dom_support import render_with

    dom = _dom(render_with(build_view(), _SIDE_PROBE, at_end=True), tab="build",
               width=1440)
    found = re.search(r'data-side="([^"]*)"', dom)
    assert found is not None, "the drawing was not measured"
    side, straps, cauls = found.group(1).split(";")
    drawn_width, drawn_height = (float(value) for value in side.split())
    side_block = block()["side"]

    wanted = side_block["mouth"]["height_mm"] / side_block["length_mm"]
    assert drawn_height / drawn_width == pytest.approx(wanted, rel=0.02), (
        drawn_height, drawn_width)

    strap = {label: bars[0] for label, bars in _bars(straps).items()}
    assert sorted(strap) == ["J1", "J2", "J3", "J4", "J5", "Mouth"]
    heights = [strap[label][3] for label in ("J1", "J2", "J3", "J4", "J5")]
    assert all(height > 20 for height in heights), heights   # across the horn, not a mark
    assert heights == sorted(heights), heights               # wider towards the mouth

    caul = _bars(cauls)
    assert "Mouth" not in caul
    for label, pair in caul.items():
        assert len(pair) == 2, label
        x, y, width, height = strap[label]
        upper, lower = sorted(pair, key=lambda bar: bar[1])
        assert upper[1] + upper[3] <= y + 0.01, (label, upper, y)        # above the wall
        assert lower[1] >= y + height - 0.01, (label, lower, y + height)  # below it
        assert upper[0] + upper[2] <= x + 0.01, (label, upper, x)        # beside the strap
        assert lower[0] >= x + width - 0.01, (label, lower, x + width)


_OVERLAP_PROBE = """(function () {
  var svg = document.querySelector('[data-playing="card"] svg');
  var boxes = [];
  Array.prototype.forEach.call(svg ? svg.querySelectorAll('text') : [], function (text) {
    var r = text.getBoundingClientRect();
    var body = (text.textContent || '').trim();
    if (body && r.width && r.height) {
      boxes.push({text: body, l: r.left, r: r.right, t: r.top, b: r.bottom});
    }
  });
  var hits = [];
  for (var i = 0; i < boxes.length; i += 1) {
    for (var j = i + 1; j < boxes.length; j += 1) {
      var a = boxes[i], b = boxes[j];
      if (a.l < b.r - 0.5 && b.l < a.r - 0.5 && a.t < b.b - 0.5 && b.t < a.b - 0.5) {
        hits.push(a.text + ' / ' + b.text);
      }
    }
  }
  document.documentElement.setAttribute('data-overlap', hits.length + ':' + hits.join(';'));
}());"""


@pytest.mark.parametrize("width", WIDTHS)
def test_no_two_labels_in_the_side_view_overlap(width):
    """HORN-246: every label of the drawing sits clear of every other, at each width."""
    from dom_support import render_with

    dom = _dom(render_with(build_view(), _OVERLAP_PROBE, at_end=True), tab="build",
               width=width)
    found = re.search(r'data-overlap="(\d+):([^"]*)"', dom)
    assert found is not None, "the drawing's labels were not measured"
    assert int(found.group(1)) == 0, found.group(2)


_RIB_PROBE = """(function () {
  var svg = document.querySelector('[data-playing="card"] svg');
  var notes = [], names = {};
  Array.prototype.forEach.call(svg ? svg.querySelectorAll('text') : [], function (text) {
    var r = text.getBoundingClientRect();
    var centre = (r.left + r.right) / 2;
    if (text.getAttribute('data-rib-note') !== null) {
      notes.push({key: text.getAttribute('data-rib-note'), centre: centre,
                  text: (text.textContent || '').trim()});
    }
    var sec = text.getAttribute('data-section-label');
    if (sec !== null) { names[sec] = centre; }
  });
  document.documentElement.setAttribute('data-ribs', [
    notes.length,
    names['4'] === undefined ? '' : names['4'].toFixed(2),
    names['5'] === undefined ? '' : names['5'].toFixed(2),
    notes.map(function (note) { return note.centre.toFixed(2); }).join(','),
    notes.length ? notes[0].text : ''
  ].join(';'));
}());"""


@pytest.mark.parametrize("width", WIDTHS)
def test_the_ribs_are_named_once_over_the_sections_that_carry_them(width):
    """One 'ribs, each side' note over S4 and S5, not one copy per section.

    The same words drawn under each of two neighbouring ribbed sections ran into
    each other where the sections are narrower than the note, which is why the
    drawing names the ribs once, centred over the span they sit on.
    """
    from dom_support import render_with

    dom = _dom(render_with(build_view(), _RIB_PROBE, at_end=True), tab="build",
               width=width)
    found = re.search(r'data-ribs="([^"]*)"', dom)
    assert found is not None, "the drawing's rib notes were not measured"
    count, s4, s5, centres, text = found.group(1).split(";")
    assert int(count) == 1, f"{count} rib notes: {found.group(1)}"
    assert text == "ribs, each side", text
    centre = float(centres.split(",")[0])
    assert abs(centre - (float(s4) + float(s5)) / 2) <= 2.0, (centre, s4, s5)


def test_the_legend_prints_the_six_counts_from_the_model():
    view = build_view()
    counts = block()["counts"]
    dom = _dom(_render(view), tab="build", width=1440)

    legend = dom[dom.index('data-legend="counts"'):]
    legend = legend[:legend.index("</ul>")]
    rows = re.findall(r'data-legend-row="([a-z]+)"', legend)
    assert rows == ["strap", "caul", "foam", "stiff", "tiles", "ribs"]
    assert f"one at the mouth: {counts['straps']}" in legend
    assert f"5 x 4 = {counts['cauls']}" in legend
    assert f"each tile: {counts['stiff_bars']}" in legend
    assert f"tiles: {counts['tiles']}" in legend
    assert f"ribs: {counts['ribs']}" in legend
    assert "S4 and S5 side walls" in legend


_LABEL_PROBE = """(function () {
  var card = document.querySelector('[data-playing="card"]');
  var svg = card ? card.querySelector('svg') : null;
  var texts = svg ? svg.querySelectorAll('text') : [];
  var size = '', outside = [], names = [];
  var box = svg ? svg.getBoundingClientRect() : { left: 0, right: 0, top: 0, bottom: 0 };
  Array.prototype.forEach.call(texts, function (t) {
    if (!size) { size = getComputedStyle(t).fontSize; }
    var r = t.getBoundingClientRect();
    if (r.width && (r.left < box.left - 1 || r.right > box.right + 1 ||
                    r.top < box.top - 1 || r.bottom > box.bottom + 1)) {
      outside.push((t.textContent || '').trim());
    }
  });
  document.documentElement.setAttribute('data-labels',
    [size, outside.length, texts.length, outside.join('/')].join(';'));
}());"""


@pytest.mark.parametrize("width", WIDTHS)
def test_every_drawing_label_is_15_px_and_inside_its_card(width):
    """The drawing's labels are 15 px and none is clipped by the card (HORN-245)."""
    from dom_support import render_with

    dom = _dom(render_with(build_view(), _LABEL_PROBE, at_end=True), tab="build",
               width=width)
    found = re.search(r'data-labels="([^;]*);(\d+);(\d+);([^\"]*)"', dom)
    assert found is not None, "the drawing's labels were not measured"
    size, outside, count = found.group(1), int(found.group(2)), int(found.group(3))

    assert size == "15px", size
    assert outside == 0, f"{outside} of {count} labels sit outside: {found.group(4)}"
    assert count >= 14, count          # driver, print, S1 to S5, J1 to J5 and the mouth


_TABLE_PROBE = """(function () {
  var table = document.querySelector('[data-sections="table"]');
  var over = [];
  if (table) {
    Array.prototype.forEach.call(table.querySelectorAll('td, th'), function (cell) {
      if (cell.scrollWidth > cell.clientWidth + 1) { over.push((cell.textContent || '').trim()); }
    });
  }
  document.documentElement.setAttribute('data-cells',
    table ? String(over.length) + ':' + over.join('/') : 'no-table');
}());"""


def test_every_section_cell_stays_inside_its_column_at_1280():
    """HORN-245: 'Lowest mode' and '4 10.5 kg' no longer overflow their cells."""
    from dom_support import render_with

    dom = _dom(render_with(build_view(), _TABLE_PROBE, at_end=True), tab="build",
               width=1280)
    found = re.search(r'data-cells="([^\"]*)"', dom)
    assert found is not None, "the sections table was not measured"
    assert found.group(1) == "0:", found.group(1)


def test_the_sections_rows_are_the_blocks_own_masses_and_modes():
    """The table repeats the block, so a reader can check one against the other."""
    data = block()
    dom = _dom(_render(build_view()), tab="build", width=1440)

    masses = dict(re.findall(r'data-section-mass="(\w+)">([\d.]+) kg', dom))
    modes = dict(re.findall(r'data-section-mode="(\w+)">([^<]+)<', dom))
    assert masses and modes
    assert not re.search(r'data-section-row="6"', dom), "there is no frames row"
    for row in data["section_rows"]:
        key = "bars" if row.get("group") else str(row["index"])
        assert float(masses[key]) == pytest.approx(row["mass_kg"], abs=0.05), key
        if row.get("group"):
            assert modes[key].strip() == "15 mm"
            continue
        wanted = (f"{row['lowest_mode_hz']:.0f} Hz" if row["lowest_mode_hz"] is not None
                  else ("printed" if row["index"] == 0 else "n/a"))
        assert modes[key].strip() == wanted, (key, modes[key], wanted)


def test_the_test_lap_names_one_strap_pull_and_its_parts_list():
    """One number for the strap, and the lap's own parts list."""
    view = build_view()
    lap = view["tables"]["test_lap"]
    dom = _dom(_render(view), tab="build", width=1440)

    card = dom[dom.index('data-test-lap="card"'):]
    card = card[:card.index("</section>")]
    assert lap["strap_text"] in card
    assert "Test lap: build this first" in card
    assert "Test corner" not in card
    assert "test_lap_parts.csv" in card
    for part in ("tile end", "stiff bar", "foam strip", "caul", "strap"):
        assert part in card, part


_ANCHOR_PROBE = """(function () {
  var token = getComputedStyle(document.documentElement)
    .getPropertyValue('--btn-height').trim();
  var rows = [];
  Array.prototype.forEach.call(
    document.querySelectorAll('a.btn-primary, a.btn-secondary'), function (a) {
      var box = a.getBoundingClientRect();
      if (!box.width || !box.height) { return; }
      var range = document.createRange();
      range.selectNodeContents(a);
      var text = range.getBoundingClientRect();
      rows.push([(a.textContent || '').trim(), Math.round(box.height),
                 getComputedStyle(a).textDecorationLine, Math.round(text.left - box.left),
                 Math.round(box.right - text.right), Math.round(text.top - box.top),
                 Math.round(box.bottom - text.bottom)].join('|'));
    });
  document.documentElement.setAttribute('data-anchors', token + ';' + rows.join(';'));
}());"""


def test_an_anchor_with_a_button_class_looks_like_a_button():
    """HORN-246: Download cut files is a 44 px button, centred, with no underline."""
    from dom_support import render_with

    dom = _dom(render_with(build_view(), _ANCHOR_PROBE, at_end=True), tab="build",
               width=1440)
    found = re.search(r'data-anchors="([^"]*)"', dom)
    assert found is not None, "the downloads were not measured"
    token, rows = found.group(1).split(";", 1)
    rows = [row for row in rows.split(";") if row]

    assert token == "44px", token             # the height every button carries
    assert len(rows) >= 2, rows               # cut files and throat prints, at least
    for row in rows:
        text, height, decoration, left, right, top, bottom = row.split("|")
        assert int(height) == 44, (text, height)
        assert decoration == "none", (text, decoration)
        assert abs(int(left) - int(right)) <= 1 and int(left) > 0, (text, left, right)
        assert abs(int(top) - int(bottom)) <= 1 and int(top) > 0, (text, top, bottom)


def test_the_downloads_are_the_files_the_run_wrote():
    """The two buttons point at the run's own DXF, CSV and STL, not another build's."""
    view = build_view()
    files = view["downloads"]["skeleton"]
    dom = _dom(_render(view), tab="build", width=1440)

    assert 'data-download="cut"' in dom and 'data-download="prints"' in dom
    for row in files["dxf"] + files["stl"]:
        assert row["href"] in dom, row
    assert files["csv"]["href"] in dom
    assert "HORN-243" not in dom


def test_the_throat_label_is_legible_on_the_throat_fill():
    """HORN-238: at least 4.5 to 1 against the fill the label sits on."""
    tokens, alpha = _theme()

    fill = _over(tokens["sec-throat"], tokens["panel"], alpha)
    ratio = _contrast(tokens["text"], fill)

    assert ratio >= 4.5, f"{ratio:.2f} to 1 on {fill}"


def test_a_run_with_no_skeleton_block_says_so_in_one_sentence():
    view = json.loads(json.dumps(build_view(), default=str))
    view["tables"].pop("skeleton", None)

    dom = _dom(_render(view), tab="build", width=1440)

    assert 'data-no-skeleton="sentence"' in dom
    assert "no skeleton horn block" in dom
    assert 'data-sections="card"' not in dom


def _theme() -> tuple:
    """The colour tokens `app.css` defines, and the throat fill's own opacity."""
    css = (ROOT / "hornflow" / "viz" / "viewer" / "ui" / "app.css").read_text(
        encoding="utf-8")
    tokens = {name: value.upper() for name, value in
              re.findall(r"--([\w-]+):\s*(#[0-9A-Fa-f]{6})", css)}
    fill = re.search(r"\.build-sec path\s*\{[^}]*fill-opacity:\s*([\d.]+)", css)
    return tokens, float(fill.group(1)) if fill else 1.0


def _rgb(hex_colour: str) -> tuple:
    text = hex_colour.lstrip("#")
    return tuple(int(text[index:index + 2], 16) for index in (0, 2, 4))


def _over(top: str, bottom: str, alpha: float) -> str:
    """`top` at `alpha` over `bottom`, as the screen draws it."""
    upper, lower = _rgb(top), _rgb(bottom)
    mixed = [round(alpha * upper[index] + (1.0 - alpha) * lower[index]) for index in range(3)]
    return "#" + "".join(f"{value:02X}" for value in mixed)


def _luminance(hex_colour: str) -> float:
    def channel(value: int) -> float:
        part = value / 255.0
        return part / 12.92 if part <= 0.03928 else ((part + 0.055) / 1.055) ** 2.4

    red, green, blue = (channel(value) for value in _rgb(hex_colour))
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast(first: str, second: str) -> float:
    one, two = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (one + 0.05) / (two + 0.05)


def test_the_file_names_sit_behind_a_show_files_toggle():
    """HORN-248: the aside lists the counts first and the names only on demand."""
    dom = _dom(_render(build_view()), tab="build", width=1440)
    files = build_view()["downloads"]["skeleton"]

    toggle = re.search(r'<details[^>]*data-download="files"[^>]*>', dom)
    assert toggle is not None, "the file names are not behind a toggle"
    assert " open" not in toggle.group(0), toggle.group(0)
    assert "Show files (%d)" % (len(files["dxf"]) + len(files["stl"]) + 1) in dom
    assert files["csv"]["href"] in dom


