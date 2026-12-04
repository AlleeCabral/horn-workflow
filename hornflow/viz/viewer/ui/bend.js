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
  // channel as the cells the body is swept through, the centre path dashed, the
  // bend as an orange arc with its handle, the dimension lines and the outside
  // size, the driver, and the mouth with its size.  Every number here is the
  // model's; this file places points and formats labels, nothing more.
  function scaleOf(model) {
    var box = model.box_m || [1, 1], origin = model.box_origin || [0, 0];
    var unit = Math.max(box[0], box[1]);
    var pad = unit * 0.12;
    var minX = origin[0] - pad, maxY = origin[1] + box[1] + pad;
    return { box: box, origin: origin, unit: unit, pad: pad,
             width: box[0] + 2 * pad, height: box[1] + 2 * pad,
             X: function (x) { return x - minX; },
             Y: function (y) { return maxY - y; } };
  }

  function pointsOf(scale, list) {
    return (list || []).map(function (p) {
      return scale.X(p[0]) + ',' + scale.Y(p[1]);
    }).join(' ');
  }

  function caption(scale, x, y, body, cls, anchor) {
    var node = svgEl('text', { class: cls, x: x, y: y,
                               'font-size': (scale.unit * 0.05).toFixed(4) });
    if (anchor) { node.setAttribute('text-anchor', anchor); }
    node.appendChild(document.createTextNode(body));
    return node;
  }

  // The three dimensions the tab draws.  The width and the height are lines on the
  // drawing, from the box the model measured; the depth is across the bend plane,
  // so it is the same number as a caption and no line.
  function dimensions(scale, size) {
    var origin = scale.origin, box = scale.box;
    var off = scale.unit * 0.07, tick = scale.unit * 0.02;
    var font = scale.unit * 0.05;
    var out = [];
    var width = svgEl('g', { class: 'bend-dim', 'data-dim': 'width' });
    var y = scale.Y(origin[1]) + off;
    width.appendChild(svgEl('line', { class: 'bend-dim-line',
                                      x1: scale.X(origin[0]), y1: y,
                                      x2: scale.X(origin[0] + box[0]), y2: y }));
    [scale.X(origin[0]), scale.X(origin[0] + box[0])].forEach(function (x) {
      width.appendChild(svgEl('line', { class: 'bend-dim-line',
                                        x1: x, y1: y - tick, x2: x, y2: y + tick }));
    });
    width.appendChild(caption(scale, scale.X(origin[0] + box[0] / 2), y + font * 1.2,
                              size.drawing[0].toFixed(2) + ' m wide',
                              'bend-dim-label', 'middle'));
    out.push(width);

    var height = svgEl('g', { class: 'bend-dim', 'data-dim': 'height' });
    var x = scale.X(origin[0] + box[0]) + off;
    height.appendChild(svgEl('line', { class: 'bend-dim-line',
                                       x1: x, y1: scale.Y(origin[1]),
                                       x2: x, y2: scale.Y(origin[1] + box[1]) }));
    [scale.Y(origin[1]), scale.Y(origin[1] + box[1])].forEach(function (lineY) {
      height.appendChild(svgEl('line', { class: 'bend-dim-line',
                                         x1: x - tick, y1: lineY,
                                         x2: x + tick, y2: lineY }));
    });
    height.appendChild(caption(scale, x + font * 0.4,
                               scale.Y(origin[1] + box[1] / 2),
                               size.drawing[1].toFixed(2) + ' m tall',
                               'bend-dim-label', 'start'));
    out.push(height);

    var depth = svgEl('g', { class: 'bend-dim', 'data-dim': 'depth' });
    depth.appendChild(caption(scale, scale.X(origin[0]) + font * 0.4,
                              scale.Y(origin[1] + box[1]) + font * 1.4,
                              size.outside[2].toFixed(2) + ' m deep',
                              'bend-dim-label', 'start'));
    out.push(depth);
    return out;
  }

  function sideView(model) {
    if (!model || !model.centreline || !model.centreline.length) { return null; }
    var scale = scaleOf(model);
    var svg = svgEl('svg', { class: 'bend-side', 'data-side-view': model.plane,
                             viewBox: '0 0 ' + scale.width + ' ' + scale.height,
                             preserveAspectRatio: 'xMidYMid meet',
                             role: 'img',
                             'aria-label': 'Side view of the duct, its bend and its sizes' });
    if (model.size) {
      dimensions(scale, model.size).forEach(function (node) {
        svg.appendChild(node);
      });
    }
    svg.appendChild(svgEl('rect', {
      class: 'bend-side-frame', x: scale.X(scale.origin[0]),
      y: scale.Y(scale.origin[1] + scale.box[1]),
      width: scale.box[0], height: scale.box[1]
    }));
    // The channel: every cell the body is swept through, in one colour, so the
    // fill is their union.  One offset polygon folded back on itself and drew a
    // hook the body does not have (HORN-188).
    (model.channel || []).forEach(function (cell, index) {
      svg.appendChild(svgEl('polygon', { class: 'bend-channel',
                                         'data-channel': String(index),
                                         points: pointsOf(scale, cell) }));
    });
    if (!(model.channel || []).length) {
      // a run stored before the cells travelled: the outline it did store
      svg.appendChild(svgEl('polygon', { class: 'bend-channel',
                                         points: pointsOf(scale, model.outline) }));
    }
    svg.appendChild(svgEl('polyline', { class: 'bend-wall', 'data-wall': 'outer',
                                        points: pointsOf(scale, model.outer) }));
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
                                   r: (scale.unit * 0.035).toFixed(4) });
      node.addEventListener('wheel', function (event) {
        event.preventDefault();
        var row = state.bends[bend.index - 1];
        if (!row) { return; }
        var step = event.deltaY > 0 ? 0.01 : -0.01;
        row.radius = Math.min(1.0, Math.max(0.05, row.radius + step));
        ask();
      });
      svg.appendChild(node);
      svg.appendChild(caption(scale, scale.X(handle[0]) + scale.unit * 0.02,
                              scale.Y(handle[1]) - scale.unit * 0.03,
                              bend.label, 'bend-arc-label', 'start'));
    });
    if (model.driver) {
      svg.appendChild(svgEl('polygon', { class: 'bend-driver',
                                         'data-driver': 'box',
                                         points: pointsOf(scale, model.driver.box) }));
      var corner = model.driver.box[1];
      svg.appendChild(caption(scale, scale.X(corner[0]),
                              scale.Y(corner[1]) + scale.unit * 0.05,
                              model.driver.label, 'bend-label', 'middle'));
    }
    if (model.mouth) {
      svg.appendChild(caption(scale, scale.X(model.mouth.at[0]),
                              scale.Y(model.mouth.at[1]) + scale.unit * 0.05,
                              (model.mouth.label + ' ' +
                               (model.mouth.size_text || '')).trim(),
                              'bend-label', 'middle'));
    }
    return svg;
  }

  function paintSide() {
    var host = document.getElementById('view');
    if (!host) { return; }
    var old = host.querySelector('.bend-side-wrap');
    if (old) { old.parentNode.removeChild(old); }
    var model = ((state.view || {}).bend || {}).side_view;
    var wrap = el('div', { class: 'bend-side-wrap' }, []);
    var svg = sideView(model);
    if (svg) { wrap.appendChild(svg); }
    if (model && model.hint) {
      wrap.appendChild(el('p', { class: 'bend-hint', 'data-hint': 'drawing',
                                 text: model.hint }));
    }
    host.appendChild(wrap);
    host.classList.toggle('bend-side-on', state.side === true && svg !== null);
    host.classList.toggle('bend-dims-off', state.dims === false);
  }

  function toolbar() {
    var bar = el('div', { class: 'bend-toolbar', role: 'toolbar',
                          'aria-label': 'View tools' }, []);
    var edit = el('button', { class: 'btn', type: 'button', text: 'Edit bends',
                              'aria-pressed': 'true', id: 'bend-edit' });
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
    // the browser used to measure the scene it happened to have loaded, which is
    // a different number from the run's own outside size.
    var info = document.getElementById('info');
    var picture = bend.side_view || {};
    if (info && picture.size) {
      info.textContent = picture.size.caption || picture.size.outside_text || '';
    }
    var host = pane();
    if (!host) { return; }
    if (!host.querySelector('.bend-toolbar')) {
      var wrap = document.getElementById('wrap');
      host.insertBefore(toolbar(), wrap || host.firstChild);
      fitViewport();
    }
    paint();
    if (runChanged && bend.can_preview && bend.path_spec) { ask(true); }
  }

  window.HornflowBend = { render: render, state: state, ask: ask,
                          saveBend: saveBend, toSpec: toSpec };
}());
