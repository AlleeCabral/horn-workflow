/* The Bench tab: sliders in, one live curve out.
 *
 * Every number comes from `POST /api/preview` (computed in Python); this file
 * moves sliders, debounces, drops out-of-order answers and draws.  The ghost is
 * the saved run's own curve, so the live one is always compared with what was
 * actually built (ADR-0013, Task 6).
 *
 * A preview answer repaints the status, the readouts and the chart in place.
 * Rebuilding the slider list on every answer aborted the drag the user was
 * making, and it threw away the node the browser was tracking (review of
 * HORN-55).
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

  function post(path, body) {
    return fetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body || {})
    }).then(function (r) {
      return r.json().then(function (j) {
        if (!r.ok) {
          var err = (j && j.error) || {};
          throw new Error(err.message || ('HTTP ' + r.status));
        }
        return j;
      });
    });
  }

  var state = {
    overrides: {},      // only the sliders moved away from the run's own values
    seq: 0,             // request number
    drawn: 0,           // the highest request number already on screen
    timer: null,
    view: null,
    result: null,
    error: null,
    runId: null,
    nodes: null
  };

  function fmt(v, digits) {
    if (v === null || v === undefined || v !== v) { return 'n/a'; }
    return Number(v).toFixed(digits === undefined ? 1 : digits);
  }

  function paneNode() { return document.getElementById('pane-bench'); }

  function benchValues(view) { return ((view || {}).bench || {}).values || {}; }

  function currentValue(key) {
    if (Object.prototype.hasOwnProperty.call(state.overrides, key)) {
      return state.overrides[key];
    }
    return benchValues(state.view)[key];
  }

  // A new run carries nothing over: a slider moved for the old run would be
  // posted against the new one, which is a silent edit (review of HORN-55).
  function adopt(view) {
    var id = ((view.run || {}).run_id) || null;
    if (state.runId !== id) {
      state.overrides = {};
      state.result = null;
      state.error = null;
      if (state.timer) { window.clearTimeout(state.timer); state.timer = null; }
      state.drawn = state.seq;
      state.nodes = null;
      state.runId = id;
    }
    state.view = view;
  }

  function schedule() {
    if (state.timer) { window.clearTimeout(state.timer); }
    state.timer = window.setTimeout(request, DEBOUNCE_MS);
  }

  function request() {
    state.timer = null;
    var view = state.view;
    if (!view || !view.run || !view.run.run_id) { return; }
    var seq = state.seq + 1;
    state.seq = seq;
    post('/api/preview', { run_id: view.run.run_id, overrides: state.overrides })
      .then(function (out) {
        // A slower, older answer must never overwrite a newer curve.
        if (seq <= state.drawn) { return; }
        state.drawn = seq;
        state.result = out;
        state.error = null;
        paint();
      })
      .catch(function (err) {
        if (seq <= state.drawn) { return; }
        state.drawn = seq;
        state.result = null;
        state.error = err.message;
        paint();
      });
  }

  function set(key, value) {
    if (!state.view) { return; }
    var base = benchValues(state.view)[key];
    if (String(value) === String(base)) { delete state.overrides[key]; }
    else { state.overrides[key] = value; }
    if (state.nodes && state.nodes.rows[key]) { state.nodes.rows[key].show(); }
    schedule();
  }

  function reset() {
    state.overrides = {};
    if (state.timer) { window.clearTimeout(state.timer); state.timer = null; }
    state.result = null;
    state.error = null;
    state.drawn = state.seq;
    if (state.nodes) {
      Object.keys(state.nodes.rows).forEach(function (key) {
        state.nodes.rows[key].sync();
      });
    }
    paint();
  }

  function row(key, spec) {
    var label = el('label', { class: 'bench-row', 'data-key': key });
    label.appendChild(el('span', { class: 'bench-name', text: spec.label || key }));
    var readout = el('span', { class: 'bench-value' });
    var input;

    function show() {
      var value = currentValue(key);
      if (spec.kind === 'enum') {
        // an enum reads as itself: Number('exponential') used to print NaN
        readout.textContent = (value === null || value === undefined)
          ? 'n/a' : String(value);
      } else {
        readout.textContent = fmt(value, 2);
      }
    }

    if (spec.kind === 'enum') {
      input = el('select', { class: 'bench-input' });
      (spec.options || []).forEach(function (option) {
        var opt = el('option', { value: String(option), text: String(option) });
        if (String(option) === String(currentValue(key))) {
          opt.setAttribute('selected', 'selected');
        }
        input.appendChild(opt);
      });
      input.addEventListener('change', function () {
        // the option's own value: a select hands back text, and "4" is not 4
        set(key, spec.options[input.selectedIndex]);
        show();
      });
    } else {
      var start = currentValue(key);
      input = el('input', { class: 'bench-input', type: 'range',
                            min: spec.min, max: spec.max, step: spec.step,
                            value: (start === null || start === undefined)
                              ? '' : start });
      input.addEventListener('input', function () {
        set(key, Number(input.value));
        show();
      });
    }
    label.appendChild(input);
    label.appendChild(readout);
    label.appendChild(el('span', { class: 'bench-unit', text: spec.unit || '' }));
    show();
    return {
      node: label,
      show: show,
      sync: function () {
        var value = currentValue(key);
        if (spec.kind === 'enum') {
          for (var i = 0; i < input.options.length; i += 1) {
            if (String(input.options[i].value) === String(value)) {
              input.selectedIndex = i;
              break;
            }
          }
        } else {
          input.value = (value === null || value === undefined) ? '' : value;
        }
        show();
      }
    };
  }

  function staticPane(pane, view) {
    while (pane.firstChild) { pane.removeChild(pane.firstChild); }
    var box = el('div', { class: 'bench' }, []);
    box.appendChild(el('div', { class: 'placeholder',
      text: 'Live tuning needs the local host: open this run with ' +
            'python3 -m hornflow.app and the sliders work.' }));
    var values = benchValues(view);
    var list = el('dl', { class: 'kv' });
    Object.keys(values).forEach(function (key) {
      list.appendChild(el('dt', { text: key }));
      list.appendChild(el('dd', { text: fmt(values[key], 2) }));
    });
    box.appendChild(list);
    pane.appendChild(box);
  }

  function paintStatus(node) {
    if (state.error) {
      node.className = 'muted bench-status bad';
      node.textContent = 'Preview refused: ' + state.error;
      return;
    }
    node.className = 'muted bench-status';
    if (!state.result) {
      node.textContent = 'No preview yet.';
      return;
    }
    var mean = null;
    (state.result.headline || []).forEach(function (item) {
      if (mean === null && /mean level/i.test(item.label || '')) {
        mean = item.value;
      }
    });
    node.textContent = 'Preview: mean ' + fmt(mean, 1) + ' dB, answered in ' +
                       fmt(state.result.elapsed_ms, 0) + ' ms';
  }

  // The mouth is a readout, not a slider (plan Design call 2): the model
  // derives it from the geometry it just solved.
  function paintReadout(node) {
    var derived = (state.result || {}).derived || {};
    var parts = [];
    if (derived.mouth_area_cm2 !== null && derived.mouth_area_cm2 !== undefined) {
      parts.push('mouth area ' + fmt(derived.mouth_area_cm2, 0) + ' cm2');
    }
    if (derived.length_mm !== null && derived.length_mm !== undefined) {
      parts.push('path ' + fmt(derived.length_mm, 0) + ' mm');
    }
    node.textContent = parts.length ? ('Geometry: ' + parts.join(', ')) : '';
    node.hidden = !parts.length;
  }

  function paintChart(box) {
    while (box.firstChild) { box.removeChild(box.firstChild); }
    var ghost = (state.view || {}).curves;
    var live = state.result && state.result.curves;
    var series = [];
    if (ghost) {
      series.push({ name: 'saved run', y: ghost.spl_db, style: 'ghost',
                    tone: 'ghost' });
    }
    if (live) {
      series.push({ name: 'preview', y: live.spl_db, style: 'solid',
                    tone: 'model' });
    }
    box.appendChild(el('div', { class: 'chart-title', text: 'On-axis level (dB)' }));
    if (series.length && window.HornflowCharts) {
      window.HornflowCharts.line(box, {
        x: (live || ghost).f_hz, xLog: true,
        xLabel: 'Frequency (Hz)', yLabel: 'Level (dB)',
        band: (ghost || live).band_hz, series: series, hLines: []
      });
    } else {
      box.appendChild(el('div', { class: 'muted',
        text: 'Move a slider to see the preview curve.' }));
    }
  }

  function paint() {
    var nodes = state.nodes;
    if (!nodes) { return; }
    paintStatus(nodes.status);
    paintReadout(nodes.readout);
    paintChart(nodes.chart);
    Object.keys(nodes.rows).forEach(function (key) { nodes.rows[key].show(); });
  }

  function buildLive(pane, view) {
    while (pane.firstChild) { pane.removeChild(pane.firstChild); }
    var bench = view.bench || {};
    var box = el('div', { class: 'bench' }, []);
    var controls = el('div', { class: 'bench-controls' });
    var rows = {};
    Object.keys(bench.sliders || {}).forEach(function (key) {
      rows[key] = row(key, bench.sliders[key]);
      controls.appendChild(rows[key].node);
    });
    box.appendChild(controls);

    var resetBtn = el('button', { class: 'btn', type: 'button', text: 'Reset' });
    resetBtn.addEventListener('click', function () { reset(); });
    var save = el('button', { class: 'btn', type: 'button',
                              text: 'Save as new run' });
    if (bench.can_save_variant) {
      save.addEventListener('click', function () {
        var current = state.view;
        if (!current || !current.run) { return; }
        post('/api/variant', { run_id: current.run.run_id,
                               overrides: state.overrides })
          .then(function (out) {
            state.error = null;
            state.result = null;
            paint();
            window.console.log('[hornflow-bench] variant started: ' +
                               out.definition);
          })
          .catch(function (err) { state.error = err.message; paint(); });
      });
    } else {
      save.setAttribute('disabled', 'disabled');
      save.setAttribute('title',
        'Saving a variant as a new run arrives next (HORN-56).');
    }
    box.appendChild(el('div', { class: 'bench-actions' }, [resetBtn, save]));

    var status = el('div', { class: 'muted bench-status', id: 'bench-status' });
    var readout = el('div', { class: 'muted bench-readout', hidden: 'hidden' });
    var chart = el('div', { class: 'charts' });
    box.appendChild(status);
    box.appendChild(readout);
    box.appendChild(chart);
    pane.appendChild(box);
    state.nodes = { pane: pane, rows: rows, status: status, readout: readout,
                    chart: chart };
  }

  function render(pane, view) {
    if (!pane && view) { pane = paneNode(); }
    if (!pane) { return; }
    if (view) { adopt(view); }
    var v = state.view || {};
    if (v.host !== 'local') {
      state.nodes = null;
      staticPane(pane, v);
      return;
    }
    if (!state.nodes || state.nodes.pane !== pane) { buildLive(pane, v); }
    paint();
  }

  window.HornflowBench = { render: render, set: set, reset: reset, state: state };

  if (window.HornflowTabs) {
    window.HornflowTabs.register('bench', 'Bench', function () {
      window.HornflowBench.render(document.getElementById('pane-bench'),
                                  window.HornflowView || null);
    });
  }
}());
