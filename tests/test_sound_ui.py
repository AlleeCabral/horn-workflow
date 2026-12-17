"""The Sound tab's 3-D blocks: the model's words reach the page (task 3.8).

T1 (HORN-182) moved these blocks off the Results tab, which is gone: the ground,
field and event regions are the Sound tab now.

The browser smoke test uses the shared harness in `tests/dom_support.py`: one
browser per test module and a fresh page per test, the same way every other
rendered-DOM test reads a page.

Run:  python3 -m pytest tests/test_sound_ui.py -q
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from dom_support import (dom as _dom, render as _render,                    # noqa: E402
                         render_with as _render_with,
                         skip_unless_available as _skip_without_browser)

from hornflow.app import view as V                                          # noqa: E402

FIXED_NOW = "2026-10-03T00:00:00+00:00"


def _view():
    """A run view whose ground block has both cases and a closed verdict."""
    state = {
        "validation": {
            "design": {"geometry_sha256": "geometry"},
            "three_d": {
                "geometry_sha256": "geometry",
                "status": "passed", "badge": "3-D BEM, not validated",
                "drive_v": 2.83, "distance_m": 1.0,
                "cases": {
                    "free": {"n_elements": 2704, "max_edge_over_lambda": 0.19,
                             "radiation_condition": "free-standing, open mouth"},
                    "ground": {"n_elements": 5408, "max_edge_over_lambda": 0.19,
                               "radiation_condition": "ground, image mesh"},
                },
                "comparison": {
                    "band_hz": [60.0, 200.0], "n_frequencies": 24,
                    "mean_spl_diff_db": 1.4, "worst_spl_diff_db": 6.4,
                    "mean_z_diff_db": 1.2, "badge": "3-D BEM, not validated",
                    "offset": {"question": "-8.6 dB offset", "verdict": "not decided",
                               "reason": "3-D BEM not validated (HORN-142)",
                               "tolerance_db": 3.0, "mean_db": -1.9, "worst_db": 2.4},
                },
            },
        },
    }
    state["validation"]["field"] = {
        "available": True, "case": "ground", "badge": "3-D BEM, not validated",
        "frequencies_hz": [60.0, 75.0, 95.0, 126.0, 158.0, 200.0],
        "frequency_hz": 63.0, "radius_m": 3.0,
        "drive_v": 2.83,
        "conditions": ("standing on the ground, 3 m from the mouth, the mouth grid "
                       "is on the mouth plane, 2.83 V drive"),
        "key": "dB SPL at 2.83 V, standing on the ground",
        "angles_deg": [0.0, 120.0, 240.0],
        "mouth": {"shape": [2, 2], "spl_db": [[100.0, 101.0, 102.0, 103.0]] * 2,
                  "min_db": 100.0, "max_db": 110.0},
        "horizontal": [[100.0, 103.0, 99.0]] * 6,
        "vertical": [[101.0, 104.0, 98.0]] * 6,
        "n_elements": 2848, "max_edge_over_lambda": 0.35}
    state["validation"]["event"] = {
        "available": True, "badge": "3-D BEM, not validated", "frequency_hz": 80.0,
        "shape": [3, 3], "extent_m": [40.0, 30.0],
        "legend": [{"db": 110.0, "label": "110+ dB", "class": "heat-0"},
                  {"db": 100.0, "label": "100", "class": "heat-4"}],
        "map": {"cells": [["heat-0", "heat-2", "heat-4"],
                          ["heat-1", "heat-0", "heat-3"],
                          ["heat-2", "heat-3", "heat-4"]]},
        "floor": {"row0": 1, "row1": 2, "col0": 0, "col1": 2,
                  "label": "dance floor 10 x 8 m"},
        "distance": {"distances_m": [1.0, 10.0], "ground_db": [120.0, 100.0],
                     "free_db": [118.0, 98.0], "min_db": 98.0, "max_db": 120.0,
                     "x_label": "m ahead of the mouth",
                     "y_label": "dB SPL at 2.83 V, ear height 1.6 m"},
        "drive_v": 2.83, "ear_height_m": 1.6,
        "conditions": "standing on the ground, ear height 1.6 m, 2.83 V drive",
        "key": "dB SPL at 2.83 V, ear height 1.6 m, 80 Hz",
        "figures": [{"label": ("Level, standing on the ground, 10 m ahead, ear height "
                               "1.6 m, 80 Hz, 2.83 V"), "value": "100 dB"},
                    {"label": ("Ground against free-standing, 10 m ahead, ear height "
                               "1.6 m, 80 Hz, 2.83 V"), "value": "+2.0 dB"}],
        "n_elements": 2848, "max_edge_over_lambda": 0.35}
    return V.build_view(state, now=FIXED_NOW)


def test_the_sound_tab_prints_the_ground_comparison_and_its_badge(tmp_path):
    """The section the page shows: both cases, the difference, the verdict."""
    _skip_without_browser()
    dom = _dom(_render(_view()), tab="sound")
    assert 'data-ground="comparison"' in dom
    assert "3-D BEM, not validated" in dom
    assert "Ground against free-standing (3-D BEM)" in dom
    assert "Ground reads +1.4 dB" in dom
    assert 'data-ground-case="ground"' in dom
    assert 'data-ground-case="free"' in dom
    assert 'data-ground="verdict"' in dom
    assert "Not decided: 3-D BEM not validated (HORN-142)." in dom


def test_a_run_without_the_comparison_draws_no_block(tmp_path):
    _skip_without_browser()
    dom = _dom(_render(V.first_run_view(now=FIXED_NOW)), tab="sound")
    assert 'data-ground="comparison"' not in dom


def test_every_3d_block_prints_its_drive_distance_and_placement(tmp_path):
    """Phase 3 review, blocking 2: no 3-D level without its conditions.

    Each of the three blocks carries the model's condition line in the DOM, and
    the distance chart's y label comes from the model too, not from the page.
    """
    _skip_without_browser()
    dom = _dom(_render(_view()), tab="sound")
    assert 'data-ground="conditions"' in dom
    assert "2.83 V drive" in dom and "1.00 m on the mouth axis" in dom
    assert 'data-field="conditions"' in dom
    assert 'data-polar="conditions"' in dom
    assert "the mouth grid is on the mouth plane" in dom
    assert 'data-event="conditions"' in dom
    assert "ear height 1.6 m" in dom
    assert "dB SPL at 2.83 V, ear height 1.6 m" in dom


def test_the_sound_tab_prints_the_field_key_and_both_polars(tmp_path):
    """3.10: the key, the badge and two polar plots, all from `view.field`."""
    _skip_without_browser()
    dom = _dom(_render(_view()), tab="sound")
    assert 'data-field="map"' in dom
    assert 'data-field="legend"' in dom
    assert dom.count('class="heat-swatch ') >= 5
    assert dom.count('class="polar-swatch ') == 6           # and each curve's key
    assert 'data-polar="horizontal"' in dom
    assert 'data-polar="vertical"' in dom
    assert dom.count('class="polar-series ') >= 4          # two curves per plot
    assert "The mouth grid is the mouth plane itself" in dom
    assert "3-D BEM, not validated" in dom


def test_the_sound_tab_prints_the_sound_at_the_event(tmp_path):
    """3.11: the map from above, its floor, the two distance curves and the figures."""
    _skip_without_browser()
    dom = _dom(_render(_view()), tab="sound")
    assert 'data-event="sound"' in dom
    assert 'data-event="legend"' in dom
    assert 'data-event="map"' in dom
    assert dom.count('class="field-cell ') == 9
    assert 'dance floor 10 x 8 m' in dom
    assert 'data-event="distance"' in dom
    assert dom.count('class="uplot-box"') >= 1      # the distance chart drew
    assert 'data-event="figures"' in dom
    assert "Ground against free-standing, 10 m ahead" in dom
    assert "No event" not in dom


def test_the_bench_prints_the_one_d_note(tmp_path):
    """The 1-D model check is printed beside the 1-D curves, never as a solver verdict."""
    _skip_without_browser()
    dom = _dom(_render(_view()), tab="bench")
    assert 'data-one-d="note"' in dom
    assert ("1-D model: within 3 dB of 3-D on the JBL example except 86 to 118 Hz, "
            "where it places the first dip about 5 to 7 percent high.") in dom


def test_a_region_without_data_says_not_run_yet_and_what_produces_it(tmp_path):
    """T6: the Sound tab's four regions, each with its empty state or its block."""
    _skip_without_browser()
    view = V.first_run_view(now="2026-10-03T00:00:00+00:00")
    dom = _dom(_render(view), tab="sound")

    for key in ("acoustics", "ground", "field", "event"):
        assert 'data-sound-region="%s"' % key in dom, key
    # this run carries no 3-D block: every one of them says so and what produces it
    assert 'data-sound-empty="ground"' in dom
    assert "Not run yet" in dom
    assert "Run the 3-D check." in dom
    assert "about 2 minutes" not in dom
    assert "headless" not in dom
    assert "The field from above" in dom
