"""Charts on uPlot (Phase UI T2, HORN-183).

uPlot (MIT, 1.6.31) is vendored under ``ui/vendor/`` and draws to a canvas, so
the browser cannot hand a test a path or a pixel.  The adapter publishes the
contract on the chart's box instead: the ticks it drew, the pixel of the largest
and the smallest value it plotted (a value grows upward, so the largest has the
smaller pixel) and the version; the legend it builds in the DOM names every
series.  The radial plot and the field map stay inline SVG: uPlot has neither.

Run:  python3 -m pytest tests/test_charts_uplot.py -q
"""

from __future__ import annotations

import json
import re
import sys
from html import unescape
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from hornflow.app import view as V                                          # noqa: E402
from dom_support import (dom as _dom, render as _render,                    # noqa: E402
                         render_with as _render_with,
                         skip_unless_available as _skip_without_browser)

UI = ROOT / "hornflow" / "viz" / "viewer" / "ui"
SHELL = ROOT / "hornflow" / "viz" / "viewer" / "index.html"
FIXED_NOW = "2026-10-03T00:00:00+00:00"


def test_the_vendored_copy_is_uplot_1_6_31_mit():
    vendor = UI / "vendor"
    script = (vendor / "uPlot.iife.min.js").read_text(encoding="utf-8")
    assert script.startswith("/*! https://github.com/leeoniya/uPlot (v1.6.31)")
    assert "uPlot" in script
    assert (vendor / "uPlot.min.css").is_file()
    note = (vendor / "README.md").read_text(encoding="utf-8")
    assert "1.6.31" in note and "MIT" in note
    adapter = (UI / "charts.js").read_text(encoding="utf-8")
    assert "var UPLOT = '1.6.31';" in adapter
    assert "v1.6.31" in note or "1.6.31" in note


def test_the_shell_loads_uplot_before_the_adapter():
    html = SHELL.read_text(encoding="utf-8")
    assert html.index("ui/vendor/uPlot.min.css") < html.index("ui/app.css")
    assert html.index("ui/vendor/uPlot.iife.min.js") < html.index("ui/charts.js")


def _bench_view(pipeline_run):
    state = json.loads((pipeline_run / "state.json").read_text(encoding="utf-8"))
    return V.build_view(state, run_dir=pipeline_run, host="local", now=FIXED_NOW)


_PAGES: dict = {}


def _page(tmp_path, view, tab="bench"):
    """One rendered page per tab, shared by this module's tests.

    A page costs seconds (the GLB parse and the layout), and these tests read the
    same run's charts: the first render answers all of them.
    """
    if tab not in _PAGES:
        _PAGES[tab] = _dom(_render(view), tab=tab, budget=8000, width=1280)
    return _PAGES[tab]


def test_the_level_chart_puts_the_largest_value_above_the_smallest(
        tmp_path, pipeline_run):
    _skip_without_browser()
    view = _bench_view(pipeline_run)
    values = view["curves"]["spl_db"]
    assert max(values) > min(values)

    dom = _page(tmp_path, view)

    boxes = re.findall(r'<div class="uplot-box"[^>]*>', dom)
    assert boxes, "no uPlot chart on the page"
    level = next(b for b in boxes if "data-y-max" in b)
    top = int(re.search(r'data-y-max="(-?\d+)"', level).group(1))
    bottom = int(re.search(r'data-y-min="(-?\d+)"', level).group(1))
    assert top < bottom, (top, bottom)


def test_every_legend_swatch_carries_its_lines_colour_and_dash(tmp_path, pipeline_run):
    """Each entry is drawn like its line: same tone token, same dash (HORN-204).

    The adapter publishes what it handed uPlot (``data-lines``: each line's name,
    tone and whether it is dashed) and builds the swatch from the same entry, so
    a legend that names a colour or a dash its line does not have is a mismatch
    here; the probe then reads the painted colour back out of the page.
    """
    _skip_without_browser()
    page = _render_with(_bench_view(pipeline_run), _LEGEND_PROBE, at_end=True)
    dom = _dom(page, tab="bench", budget=8000, width=1280)

    drawn = [entry for block in re.findall(r'data-lines="([^"]+)"', dom)
             for entry in json.loads(unescape(block))]
    painted = re.search(r'data-legend-probe="([^"]*)"', dom)
    assert painted is not None, "the probe did not run"
    swatches = [part.split("|") for part in painted.group(1).split(";") if part]
    assert drawn and len(swatches) == len(drawn), (drawn, swatches)

    for entry, (tone, wanted, colour, image, dashed) in zip(drawn, swatches):
        assert tone == entry["tone"], (tone, entry)
        assert (dashed == "1") is bool(entry["dash"]), (entry, dashed)
        if entry["tone"] == "band":
            continue          # a band is a fill, not a line
        # a solid entry is painted in its tone; a dashed one repeats that tone as
        # the gaps of its dash, so the colour has to come out of one or the other
        ink = image if dashed == "1" else colour
        assert wanted in ink, (entry, ink, wanted)


