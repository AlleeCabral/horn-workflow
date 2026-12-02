/* Hornflow charts: inline SVG, no build step, no physics.
 *
 * Every number plotted here was computed by the Python model and arrives in
 * `view.curves` / `view.headline`; this file only maps values to pixels
 * (ADR-0013).  The coordinate mapping below is the one place arithmetic is
 * allowed, and it is marked so the static test can whitelist exactly it.
 */
(function () {
  'use strict';

  var NS = 'http://www.w3.org/2000/svg';
  var W = 640, H = 260, LEFT = 46, RIGHT = 12, TOP = 14, BOTTOM = 30;

  // HORNFLOW-COORDINATES-ONLY BEGIN
  // value -> pixel.  Log x is allowed because a log axis is a coordinate map,
  // not a physical quantity.
  function xToPx(v, lo, hi, log, a, b) {
    var t;
    if (log) {
      var l0 = Math.log10(lo), l1 = Math.log10(hi);
      t = (l1 === l0) ? 0.5 : (Math.log10(v) - l0) / (l1 - l0);
    } else {
      t = (hi === lo) ? 0.5 : (v - lo) / (hi - lo);
    }
    return a + t * (b - a);
  }

  // A value grows upwards on screen, so the low end of the range is the bottom
  // edge (a) and the high end is the top (b).  Every caller passes them that way;
  // the old form, `b - t*(b-a)`, put the lowest value at the top and drew every
  // chart upside down (whole-phase review, item 1).
  function yToPx(v, lo, hi, a, b) {
    var t = (hi === lo) ? 0.5 : (v - lo) / (hi - lo);
    return a + t * (b - a);
  }

  // Tick positions for a linear or a log axis.
  function ticks(lo, hi, n, log) {
    var out = [], i, t;
    if (log && lo > 0) {
      var l0 = Math.log10(lo), l1 = Math.log10(hi);
      for (i = 0; i <= n; i += 1) {
        t = l0 + (l1 - l0) * (i / n);
        out.push(Math.exp(Math.LN10 * t));
      }
      return out;
    }
    for (i = 0; i <= n; i += 1) { out.push(lo + (hi - lo) * (i / n)); }
    return out;
  }
  // HORNFLOW-COORDINATES-ONLY END

  function el(name, attrs) {
    var node = document.createElementNS(NS, name), key;
    for (key in (attrs || {})) {
      if (Object.prototype.hasOwnProperty.call(attrs, key)) {
        node.setAttribute(key, String(attrs[key]));
      }
    }
    return node;
  }

  function finite(v) { return typeof v === 'number' && isFinite(v); }

  function extent(series, key) {
    var lo = null, hi = null, i, j, v;
    for (i = 0; i < series.length; i += 1) {
      var y = series[i][key] || [];
      for (j = 0; j < y.length; j += 1) {
        v = y[j];
        if (!finite(v)) { continue; }
        if (lo === null || v < lo) { lo = v; }
        if (hi === null || v > hi) { hi = v; }
      }
    }
    return [lo, hi];
  }


  function pathFor(x, y, xlo, xhi, ylo, yhi, log) {
    var d = '', started = false, i, px, py;
    for (i = 0; i < x.length; i += 1) {
      if (!finite(x[i]) || !finite(y[i])) { started = false; continue; }
      px = xToPx(x[i], xlo, xhi, log, LEFT, W - RIGHT);
      py = yToPx(y[i], ylo, yhi, H - BOTTOM, TOP);
      d += (started ? ' L' : ' M') + px.toFixed(1) + ' ' + py.toFixed(1);
      started = true;
    }
    return d;
  }

  function text(svg, attrs, body) {
    var node = el('text', attrs);
    node.textContent = body;
    svg.appendChild(node);
    return node;
  }

  function line(parent, spec) {
    spec = spec || {};
    var x = spec.x || [];
    var series = spec.series || [];
    var log = !!spec.xLog;
    var svg = el('svg', { class: 'chart', viewBox: '0 0 ' + W + ' ' + H,
                          role: 'img',
                          'aria-label': ((spec.yLabel || 'chart') + ' vs ' +
                                         (spec.xLabel || 'frequency')) });
    var xlo = x.length ? x[0] : 0, xhi = x.length ? x[x.length - 1] : 1;
    var ye = extent(series.concat([{ y: (spec.hLines || []).map(function (l) {
      return l.y;
    }) }]), 'y');
    var ylo = ye[0], yhi = ye[1];
    var pad = (yhi - ylo) * 0.08 || 1;
    ylo -= pad;
    yhi += pad;

    if (spec.band && x.length) {
      var b0 = xToPx(spec.band[0], xlo, xhi, log, LEFT, W - RIGHT);
      var b1 = xToPx(spec.band[1], xlo, xhi, log, LEFT, W - RIGHT);
      svg.appendChild(el('rect', { class: 'chart-band', x: Math.min(b0, b1),
                                   y: TOP, width: Math.abs(b1 - b0),
                                   height: H - TOP - BOTTOM }));
    }

    svg.appendChild(el('line', { class: 'chart-axis', x1: LEFT, y1: H - BOTTOM,
                                 x2: W - RIGHT, y2: H - BOTTOM }));
    svg.appendChild(el('line', { class: 'chart-axis', x1: LEFT, y1: TOP,
                                 x2: LEFT, y2: H - BOTTOM }));

    ticks(xlo, xhi, 4, log).forEach(function (v) {
      var px = xToPx(v, xlo, xhi, log, LEFT, W - RIGHT);
      svg.appendChild(el('line', { class: 'chart-tick', x1: px,
                                   y1: H - BOTTOM, x2: px, y2: H - BOTTOM + 4 }));
      text(svg, { class: 'chart-label', x: px, y: H - BOTTOM + 16,
                  'text-anchor': 'middle' },
           v >= 100 ? Math.round(v) : v.toFixed(0));
    });

    ticks(ylo, yhi, 4, false).forEach(function (v) {
      var py = yToPx(v, ylo, yhi, H - BOTTOM, TOP);
      svg.appendChild(el('line', { class: 'chart-tick', x1: LEFT - 4, y1: py,
                                   x2: LEFT, y2: py }));
      text(svg, { class: 'chart-label', x: LEFT - 6, y: py + 3,
                  'text-anchor': 'end' }, v.toFixed(0));
    });

    (spec.hLines || []).forEach(function (h) {
      if (!finite(h.y)) { return; }
      var py = yToPx(h.y, ylo, yhi, H - BOTTOM, TOP);
      svg.appendChild(el('line', { class: 'chart-hline ' + (h.tone || ''),
                                   x1: LEFT, y1: py, x2: W - RIGHT, y2: py }));
      text(svg, { class: 'chart-label', x: W - RIGHT, y: py - 4,
                  'text-anchor': 'end' }, h.label || '');
    });

    // Axis titles come from the page, never from a unit guessed here.
    if (spec.xLabel) {
      text(svg, { class: 'chart-axis-label', x: W - RIGHT, y: H - 4,
                  'text-anchor': 'end' }, spec.xLabel);
    }
    if (spec.yLabel) {
      text(svg, { class: 'chart-axis-label', x: LEFT, y: 10,
                  'text-anchor': 'start' }, spec.yLabel);
    }

    series.forEach(function (s) {
      var d = pathFor(x, s.y || [], xlo, xhi, ylo, yhi, log);
      if (!d) { return; }
      var path = el('path', { class: 'chart-line ' + (s.style || 'solid') + ' ' +
                                      (s.tone || 'model'),
                              d: d, fill: 'none' });
      var title = el('title');
      title.textContent = s.name || '';
      path.appendChild(title);
      svg.appendChild(path);
    });

    if (parent) { parent.appendChild(svg); }
    return svg;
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
        svg.appendChild(el('path', { d: d + ' Z', class: 'polar-series',
                                     'stroke-opacity': (1 - 0.12 * i).toFixed(2) }));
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