_COLOUR_PROBE = """(function () {
  function values(selector, prop) {
    return Array.prototype.map.call(document.querySelectorAll(selector),
      function (el) { return getComputedStyle(el)[prop]; });
  }
  function unique(list) {
    var out = [];
    list.forEach(function (v) { if (out.indexOf(v) < 0) { out.push(v); } });
    return out;
  }
  var fills = values('[data-event="map"] .field-cell', 'fill');
  var strokes = values('[data-field="map"] [data-polar="horizontal"] .polar-series',
                       'stroke');
  var polarSwatches = values('[data-polar="legend"] .polar-swatch',
                             'backgroundColor');
  var tones = Array.prototype.map.call(
    document.querySelectorAll('[data-event="distance"] .legend-swatch'),
    function (sw) { return sw.getAttribute('data-tone'); });
  var probe = document.createElement('span');
  document.body.appendChild(probe);
  var distance = tones.map(function (tone) {
    probe.style.color = getComputedStyle(document.documentElement)
      .getPropertyValue('--' + tone).trim();
    return getComputedStyle(probe).color;
  });
  var root = document.documentElement;
  root.setAttribute('data-fills', fills.join(';'));
  root.setAttribute('data-fills-unique', unique(fills).join(';'));
  root.setAttribute('data-strokes', strokes.join(';'));
  root.setAttribute('data-strokes-unique', unique(strokes).join(';'));
  root.setAttribute('data-polar-swatches', polarSwatches.join(';'));
  root.setAttribute('data-distance', distance.join(';'));
}());"""