_LEGEND_PROBE = """(function () {
  var root = document.documentElement;
  var probe = document.createElement('span');
  probe.className = 'offscreen';
  document.body.appendChild(probe);
  var out = [];
  var items = document.querySelectorAll('.chart-legend .legend-item');
  Array.prototype.forEach.call(items, function (item) {
    var sw = item.querySelector('.legend-swatch');
    var tone = sw.getAttribute('data-tone');
    // The token the line is stroked with, as the browser paints it.
    probe.style.color = getComputedStyle(root).getPropertyValue('--' + tone).trim();
    var wanted = getComputedStyle(probe).color;
    var style = getComputedStyle(sw);
    out.push([tone, wanted, style.backgroundColor, style.backgroundImage,
              style.backgroundImage === 'none' ? '0' : '1'].join('|'));
  });
  root.setAttribute('data-legend-probe', out.join(';'));
}());"""


def test_the_log_axis_offers_the_five_ticks_and_y_has_its_unit(tmp_path, pipeline_run):
    _skip_without_browser()
    dom = _page(tmp_path, _bench_view(pipeline_run))

    level = next(b for b in re.findall(r'<div class="uplot-box"[^>]*>', dom)
                 if "data-ticks" in b)
    assert re.search(r'data-ticks="20,50,100,200,500"', level), level
    assert "Level (dB)" in dom          # the y axis label, from the caller
    assert "Frequency (Hz)" in dom      # the x axis label


def test_every_series_and_the_xmax_limit_have_a_legend_entry(tmp_path, pipeline_run):
    _skip_without_browser()
    dom = _page(tmp_path, _bench_view(pipeline_run))

    legend = re.findall(r'<div class="chart-legend"[^>]*>(.*?)</div>', dom, re.S)
    assert legend, "no legend under the chart"
    names = []
    for block in legend:
        # two shapes: swatch span then a text node (the adapter), or swatch span
        # then the name in its own span (bench's own legend)
        names += [m.strip() for m in
                  re.findall(r'<span class="legend-item">(?:<span[^>]*></span>)'
                             r'(?:<span>)?([^<]+)', block)]
    # a static page has the saved run only; the live curve appears with the first
    # preview answer, so the legend names whatever was drawn
    for expected in ("ghost: the run as saved", "with high-pass", "without the high-pass"):
        assert expected in names, names
    assert any("Xmax" in name for name in names), names
    assert any(name.startswith("your band") for name in names), names

    travel = next(b for b in re.findall(r'<div class="uplot-box"[^>]*>', dom)
                  if "data-limit" in b)
    xmax = float(re.search(r'data-limit="([\d.]+)"', travel).group(1))
    assert xmax == pytest.approx(
        float(_bench_view(pipeline_run)["curves"]["xmax_one_way_peak_mm"]))


# The chart's box, its canvas and the canvas height, measured in the browser.
# A canvas cannot report its own size to a DOM dump any other way.
_CHART_FIT_PROBE = """(function () {
  var box = document.querySelector('#pane-bench .chart-box .uplot-box');
  var canvas = box && box.querySelector('canvas');
  var root = document.documentElement;
  root.setAttribute('data-chart-fit', [
    box ? Math.round(box.getBoundingClientRect().width) : '',
    canvas ? Math.round(canvas.getBoundingClientRect().width) : '',
    canvas ? Math.round(canvas.getBoundingClientRect().height) : ''
  ].join('|'));
}());"""


def test_the_level_chart_is_drawn_inside_its_box_at_the_working_width(pipeline_run):
    """The chart is sized from the box it draws in, not from the padded card.

    The card pads its content by 14 px a side, and ``line()`` took its width from
    that padded parent, so the canvas overhung its own box by the padding and the
    plot's right edge sat on the card's frame.  The same probe answers the
    question that opened this task: a chart built for a pane that is not on
    screen keeps a size, because an inactive pane is hidden by visibility and
    keeps its layout (HORN-216).
    """
    _skip_without_browser()
    view = _bench_view(pipeline_run)
    widths = {}
    for width in (1280, 1440):
        dom = _dom(_render_with(view, _CHART_FIT_PROBE, at_end=True), tab="bench",
                   budget=8000, width=width)
        fit = re.search(r'data-chart-fit="([^"]*)"', dom)
        assert fit is not None, "the chart probe did not run"
        box, canvas, height = (int(part) for part in fit.group(1).split("|"))
        assert box > 0 and height > 0, (width, box, canvas, height)
        assert abs(canvas - box) <= 1, ("the canvas overhangs its box", width, box, canvas)
        widths[width] = canvas
    # The Bench keeps the mockup's 1440 px working width at every window (HORN-247,
    # as Build does), so the chart is the same width at both and never overhangs.
    assert widths[1440] == widths[1280], widths
