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

  function el(tag, attrs, kids) {
    var node = document.createElement(tag), key, i;
    for (key in (attrs || {})) {
      if (Object.prototype.hasOwnProperty.call(attrs, key)) {
        if (key === 'text') { node.textContent = attrs[key]; }
        else { node.setAttribute(key, attrs[key]); }
      }
    }
    for (i = 0; i < (kids || []).length; i += 1) {
      if (kids[i]) { node.appendChild(kids[i]); }
    }
    return node;
  }

  function fmt(v, digits) {
    if (v === null || v === undefined || v !== v) { return 'n/a'; }
    return Number(v).toFixed(digits === undefined ? 1 : digits);
  }

  function num(v, fallback) {
    var n = Number(v);
    return (v === null || v === undefined || v !== v || !isFinite(n)) ? fallback : n;
  }

  function post(url, body) {
    return fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body || {})
    }).then(function (r) {
      return r.json().then(function (j) {
        if (!r.ok) {
          var err = (j && j.error) || {};
          var e = new Error(err.message || ('HTTP ' + r.status));
          e.code = err.code || null;
          e.field = err.field || null;
          throw e;
        }
        return j;
      });
    });
  }

  var state = {
    view: null,
    runId: null,
    length: 0,
    bends: [],
    selected: 0,
    report: null,
    error: null,
    seq: 0,          // the ask whose answer is allowed on screen
    timer: null,
    scene: null,     // the GLB mounted for the current preview
    handles: []
  };

  // ---------------------------------------------------------------- the path
  function editable(spec) {
    var parts = (spec && spec.parts) || [];
    var bends = [], pos = 0, seen = false;
    for (var i = 0; i < parts.length; i += 1) {
      var part = parts[i];
      if (part.leg_m !== undefined) {
        pos += num(part.leg_m, 0);
      } else if (part.radius_m !== undefined) {
        seen = true;
        bends.push({angle: num(part.angle_deg, 90), radius: num(part.radius_m, 0.3),
                    plane: num(part.plane_deg, 0), position: pos});
      }
    }
    return {bends: bends,
            length: num(spec && spec.length_m, seen ? pos + 1.0 : pos)};
  }

  function toSpec() {
    var parts = [];
    if (!state.bends.length) {
      parts.push({leg_m: state.length});
    }
    state.bends.forEach(function (b) {
      parts.push({leg_m: Math.max(0, b.position)});
      parts.push({radius_m: b.radius, angle_deg: b.angle, plane_deg: b.plane});
    });
    return {parts: parts, length_m: state.length};
  }


  // ---------------------------------------------------------------- the panels
  function pane() { return document.getElementById('pane-viewer'); }

  function toolbar() {
    var bar = el('div', { class: 'bend-toolbar', role: 'toolbar',
                          'aria-label': 'View tools' }, []);
    ['Orbit', 'Cutaway', 'Dimensions'].forEach(function (name) {
      var btn = el('button', { class: 'btn', type: 'button', text: name,
                               'data-tool': name.toLowerCase() });
      btn.addEventListener('click', function () { tool(name.toLowerCase()); });
      bar.appendChild(btn);
    });
    var edit = el('button', { class: 'btn', type: 'button', text: 'Edit bends',
                              'aria-pressed': 'true', id: 'bend-edit' });
    edit.addEventListener('click', function () {
      edit.setAttribute('aria-pressed',
                        edit.getAttribute('aria-pressed') === 'true' ? 'false'
                                                                    : 'true');
      paint();
    });
    bar.appendChild(edit);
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

  function tool(name) {
    var s3d = window.HornflowScene3D;
    if (!s3d || name !== 'cutaway') { return; }
    s3d.scene.traverse(function (o) {
      if (o.isMesh && o.material) { o.material.clippingPlanes = null; }
    });
  }

  function preset(which) {
    var r = Math.min(0.33, Math.max(0.05, state.length / 6));
    if (which === 'straight') {
      state.bends = [];
    } else if (which === 'u') {
      state.bends = [{angle: 180, radius: r, plane: 0, position: 0}];
    } else if (which === 'j') {
      state.bends = [{angle: 90, radius: r, plane: 0, position: 0}];
    } else {
      state.bends = [{angle: 90, radius: r, plane: 0, position: 0},
                     {angle: -90, radius: r, plane: 0, position: r}];
    }
    state.selected = 0;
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
      slider('Angle', bend.angle, 0, 180, 1, 'deg', function (v) {
        bend.angle = v; ask();
      }),
      slider('Radius', bend.radius, 0.05, 1.0, 0.01, 'm', function (v) {
        bend.radius = v; ask();
      }),
      slider('Position along path', bend.position, 0,
             Math.max(0.1, state.length), 0.01, 'm', function (v) {
               bend.position = v; ask();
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
    function row(label, text, tone) {
      box.appendChild(el('div', { class: 'bend-check' }, [
        el('span', { text: label }),
        el('span', { class: 'bend-check-value' + (tone ? ' ' + tone : ''),
                     text: text })
      ]));
    }
    row('Area law along path',
        'within ' + fmt(report.area_law_max_rel * 100, 0) + ' %',
        report.area_law_max_rel <= 0.05 ? 'ok' : 'bad');
    if (report.area_law_source) {
      box.appendChild(el('div', { class: 'muted',
                                  text: report.area_law_source }));
    }
    row('Wall clearance', report.clearance_ok ? 'ok' : 'blocked',
        report.clearance_ok ? 'ok' : 'bad');
    row('Self-intersection', report.self_intersection ? 'yes' : 'none',
        report.self_intersection ? 'bad' : 'ok');
    row('Bend risk',
        report.worst_risk + ' (' + fmt(report.risk_bands.medium_above, 1) +
        ' to ' + fmt(report.risk_bands.low_above, 1) + ' is the band)',
        report.worst_risk === 'low' ? 'ok' : 'warn');
    row('Outside size', fmt(report.bbox_m[0], 2) + ' x ' +
        fmt(report.bbox_m[1], 2) + ' x ' + fmt(report.bbox_m[2], 2) + ' m');
    row('Plywood panels', report.panel_count + ' - about ' +
        fmt(report.est_mass_kg, 0) + ' kg');
    if (report.depth_limit_mm !== null) {
      row('Depth budget', report.fits_depth
          ? 'fits ' + fmt(report.depth_limit_mm, 0) + ' mm'
          : 'over ' + fmt(report.depth_limit_mm, 0) + ' mm',
          report.fits_depth ? 'ok' : 'bad');
    }
    (report.reasons || []).forEach(function (text) {
      box.appendChild(el('div', { class: 'bend-reason', text: text }));
    });
    return box;
  }

  function note(report) {
    // The wording is the model's (`view.acoustics`): the editor only prints it
    // and adds the live risk band when the model has not spoken (HORN-98).
    var a = (state.view || {}).acoustics || {};
    var needs = (a.needs_3d === true) || (!report || report.worst_risk !== 'low');
    var title = a.needs_3d === false ? a.label
                : (needs ? 'Sound: needs a 3-D check' : (a.label || 'Sound'));
    return el('div', { class: 'bend-note' + (needs ? ' warn' : '') }, [
      el('span', { class: 'bend-note-title', text: title || 'Sound' }),
      el('span', { text: a.reason || ('The 1-D model cannot see bends, so its ' +
                                     'curve is unchanged.') })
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
      state.bends.push({angle: 90, radius: 0.33, plane: 0, position: 0});
      state.selected = state.bends.length - 1;
      ask(true);
    });
    panel.appendChild(add);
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
    panel.appendChild(el('div', { class: 'bend-actions' }, [save]));
    if (wrap) { wrap.appendChild(panel); }
    markPainted();
    drawHandles();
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
          mountScene(out.glb_base64);
          paint();
        })
        .catch(function (err) {
          if (mine !== state.seq) { return; }
          state.report = null;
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
      var editablePath = editable(bend.path_spec);
      state.bends = editablePath.bends;
      state.length = editablePath.length;
      state.selected = 0;
      state.report = null;
      state.error = null;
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
