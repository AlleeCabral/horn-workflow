/* The bend editor on the Viewer tab (Phase 2 Task 2.6).
 *
 * It draws the path the model hands it and posts a path back; every number on
 * screen (the live checks, the risk band and its thresholds, the panels and the
 * mass) comes from `/api/bend/preview`, never from arithmetic here (ADR-0013).
 * The only geometry this file does is placing a drag handle at a point the model
 * sent, which the static test allows and pins.
 */
(function () {
  'use strict';

  var DEBOUNCE_MS = 150;

  var el = window.HornflowDom.el;

  var fmt = window.HornflowDom.fmt;

  function num(v, fallback) {
    var n = Number(v);
    return (v === null || v === undefined || v !== v || !isFinite(n)) ? fallback : n;
  }

  var post = window.HornflowDom.post;

  var state = {
    view: null,
    runId: null,
    length: 0,
    tail: 0,         // the straight run after the last bend, in metres
    bends: [],       // {angle, radius, plane, leg_before}: the model's own rows
    selected: 0,
    report: null,
    error: null,
    seq: 0,          // the ask whose answer is allowed on screen
    timer: null,
    scene: null,     // the GLB mounted for the current preview
    handles: [],
    side: true,      // the 2-D side view is the main view; 3-D is one click away
    dims: true       // the dimension lines, until the owner hides them
  };

  // ---------------------------------------------------------------- the path
  // The rows are the server's (`view.bend.bends`, `/api/bend/preview`): a leg
  // before each bend, the signed angle, the radius and the plane.  Nothing here
  // works out a radius or an angle; a drag edits one of these numbers.
  function applyRows(rows, tail, length) {
    state.bends = (rows || []).map(function (row) {
      return {angle: num(row.angle_deg, 0),
              radius: num(row.radius_m, 0.3),
              plane: num(row.plane_deg, 0),
              leg_before: num(row.leg_before_m, 0)};
    });
    state.tail = num(tail, 0);
    state.length = num(length, state.length);
    state.selected = 0;
  }

  function toSpec() {
    var parts = [];
    state.bends.forEach(function (b) {
      parts.push({leg_m: Math.max(0, b.leg_before)});
      parts.push({radius_m: b.radius, angle_deg: b.angle, plane_deg: b.plane});
    });
    parts.push({leg_m: Math.max(0, state.tail)});
    return {parts: parts, length_m: state.length};
  }


  // ---------------------------------------------------------------- the panels
  function pane() { return document.getElementById('pane-viewer'); }

  // ------------------------------------------------------------- the side view
  // A 2-D picture of the path the model already measured (mockup 02, task 0.5):
  // the duct outline, the centreline, the selected bend's handle and the outside
  // box.  The browser scales points into the SVG; it works out no dimension.
  function svgEl(tag, attrs) {
    var node = document.createElementNS('http://www.w3.org/2000/svg', tag), key;
    for (key in (attrs || {})) {
      if (Object.prototype.hasOwnProperty.call(attrs, key)) {
        node.setAttribute(key, attrs[key]);
      }
    }
    return node;
  }

  // ------------------------------------------------------------- the drawing
  // One 2-D picture of the duct the model measured (mockup 02, HORN-188): the
  // channel as the band between the two walls, the centre path dashed, the bend as
  // an orange arc with its handle, the dimension lines and the sizes, the driver,
  // and the mouth with its size.  Every number here is the model's; this file
  // places points and formats labels, nothing more.
  //
  // The drawing is laid out in pixels, not in metres: one user unit is one pixel, so
  // the text keeps the mockup's size (15 px, the panel's own text) at every window
  // width and never scales with the picture (HORN-188).
  var TEXT_PX = 15;
  // The right margin holds the height dimension, whose number is centred ON its
  // line: half of "0.91 m tall in this view" at 15 px is about 97 px, plus the 18 px
  // the line stands off the box (HORN-188).
  var MARGIN = { left: 12, right: 132, top: 26, bottom: 44 };

  // An estimate of a label's width at the fixed text size: it keeps a label inside
  // the picture and breaks a dimension line behind its number.
  function textWidth(body) {
    return String(body).length * TEXT_PX * 0.56;
  }

  function scaleOf(model, width, height) {
    var box = model.box_m || [1, 1], origin = model.box_origin || [0, 0];
    var usableW = Math.max(60, (width || 480) - MARGIN.left - MARGIN.right);
    var usableH = Math.max(60, (height || 320) - MARGIN.top - MARGIN.bottom);
    var scale = Math.min(usableW / box[0], usableH / box[1]);
    var drawnW = box[0] * scale, drawnH = box[1] * scale;
    var left = MARGIN.left + (usableW - drawnW) / 2;
    var top = MARGIN.top + (usableH - drawnH) / 2;
    return { box: box, origin: origin, scale: scale,
             width: Math.max(1, width || 480), height: Math.max(1, height || 320),
             X: function (x) { return left + (x - origin[0]) * scale; },
             // y grows downward in an SVG and upward in the drawing
             Y: function (y) { return top + (origin[1] + box[1] - y) * scale; } };
  }

  function pointsOf(scale, list) {
    return (list || []).map(function (p) {
      return scale.X(p[0]) + ',' + scale.Y(p[1]);
    }).join(' ');
  }

  function pathOf(scale, list) {
    return (list || []).map(function (p, index) {
      return (index ? 'L' : 'M') + scale.X(p[0]) + ' ' + scale.Y(p[1]);
    }).join(' ') + ' Z';
  }

  function caption(scale, x, y, body, cls, anchor) {
    var node = svgEl('text', { class: cls, x: x, y: y });
    if (anchor) { node.setAttribute('text-anchor', anchor); }
    node.appendChild(document.createTextNode(body));
    return node;
  }

  // A label kept inside the picture: its width is estimated from its characters at
  // the fixed text size, so the placement flips before the text can leave the box.
  function fitsLeft(x, body, pad) {
    return x - textWidth(body) >= (pad || 6);
  }

  // The two dimensions the picture can measure, in pixels at the fixed text size.
  // Each number sits ON its own line and the line breaks where the text passes
  // through it, so a dimension reads as one line with its size in the middle of it,
  // not as a size parked beside a line (HORN-188).
  //
  // Both are the picture's own extent in the plane the path turns in, so both say
  // "in this view".  The outside size names all three of its own numbers in the
  // caption over the picture, and its height is the axis this view does not show:
  // the drawing's height and the outside height measure different things and are
  // never printed under the same word.
  function dimensions(scale, size) {
    var origin = scale.origin, box = scale.box;
    var off = 18, tick = 6;
    var out = [];
    var labels = size.labels || {};

    var widthText = labels.width || '';
    var width = svgEl('g', { class: 'bend-dim', 'data-dim': 'width' });
    var y = Math.min(scale.height - MARGIN.bottom / 2,
                     scale.Y(origin[1]) + off + TEXT_PX);
    var x1 = scale.X(origin[0]), x2 = scale.X(origin[0] + box[0]);
    var mid = (x1 + x2) / 2, gap = textWidth(widthText) / 2 + 6;
    [[x1, mid - gap], [mid + gap, x2]].forEach(function (span) {
      if (span[1] > span[0]) {
        width.appendChild(svgEl('line', { class: 'bend-dim-line',
                                          x1: span[0], y1: y,
                                          x2: span[1], y2: y }));
      }
    });
    [x1, x2].forEach(function (tickX) {
      width.appendChild(svgEl('line', { class: 'bend-dim-line',
                                        x1: tickX, y1: y - tick,
                                        x2: tickX, y2: y + tick }));
    });
    width.appendChild(caption(scale, mid, y + TEXT_PX / 3, widthText,
                              'bend-dim-label', 'middle'));
    out.push(width);

    var heightText = labels.height || '';
    var height = svgEl('g', { class: 'bend-dim', 'data-dim': 'height' });
    var x = scale.X(origin[0] + box[0]) + off;
    var top = scale.Y(origin[1] + box[1]), bottom = scale.Y(origin[1]);
    var middle = (top + bottom) / 2, vGap = TEXT_PX / 2 + 4;
    [[top, middle - vGap], [middle + vGap, bottom]].forEach(function (span) {
      if (span[1] > span[0]) {
        height.appendChild(svgEl('line', { class: 'bend-dim-line',
                                          x1: x, y1: span[0],
                                          x2: x, y2: span[1] }));
      }
    });
    [top, bottom].forEach(function (lineY) {
      height.appendChild(svgEl('line', { class: 'bend-dim-line',
                                        x1: x - tick, y1: lineY,
                                        x2: x + tick, y2: lineY }));
    });
    height.appendChild(caption(scale, x, middle + TEXT_PX / 3, heightText,
                               'bend-dim-label', 'middle'));
    out.push(height);
    return out;
  }

  function sideView(model, width, height) {
    if (!model || !model.centreline || !model.centreline.length) { return null; }
    var scale = scaleOf(model, width, height);
    var svg = svgEl('svg', { class: 'bend-side', 'data-side-view': model.plane,
                             viewBox: '0 0 ' + scale.width + ' ' + scale.height,
                             width: scale.width, height: scale.height,
                             role: 'img',
                             'aria-label': 'Side view of the duct, its bend and its sizes' });
    svg.appendChild(svgEl('rect', {
      class: 'bend-side-frame', x: scale.X(scale.origin[0]),
      y: scale.Y(scale.origin[1] + scale.box[1]),
      width: scale.box[0] * scale.scale, height: scale.box[1] * scale.scale
    }));
    // The channel is the band between the walls, as the mockup draws it: one path
    // along the outer wall and back along the inner one, filled even-odd so the
    // space the duct does not occupy stays open.  Where the walls cross, the fill
    // closes at the pinch, which is what the body does (HORN-188).
    if (model.channel && model.channel.length) {
      svg.appendChild(svgEl('path', { class: 'bend-channel', 'data-channel': 'band',
                                      'fill-rule': 'evenodd',
                                      d: pathOf(scale, model.channel) }));
    } else if (model.outline) {
      svg.appendChild(svgEl('polygon', { class: 'bend-channel', 'data-channel': 'band',
                                         points: pointsOf(scale, model.outline) }));
    }
    if (model.outer) {
      svg.appendChild(svgEl('polyline', { class: 'bend-wall', 'data-wall': 'outer',
                                          points: pointsOf(scale, model.outer) }));
    }
    if (model.inner) {
      svg.appendChild(svgEl('polyline', { class: 'bend-wall', 'data-wall': 'inner',
                                          points: pointsOf(scale, model.inner) }));
    }
    svg.appendChild(svgEl('polyline', { class: 'bend-centre',
                                        'data-centre': 'path',
                                        points: pointsOf(scale, model.centreline) }));
    (model.bends || []).forEach(function (bend) {
      svg.appendChild(svgEl('polyline', { class: 'bend-arc',
                                          'data-bend': String(bend.index),
                                          points: pointsOf(scale, bend.arc) }));
      var handle = bend.handle;
      if (!handle) { return; }
      var node = svgEl('circle', { class: 'bend-handle',
                                   'data-handle': String(bend.index),
                                   cx: scale.X(handle[0]), cy: scale.Y(handle[1]),
                                   r: 9 });
      node.addEventListener('wheel', function (event) {
        event.preventDefault();
        var row = state.bends[bend.index - 1];
        if (!row) { return; }
        var step = event.deltaY > 0 ? 0.01 : -0.01;
        row.radius = Math.min(1.0, Math.max(0.05, row.radius + step));
        ask();
      });
      svg.appendChild(node);
      // The label goes above the bend and to the left of the handle, as the mockup
      // draws it: the band is empty there, while the right of the handle runs into
      // the outer wall.  It flips to the right only when the left has no room.
      var labelX = scale.X(handle[0]) - 14;
      var spot = fitsLeft(labelX, bend.label, 8)
        ? { x: labelX, anchor: 'end' }
        : { x: Math.min(scale.X(handle[0]) + 14,
                       scale.width - textWidth(bend.label) - 6),
            anchor: 'start' };
      var above = scale.Y(handle[1]) - 14;
      svg.appendChild(caption(scale, spot.x, Math.max(TEXT_PX, above), bend.label,
                              'bend-arc-label', spot.anchor));
    });
    if (model.driver) {
      svg.appendChild(svgEl('polygon', { class: 'bend-driver',
                                         'data-driver': 'box',
                                         points: pointsOf(scale, model.driver.box) }));
      var corner = model.driver.box[1];
      // The label sits above the driver's box, not under it: the width dimension
      // owns the row under the picture, and a narrow drawing puts the two in the
      // same place.  The JBL J fold is 0.98 m wide in view, and its "driver" landed
      // on "0.98 m wide in this view" (HORN-209).
      var top = Math.min.apply(null, model.driver.box.map(function (point) {
        return scale.Y(point[1]);
      }));
      svg.appendChild(caption(scale, scale.X(corner[0]),
                              Math.max(TEXT_PX, top - 6),
                              model.driver.label, 'bend-label', 'middle'));
    }
    if (model.mouth) {
      var mouth = (model.mouth.label + ' ' + (model.mouth.size_text || '')).trim();
      var fits = scale.X(model.mouth.at[0]) + mouth.length * TEXT_PX * 0.28;
      var placed = fits <= scale.width - 6 ? 'middle' : 'end';
      svg.appendChild(caption(scale, Math.min(scale.width - 6, scale.X(model.mouth.at[0])),
                              Math.min(scale.height - 4, scale.Y(model.mouth.at[1]) + TEXT_PX),
                              mouth, 'bend-label', placed));
    }
    // The dimensions go on last: a number on its own line crosses the picture's
    // edge, and the channel's fill would cover it if the picture were painted over
    // it (HORN-188).
    if (model.size) {
      dimensions(scale, model.size).forEach(function (node) {
        svg.appendChild(node);
      });
    }
    return svg;
  }

  function paintSide() {
    var host = document.getElementById('view');
    if (!host) { return; }
    var old = host.querySelector('.bend-side-wrap');
    if (old) { old.parentNode.removeChild(old); }
    var oldHint = host.querySelector('.bend-hint');
    if (oldHint) { oldHint.parentNode.removeChild(oldHint); }
    var model = ((state.view || {}).bend || {}).side_view;
    var wrap = el('div', { class: 'bend-side-wrap' }, []);
    host.appendChild(wrap);
    // The wrap is the drawing's own pixel box (the CSS inset does the padding), so
    // the picture is laid out in the space it really has: that is what keeps the
    // text at its size and every label inside the box at any width (HORN-188).
    var svg = sideView(model, wrap.clientWidth, wrap.clientHeight);
    if (svg) { wrap.appendChild(svg); }
    host.classList.toggle('bend-side-on', state.side === true && svg !== null);
    host.classList.toggle('bend-dims-off', state.dims === false);
    // The caption over the picture is the model's both-sizes string.  It is written
    // here, with the drawing, so a paint of the tab cannot leave it behind (HORN-188).
    var info = document.getElementById('info');
    if (info) {
      // The fold's outside size belongs to a folded design: a straight horn's
      // numbers are its own block's, printed beside the 3-D picture (HORN-244).
      info.textContent = (svg && model.size && state.folded !== false
        ? (model.size.caption || model.size.outside_text || '')
        : '');
    }
    if (model && model.hint && state.side === true) {
      // The hint belongs to the whole view, under the drawing, not to the drawing's
      // own box: it must not push a label out of it.  It is the side drawing's own
      // sentence (the orange handle), so the 3-D picture does not carry it.
      host.appendChild(el('p', { class: 'bend-hint', 'data-hint': 'drawing',
                                 text: model.hint }));
    }
  }

  // A window that changes size changes the drawing's box; the 3-D scene is resized
  // by the page, the 2-D picture is redrawn here.
  if (typeof window !== 'undefined' && window.addEventListener) {
    window.addEventListener('resize', function () {
      if (state.side === true) { paintSide(); }
    });
  }

  function toolbar() {
    var bar = el('div', { class: 'bend-toolbar', role: 'toolbar',
                          'aria-label': 'View tools' }, []);
    var edit = el('button', { class: 'btn', type: 'button', text: 'Edit bends',
                              'aria-pressed': (state.side ? 'true' : 'false'),
                              id: 'bend-edit' });
    edit.addEventListener('click', function () {
      edit.setAttribute('aria-pressed',
                        edit.getAttribute('aria-pressed') === 'true' ? 'false'
                                                                    : 'true');
      fitViewport();
      paint();
    });
    bar.appendChild(edit);
    // Orbit is the 3-D view (mockup 02): pressed means the model is drawn, and the
    // side drawing is what the tab opens on.  There is no Cutaway for now.
    var orbit = el('button', { class: 'btn', type: 'button', text: 'Orbit',
                               'aria-pressed': state.side ? 'false' : 'true',
                               id: 'bend-orbit' });
    orbit.addEventListener('click', function () {
      state.side = !state.side;
      orbit.setAttribute('aria-pressed', state.side ? 'false' : 'true');
      fitViewport();
      paint();
    });
    bar.appendChild(orbit);
    var dims = el('button', { class: 'btn', type: 'button', text: 'Dimensions',
                              'aria-pressed': state.dims ? 'true' : 'false',
                              id: 'bend-dims' });
    dims.addEventListener('click', function () {
      state.dims = state.dims === false;
      dims.setAttribute('aria-pressed', state.dims ? 'true' : 'false');
      paint();
    });
    bar.appendChild(dims);
    bar.appendChild(el('span', { class: 'bend-sep' }));
    bar.appendChild(el('span', { class: 'muted', text: 'Start from' }));
    [['Straight', 'straight'], ['J', 'j'], ['U', 'u'], ['S', 's']].forEach(
      function (pair) {
        var btn = el('button', { class: 'btn', type: 'button', text: pair[0],
                                 'data-preset': pair[1] });
        btn.addEventListener('click', function () { preset(pair[1]); });
        bar.appendChild(btn);
      });
    return bar;
  }

  function preset(which) {
    var presets = ((state.view || {}).bend || {}).presets || {};
    var chosen = presets[which];
    if (!chosen || !chosen.bends) { return; }
    applyRows(chosen.bends, chosen.tail_m, chosen.length_m);
    ask(true);
  }

  function slider(label, value, min, max, step, unit, onChange) {
    var digits = unit === 'm' ? 2 : 0;
    var out = el('span', { class: 'bend-value',
                           text: fmt(value, digits) + (unit ? ' ' + unit : '') });
    var input = el('input', { type: 'range', min: String(min), max: String(max),
                              step: String(step), value: String(value),
                              'aria-label': label });
    input.addEventListener('input', function () {
      var v = Number(input.value);
      out.textContent = fmt(v, digits) + (unit ? ' ' + unit : '');
      onChange(v);
    });
    return el('div', { class: 'bend-control' }, [
      el('div', { class: 'bend-row' }, [el('label', { text: label }), out]),
      input
    ]);
  }

  function bendBlock(bend, index) {
    return el('div', { class: 'bend-block', 'data-bend': String(index + 1) }, [
      el('h2', { text: 'Bend ' + (index + 1) }),
      slider('Angle', bend.angle, -180, 180, 1, 'deg', function (v) {
        bend.angle = v; ask();
      }),
      slider('Radius', bend.radius, 0.05, 1.0, 0.01, 'm', function (v) {
        bend.radius = v; ask();
      }),
      slider('Position along path', bend.leg_before, 0,
             Math.max(0.1, state.length), 0.01, 'm', function (v) {
               bend.leg_before = v; ask();
             })
    ]);
  }


  function liveChecks(report) {
    var box = el('div', { class: 'bend-checks' }, [
      el('h3', { text: 'Live checks' })
    ]);
    if (!report) {
      box.appendChild(el('div', { class: 'muted',
        text: 'Move a bend and the checks answer here.' }));
      return box;
    }
    // The label, the number and the verdict are the model's (`report.checks`):
    // this file prints them and compares nothing (plan task 0.3, ADR-0013).
    (report.checks || []).forEach(function (check) {
      box.appendChild(el('div', { class: 'bend-check',
                                  'data-check': check.key }, [
        el('span', { text: check.label }),
        el('span', { class: 'bend-check-value' + (check.verdict ? ' ' + check.verdict : ''),
                     text: check.text })
      ]));
    });
    if (report.area_law_source) {
      box.appendChild(el('div', { class: 'muted',
                                  text: report.area_law_source }));
    }
    (report.reasons || []).forEach(function (text) {
      box.appendChild(el('div', { class: 'bend-reason', text: text }));
    });
    return box;
  }

  function note(report) {
    // The wording is the model's (`view.acoustics`): the editor prints it.
    var a = (state.view || {}).acoustics || {};
    var needs = a.needs_3d === true;
    var title = needs ? (a.title || 'Sound: needs a 3-D check')
                      : (a.label || 'Sound');
    return el('div', { class: 'bend-note' + (needs ? ' warn' : '') }, [
      el('span', { class: 'bend-note-title', text: title }),
      el('span', { text: a.reason || (a.label || '') })
    ]);
  }

  function markPainted() {
    var marker = document.getElementById('bend-done');
    if (!marker) {
      marker = el('div', { id: 'bend-done', hidden: 'hidden' });
      document.body.appendChild(marker);
    }
    marker.textContent = 'painted ' + state.seq;
  }


  function paint() {
    var host = pane();
    if (!host) { return; }
    var wrap = document.getElementById('wrap');
    var edit = document.getElementById('bend-edit');
    if (wrap && edit) {
      wrap.classList.toggle('bend-open',
                            edit.getAttribute('aria-pressed') === 'true');
    }
    var old = host.querySelector('.bend-panel');
    if (old) { old.parentNode.removeChild(old); }
    var panel = el('aside', { class: 'bend-panel', 'aria-label': 'Bends' }, []);
    state.bends.forEach(function (bend, i) { panel.appendChild(bendBlock(bend, i)); });
    var add = el('button', { class: 'btn bend-add', type: 'button',
                             text: '+ Add a bend' });
    add.addEventListener('click', function () {
      // The new bend is the model's suggested J bend, not a radius worked out
      // here (plan task 0.3).
      var presets = ((state.view || {}).bend || {}).presets || {};
      var suggested = (presets.j && presets.j.bends && presets.j.bends[0]) || null;
      if (!suggested) { return; }
      state.bends.push({angle: suggested.angle_deg, radius: suggested.radius_m,
                        plane: suggested.plane_deg, leg_before: 0});
      state.selected = state.bends.length - 1;
      ask(true);
    });
    panel.appendChild(add);
    // What happened to the owner's saved bend is the model's sentence.  It
    // belongs with the checks, not in a tooltip (task 0.4).
    var saved = ((state.view || {}).bend || {}).saved_note;
    if (saved && saved.text) {
      panel.appendChild(el('div', { class: 'bend-saved-note ' +
                                         (saved.used ? 'ok' : 'warn'),
                                    title: saved.reason || '',
                                    text: saved.text }));
    }
    panel.appendChild(liveChecks(state.report));
    panel.appendChild(note(state.report));
    if (state.error) {
      panel.appendChild(el('div', { class: 'bend-error', text: state.error }));
    }
    var save = el('button', { class: 'btn primary bend-save', type: 'button',
                              text: 'Save as fold candidate' });
    save.addEventListener('click', function () { saveBend(); });
    if (!state.view || !(state.view.run || {}).run_id) {
      save.setAttribute('disabled', 'disabled');
      save.setAttribute('title', 'A bend belongs to a run; open one first.');
    }
    // The 3-D check, next to the save: the model owns the label, the price and
    // whether it is available (`bend.run_3d`), the page only posts it.  It goes
    // through the same run route and the same lock as every other run.
    var spec3d = ((state.view || {}).bend || {}).run_3d || {};
    var actions = [save];
    if (spec3d.label) {
      var run3d = el('button', { class: 'btn bend-run-3d', type: 'button',
                                 'data-run-3d': 'check',
                                 text: spec3d.label,
                                 title: spec3d.expected || '' });
      run3d.addEventListener('click', function () { runThreeD(run3d, spec3d); });
      if (!spec3d.enabled) {
        run3d.setAttribute('disabled', 'disabled');
        if (spec3d.reason) { run3d.setAttribute('title', spec3d.reason); }
      }
      actions.push(run3d);
      actions.push(el('div', { class: 'muted bend-run-3d-expected',
                               'data-run-3d': 'expected',
                               text: spec3d.expected || '' }));
    }
    panel.appendChild(el('div', { class: 'bend-actions' }, actions));
    if (wrap) { wrap.appendChild(panel); }
    paintSide();
    markPainted();
    drawHandles();
  }

  // Start a run with limits.run_3d on.  The run lock answers a second click
  // with run_in_progress; the page reports the error and queues nothing itself.
  function runThreeD(button, spec3d) {
    var runId = ((state.view || {}).run || {}).run_id;
    button.setAttribute('disabled', 'disabled');
    button.textContent = 'Starting the 3-D check...';
    post('/api/run', { run_id: runId, definition: 'frozen', run_3d: true })
      .then(function () {
        if (window.HornflowPoll) { window.HornflowPoll(true); }
      })
      .catch(function (err) {
        button.removeAttribute('disabled');
        button.textContent = spec3d.label;
        state.error = (err && err.message) || 'the run was refused';
        paint();
      });
  }

  // --------------------------------------------------------------- the scene
  function drawHandles() {
    var s3d = window.HornflowScene3D;
    if (!s3d) { return; }
    state.handles.forEach(function (h) { s3d.scene.remove(h); });
    state.handles = [];
    if (!state.report || !state.report.bends) { return; }
    state.report.bends.forEach(function (bend) {
      var point = bend.point_m;
      if (!point) { return; }
      var mesh = new s3d.THREE.Mesh(
        new s3d.THREE.SphereGeometry(0.03, 16, 12),
        new s3d.THREE.MeshBasicMaterial({ color: 0xf2a33a }));
      mesh.position.set(point[0], point[1], point[2]);
      mesh.name = 'bend-handle-' + bend.index;
      s3d.scene.add(mesh);
      state.handles.push(mesh);
    });
  }

  function mountScene(glbBase64) {
    var s3d = window.HornflowScene3D;
    // With the skeleton colours the 3-D picture is the run's own horn (HORN-221):
    // the editor's preview would replace it with the poster's one-colour duct.
    if (((state.view || {}).viewer || {}).colours) { return; }
    if (!s3d || !glbBase64) { return; }
    try {
      var bin = atob(glbBase64), bytes = new Uint8Array(bin.length);
      for (var i = 0; i < bin.length; i += 1) { bytes[i] = bin.charCodeAt(i); }
      new s3d.THREE.GLTFLoader().parse(bytes.buffer, '', function (gltf) {
        // The page owns the camera: the first preview frames itself, and every
        // later one leaves the view where the owner put it (HORN-65).
        if (!state.framed && s3d.camera) {
          s3d.camera.userData.framed = false;
          state.framed = true;
        }
        if (s3d.mount) { s3d.mount(gltf.scene); }
        else { s3d.scene.add(gltf.scene); }
        state.scene = s3d.sceneRoot || gltf.scene;
      }, function () { /* the numbers stand on their own without the mesh */ });
    } catch (e) { /* no WebGL: the panel is still the answer */ }
  }

  // ----------------------------------------------------------------- the wire
  function ask(now) {
    if (!state.view || !(state.view.run || {}).run_id) { return; }
    state.seq += 1;
    var mine = state.seq;
    var runId = state.view.run.run_id;
    if (state.timer) { window.clearTimeout(state.timer); }
    var fire = function () {
      state.timer = null;
      post('/api/bend/preview', { run_id: runId, path_spec: toSpec() })
        .then(function (out) {
          // An older answer never overwrites a newer one, and an answer for the
          // previous run never paints at all (plan Review Focus item 2).
          if (mine !== state.seq) { return; }
          if (!state.view || (state.view.run || {}).run_id !== runId) { return; }
          state.report = out.report;
          // the report's own reasons are rendered by liveChecks; this
          // field is for a refusal the model did not answer with
          state.error = null;
          var keep = state.selected;
          if (out.bends) { applyRows(out.bends, out.tail_m, out.length_m); }
          state.selected = Math.min(keep, Math.max(0, state.bends.length - 1));
          if (out.side_view) {
            state.view.bend = state.view.bend || {};
            state.view.bend.side_view = out.side_view;
          }
          // An impossible path comes back with no scene: the last geometry the
          // model could draw stays on screen and its failed check is painted.
          mountScene(out.glb_base64);
          paint();
        })
        .catch(function (err) {
          if (mine !== state.seq) { return; }
          // A refusal keeps the last report and the last scene: the editor is
          // not left blank because one post was refused (plan task 0.3).
          state.error = err.message;
          paint();
        });
    };
    if (now) { fire(); } else { state.timer = window.setTimeout(fire, DEBOUNCE_MS); }
  }

  function saveBend() {
    if (!state.view || !(state.view.run || {}).run_id) { return; }
    post('/api/bend/save', { run_id: state.view.run.run_id,
                             path_spec: toSpec() })
      .then(function () { state.error = null; paint(); })
      .catch(function (err) { state.error = err.message; paint(); });
  }

  // The toolbar takes height from the 3-D view, and the page sizes its canvas
  // once at boot; without this the model is drawn taller than its pane.
  function fitViewport() {
    var s3d = window.HornflowScene3D;
    var view = document.getElementById('view');
    if (!s3d || !s3d.renderer || !s3d.camera || !view) { return; }
    var w = view.clientWidth, h = view.clientHeight;
    if (!w || !h) { return; }
    s3d.renderer.setSize(w, h);
    s3d.camera.aspect = w / h;
    s3d.camera.updateProjectionMatrix();
  }

  function render(view) {
    // Mockup 11 (HORN-221): a run that carries the skeleton colours opens on the
    // 3-D picture, with the colours beside it, and Edit bends brings the side
    // drawing and the bend panel back.  A run without them opens as it always
    // has (mockup 02): the side drawing, the editor on.
    if (state.view === null) {
      state.side = !(((view || {}).viewer || {}).colours);
    }
    state.view = view;
    var bend = (view && view.bend) || {};
    var runId = ((view || {}).run || {}).run_id || null;
    var runChanged = runId !== state.runId;
    state.runId = runId;
    if (runChanged && bend.path_spec) {
      applyRows(bend.bends, bend.tail_m, bend.length_m);
      state.report = null;
      state.error = null;
    }
    // The outside size is the model's, once, and the page prints it (HORN-188):
    // the browser measures no scene it happens to have loaded, because that is a
    // different number from the run's own outside size.
    var host = pane();
    if (!host) { return; }
    // The bend controls belong to a folded design: a straight horn has no path to
    // edit, and mockup 06b draws no bend control at all (HORN-244).
    // The design the header states: the page's own view, which is where a refresh
    // without one still leaves it (HORN-244).
    var source = (view && view.design) ? view : (window.HornflowView || {});
    var design = source.design || {};
    var folded = design.kind === 'fold';
    state.folded = folded;
    var existing = host.querySelector('.bend-toolbar');
    if (!folded) {
      // A straight design has no path to draw: the editor's bar, its panel, its
      // side picture and the size caption it writes all leave the screen, so the
      // tab carries the run's own numbers and nothing from the fold (HORN-244).
      ['bend-toolbar', 'bend-panel', 'bend-side-wrap', 'bend-hint'].forEach(
        function (name) {
          var node = host.querySelector('.' + name);
          if (node && node.parentNode) { node.parentNode.removeChild(node); }
        });
      host.classList.remove('bend-side-on', 'bend-open');
      var caption = document.getElementById('info');
      if (caption) { caption.textContent = ''; }
      fitViewport();
    }
    if (folded && !existing) {
      // The toolbar sits above the viewer's own frame wherever that frame lives:
      // since mockup 06b it is inside the viewer's shell, not a direct child of the
      // pane (HORN-221).
      var wrap = document.getElementById('wrap');
      if (wrap && wrap.parentNode) {
        wrap.parentNode.insertBefore(toolbar(), wrap);
      } else {
        host.insertBefore(toolbar(), host.firstChild);
      }
      fitViewport();
    }
    paint();
    // A preview that failed is asked again on the next render: the first ask can
    // race a host that is still wiring its calls (HORN-244).
    if ((runChanged || state.error) && bend.can_preview && bend.path_spec) { ask(true); }
  }

  window.HornflowBend = { render: render, state: state, ask: ask,
                          saveBend: saveBend, toSpec: toSpec };
  // app.js boots before this file loads, so its own call cannot reach the editor:
  // the page's view (which app.js has already set) is applied here once, and that
  // is what puts the bend bar on a folded design and keeps it off a straight one
  // (HORN-244).
  function boot() { render(window.HornflowView || {}); }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
}());
