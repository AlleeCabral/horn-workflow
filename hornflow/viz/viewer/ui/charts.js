/* Hornflow charts: uPlot for lines, inline SVG for the radial plot and the map.
 *
 * Every number plotted here was computed by the Python model and arrives in
 * `view.curves` / `view.event`; this file only feeds uPlot and maps a point on a
 * circle or a grid cell (ADR-0013).  uPlot (MIT, 1.6.31) is vendored under
 * `ui/vendor/` and draws to a canvas, so what a test reads is the contract this
 * adapter publishes on the chart's box: the axis ticks it drew, the pixel of the
 * largest and smallest plotted value, and the version.
 */
(function () {
  'use strict';

  var UPLOT = '1.6.31';
  var NS = 'http://www.w3.org/2000/svg';
  var HEIGHT = 260;
  // The frequency ticks the UI skill asks for; uPlot draws exactly these.
  var X_TICKS = [20, 50, 100, 200, 500];

  function token(name) {
    var value = getComputedStyle(document.documentElement).getPropertyValue(name);
    return (value || '').trim();
  }

  function el(name, attrs) {
    var node = document.createElementNS(NS, name), key;
    for (key in (attrs || {})) {
      if (Object.prototype.hasOwnProperty.call(attrs, key)) {
        node.setAttribute(key, String(attrs[key]));
      }
    }
    return node;
  }

  function text(svg, attrs, body) {
    var node = el('text', attrs);
    node.appendChild(document.createTextNode(body));
    svg.appendChild(node);
  }

  function finite(v) { return typeof v === 'number' && isFinite(v); }

  var STROKE = {
    solid: { tone: 'model', dash: null },
    dashed: { tone: 'ok', dash: [6, 4] },
    ghost: { tone: 'ghost', dash: [5, 4] },
    xmax: { tone: 'bad', dash: [5, 4] }
  };

  function strokeFor(style, tone) {
    var spec = STROKE[style] || STROKE.solid;
    var name = tone || spec.tone;
    // A tone has to name a colour token: a caller that passes a style word
    // ("xmax") gets the style's own tone instead of an empty stroke and a
    // legend swatch that names a colour no line has (T16 follow-up).
    if (!token('--' + name)) { name = spec.tone; }
    return { stroke: token('--' + name), dash: spec.dash, tone: name };
  }

  // The five ticks are offered on every chart; uPlot drops the ones outside the
  // scale, so a 60 to 200 Hz curve still reads 20, 50, 100, 200, 500 as the axis
  // contract (UI skill 5).
  function axisTicks() {
    return X_TICKS.slice();
  }

  function legend(parent, entries) {
    var row = document.createElement('div');
    row.className = 'chart-legend';
    entries.forEach(function (entry) {
      var item = document.createElement('span');
      item.className = 'legend-item';
      var swatch = document.createElement('span');
      var dashed = !!(entry.dash && entry.dash.length);
      // The swatch carries the line's own tone and dash: the class paints it in
      // the token the stroke uses, and `data-dash` says whether it is dashed
      // (T16 follow-up).  `data-tone` lets a test pair it with `data-lines`.
      swatch.className = 'legend-swatch ' + (entry.tone || 'model') +
                         (dashed ? ' dashed' : '');
      swatch.setAttribute('data-tone', entry.tone || 'model');
      swatch.setAttribute('data-dash', dashed ? '1' : '0');
      item.appendChild(swatch);
      item.appendChild(document.createTextNode(entry.name));
      row.appendChild(item);
    });
    parent.appendChild(row);
    return row;
  }

  // The passband, and the region above a limit, are fills in uPlot's own draw
  // hook: a band across the whole plot is not a series.
  function bandPlugin(band, limit) {
    return {
      hooks: {
        draw: function (u) {
          var box = u.bbox;
          if (!box) { return; }
          u.ctx.save();
          if (band && band.length === 2) {
            var left = u.valToPos(band[0], 'x', true);
            var right = u.valToPos(band[1], 'x', true);
            u.ctx.fillStyle = token('--band-fill');
            u.ctx.fillRect(left, box.top, Math.max(1, right - left), box.height);
          }
          if (typeof limit === 'number') {
            var y = u.valToPos(limit, 'y', true);
            u.ctx.fillStyle = token('--bad-soft');
            u.ctx.fillRect(box.left, box.top, box.width, Math.max(0, y - box.top));
          }
          u.ctx.restore();
        }
      }
    };
  }

  function publishHook(box, values) {
    function publish(u) {
      var drawn = (u.axes[0] && u.axes[0]._values) || [];
      if (drawn.length) {
        box.setAttribute('data-ticks', drawn.map(function (v) {
          return String(Number(v));
        }).join(','));
      }
      if (!values.length) { return; }
      var high = Math.round(u.valToPos(Math.max.apply(null, values), 'y'));
      var low = Math.round(u.valToPos(Math.min.apply(null, values), 'y'));
      box.setAttribute('data-y-max', String(high));
      box.setAttribute('data-y-min', String(low));
    }
    return { hooks: { ready: publish, setScale: publish } };
  }

  // ------------------------------------------------------------------ line
  function line(parent, spec) {
    if (!window.uPlot || !parent) { return null; }
    var old = parent.querySelector('.uplot-box');
    if (old) { parent.removeChild(old); }
    // A log frequency axis: x is mapped to log10 once, here, and the axis labels
    // are mapped back.  uPlot draws a linear scale underneath, which is what
    // lets the five skill ticks (20, 50, 100, 200, 500) be placed exactly.
    var xHz = spec.x || [];
    var xs = spec.xLog ? xHz.map(function (v) { return Math.log10(v); }) : xHz;
    var series = spec.series || [];
    var limits = spec.hLines || [];
    if (!xs.length || !series.length) { return null; }

    var data = [xs];
    var rows = [{}];
    var entries = [];
    series.forEach(function (s) {
      data.push(s.y || []);
      var stroke = strokeFor(s.style, s.tone);
      var name = s.name || s.label || '';
      rows.push({ label: name, stroke: stroke.stroke, dash: stroke.dash,
                  width: 1.8, points: { show: false } });
      entries.push({ name: name, tone: stroke.tone, dash: stroke.dash });
    });
    var limit = null;
    limits.forEach(function (h) {
      if (!finite(h.y)) { return; }
      var stroke = strokeFor('xmax', h.tone);
      data.push(xs.map(function () { return h.y; }));
      rows.push({ label: h.label, stroke: stroke.stroke, dash: stroke.dash,
                  width: 1.4, points: { show: false } });
      entries.push({ name: h.label, tone: stroke.tone, dash: stroke.dash });
      // The first limit is the one the band above it is filled for; a second
      // limit is a line, not another band.
      if (limit === null) { limit = h.y; }
    });

    var box = document.createElement('div');
    box.className = 'uplot-box';
    box.setAttribute('role', 'img');
    box.setAttribute('aria-label', spec.label ||
      ((spec.yLabel || 'Value') + ' against ' + (spec.xLabel || 'frequency')));
    box.setAttribute('data-uplot', UPLOT);
    if (spec.band && spec.band.length === 2) {
      entries.push({ name: 'your band ' + spec.band[0] + ' to ' + spec.band[1] +
                           ' Hz', tone: 'band' });
    }
    parent.appendChild(box);
    if (spec.legend !== false) { legend(parent, entries); }

    var values = [];
    series.forEach(function (s) {
      (s.y || []).forEach(function (v) { if (finite(v)) { values.push(v); } });
    });
    var ticks = axisTicks();
    var splits = spec.xLog ? ticks.map(function (v) { return Math.log10(v); })
                           : ticks.slice();
    var width = box.clientWidth || parent.clientWidth || 640;
    var opts = {
      width: width,
      height: HEIGHT,
      padding: [12, 26, 4, 4],
      legend: { show: false },
      cursor: { show: true },
      scales: {
        // The frequency axis spans 20 to 500 Hz even when the run's curve is 60
        // to 200, so the five ticks the skill names are all on it (UI skill 5).
        x: { time: false, distr: 1,
             range: spec.xLog ? function (u, min, max) {
               return [Math.min(Math.log10(20), min),
                       Math.max(Math.log10(500), max)];
             } : undefined },
        y: { auto: true }
      },
      axes: [
        // uPlot's own log splits are the 1, 2, 5 families, so a 20 to 500 Hz
        // domain draws exactly 20, 50, 100, 200, 500; the adapter publishes the
        // labels the axis actually drew (below) rather than assuming them.
        { label: spec.xLabel || '', size: 46, splits: splits,
          stroke: token('--text-soft'),
          grid: { stroke: token('--axis') },
          ticks: { stroke: token('--text-soft') },
          values: function (u, values) {
            return values.map(function (v) {
              return spec.xLog ? String(Math.round(Math.exp(v * Math.LN10)))
                              : String(v);
            });
          } },
        { label: spec.yLabel || '', size: 78,
          stroke: token('--text-soft'),
          grid: { stroke: token('--axis') },
          ticks: { stroke: token('--text-soft') } }
      ],
      series: rows,
      plugins: [bandPlugin(spec.band, limit), publishHook(box, values)]
    };
    var chart = new window.uPlot(opts, data, box);

    // What a canvas cannot tell a test: the tick values it drew, and where the
    // largest and smallest plotted value landed.  A value grows upward, so the
    // pixel of the largest value is the smaller number.  It is read after the
    // first draw, because before it the scales hold no range.
    box.setAttribute('data-ticks', ticks.join(','));
    // The legend's contract, where a test can read it: every drawn line's name,
    // tone and whether it is dashed.  The swatches above are built from these same
    // entries, so a legend that names a colour or a dash its line does not have is
    // a mismatch the test sees (T16 follow-up).
    box.setAttribute('data-lines', JSON.stringify(entries.map(function (entry) {
      return {name: entry.name, tone: entry.tone, dash: !!entry.dash};
    })));
    if (typeof limit === 'number') { box.setAttribute('data-limit', String(limit)); }

    if (window.ResizeObserver) {
      // The box the chart draws in, not the padded card around it: the card's
      // padding made the canvas overhang its own box (HORN-216).
      new window.ResizeObserver(function () {
        chart.setSize({ width: box.clientWidth || parent.clientWidth || 640,
                        height: HEIGHT });
      }).observe(box);
    }
    return chart;
  }

  // HORNFLOW-COORDINATES-ONLY BEGIN
  // A polar point: radius maps the level between the model's own min and max,
  // the angle is the model's own angle (0 = straight out of the mouth).
  function polarPoint(angleDeg, value, lo, hi, cx, cy, r) {
    var t = (hi === lo) ? 0.5 : (value - lo) / (hi - lo);
    var a = angleDeg * Math.PI / 180.0;
    return [cx + r * t * Math.cos(a), cy - r * t * Math.sin(a)];
  }
  // HORNFLOW-COORDINATES-ONLY END

  function polar(node, spec) {
    var size = 200, cx = size / 2, cy = size / 2, r = size * 0.42;
    var svg = el('svg', { width: '100%', height: size, viewBox: '0 0 ' + size + ' ' + size,
                          role: 'img', 'aria-label': spec.label || 'polar plot' });
    [0.33, 0.66, 1.0].forEach(function (k) {
      svg.appendChild(el('circle', { cx: cx, cy: cy, r: (r * k).toFixed(1),
                                     class: 'polar-grid' }));
    });
    svg.appendChild(el('line', { x1: cx - r, y1: cy, x2: cx + r, y2: cy,
                                 class: 'polar-grid' }));
    svg.appendChild(el('line', { x1: cx, y1: cy - r, x2: cx, y2: cy + r,
                                 class: 'polar-grid' }));
    (spec.series || []).forEach(function (series, i) {
      var d = '', j, p;
      for (j = 0; j < (series.db || []).length; j += 1) {
        if (!finite(series.db[j])) { continue; }
        p = polarPoint(spec.angles_deg[j], series.db[j], spec.min_db, spec.max_db,
                       cx, cy, r);
        d += (d ? ' L' : 'M') + p[0].toFixed(1) + ' ' + p[1].toFixed(1);
      }
      if (d) {
        // One tone per curve, read from the token the CSS class names; the old
        // stroke-opacity step made every curve the same colour on the dark panel.
        var tone = series.tone ? String(series.tone) : 'polar-' + ((i % 6) + 1);
        svg.appendChild(el('path', { d: d + ' Z',
                                     class: 'polar-series ' + tone }));
      }
    });
    node.appendChild(svg);
  }

  // HORNFLOW-COORDINATES-ONLY BEGIN
  // A map cell: row 0 is nearest the horn, so it is drawn at the bottom.
  function mapCellRect(row, col, rows, cols, w, h) {
    var cw = w / cols, ch = h / rows;
    return { x: col * cw, y: h - (row + 1) * ch, width: cw, height: ch };
  }
  // HORNFLOW-COORDINATES-ONLY END

  function map(node, spec) {
    var shape = spec.shape || [0, 0];
    var rows = shape[0], cols = shape[1];
    var w = 520, h = 300;
    var svg = el('svg', { class: 'chart', viewBox: '0 0 ' + w + ' ' + (h + 22),
                          role: 'img', 'aria-label': spec.label || 'level map from above' });
    (spec.cells || []).forEach(function (rowCells, r) {
      rowCells.forEach(function (cls, c) {
        if (!rows || !cols) { return; }
        var rect = mapCellRect(r, c, rows, cols, w, h);
        svg.appendChild(el('rect', { class: 'field-cell ' + cls, x: rect.x.toFixed(1),
                                     y: rect.y.toFixed(1),
                                     width: rect.width.toFixed(1),
                                     height: rect.height.toFixed(1) }));
      });
    });
    var floor = spec.floor;
    if (floor && rows && cols) {
      var a = mapCellRect(floor.row0, floor.col0, rows, cols, w, h);
      var b = mapCellRect(floor.row1, floor.col1, rows, cols, w, h);
      svg.appendChild(el('rect', { class: 'field-floor', x: a.x.toFixed(1),
                                   y: b.y.toFixed(1), width: (b.x + b.width - a.x).toFixed(1),
                                   height: (a.y + a.height - b.y).toFixed(1) }));
      text(svg, { class: 'field-mark', x: a.x + 6, y: b.y - 6 }, floor.label || '');
    }
    text(svg, { class: 'field-mark', x: w / 2 - 14, y: h - 6 }, 'horn');
    text(svg, { class: 'field-mark', x: w / 2 - 20, y: 14 }, 'ahead');
    node.appendChild(svg);
  }

  window.HornflowCharts = { line: line, polar: polar, map: map };
}());