def _probe(dom: str, name: str) -> list[str]:
    found = re.search(r'%s="([^"]*)"' % re.escape(name), dom)
    assert found is not None, f"the probe wrote no {name}"
    return [part for part in found.group(1).split(";") if part]


def test_the_sound_tab_paints_every_band_and_series_a_different_colour(tmp_path):
    """Mockup 03: five bands, a colour per polar and two distance tones (HORN-253).

    Opacity is not a colour: the five map bands, the polar curves and the two
    distance series each compute to a different paint.  Before this change the
    bands shared one fill and the curves one stroke, and only their opacity
    differed, which reads as one band and one curve on the dark panel.
    """
    _skip_without_browser()
    page = _render_with(_view(), _COLOUR_PROBE, at_end=True)
    dom = _dom(page, tab="sound", budget=8000)

    fills = _probe(dom, "data-fills")
    assert len(fills) == 9                       # the sample event map's cells
    assert len(set(_probe(dom, "data-fills-unique"))) == 5

    strokes = _probe(dom, "data-strokes")
    assert len(strokes) == 6                     # one per band row in the plot
    assert len(set(strokes)) == len(strokes)
    assert len(set(_probe(dom, "data-strokes-unique"))) == len(strokes)
    swatches = _probe(dom, "data-polar-swatches")
    assert len(swatches) == 6
    assert set(swatches) == set(strokes)         # the key paints its curve's tone

    distance = _probe(dom, "data-distance")
    assert len(distance) == 2                    # on the ground, free-standing
    assert len(set(distance)) == 2


def test_the_sound_tokens_are_the_mockups_own_hex_values():
    """The five bands and the 63 Hz cyan and 125 Hz orange come from mockup 03."""
    css = (ROOT / "hornflow" / "viz" / "viewer" / "ui" / "app.css").read_text(
        encoding="utf-8")
    block = css.split(":root {", 1)[1].split("}", 1)[0]
    tokens = dict(re.findall(r"--([a-z0-9-]+):\s*(#[0-9A-Fa-f]{6})", block))
    assert [tokens[f"heat-{i}"].upper() for i in range(5)] == [
        "#E7A33E", "#B9863A", "#3F7F8F", "#2B5570", "#1E3550"]
    # The first curve is the mockup's 63 Hz cyan; the fourth is its 125 Hz
    # orange (the 32-point 50 to 200 Hz grid's nearest selected rows are 60
    # and 117 Hz, and the tone is the mockup's, not the row's exact frequency).
    assert tokens["polar-1"].upper() == "#4FC3E8"
    assert tokens["polar-4"].upper() == "#F2A33A"



def test_the_3d_check_card_prints_the_solver_progress():
    """HORN-258: a dispatched run shows how many band points it has solved.

    The card used to print only "Run 12345: in_progress", which cannot tell a run
    that is 2 points in from one that is 30 points in.  The host answers both
    calls with the run's own progress sentence and the card prints it.
    """
    _skip_without_browser()
    from dom_support import clicks

    script = """
(function () {
  window.confirm = function () { return true; };
  window.fetch = function (url, opts) {
    if (String(url).indexOf('/api/check3d') !== 0) {
      return Promise.resolve({ ok: false, status: 404, json: function () {
        return Promise.resolve({}); } });
    }
    var body = (opts && opts.method === 'POST')
      ? { started: true, state: 'in_progress',
          run: { databaseId: 12345, url: 'https://github.com/o/r/actions/runs/12345' },
          message: 'the 3-D check is running in CI.' }
      : { stage: { state: 'in_progress',
                   run: { databaseId: 12345, url: 'https://github.com/o/r/actions/runs/12345' },
                   message: 'run 12345: 12 of 32 points solved, 8 solving now.' } };
    return Promise.resolve({ ok: true, status: 200, json: function () {
      return Promise.resolve(body); } });
  };
}());
"""
    view = _view()
    view["host"] = "local"                    # the check card is a live-app card
    ref = _render_with(view, script)
    values, errors = clicks(
        ref, "sound",
        steps=[('[data-check3d-kind="stage"] button',
                "document.querySelector('[data-check3d=\"state\"]').textContent",
                "document.body.textContent.includes('12 of 32') ")])

    assert errors == []
    assert "12 of 32 points solved, 8 solving now." in values[0]
