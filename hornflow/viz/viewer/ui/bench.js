/* The Bench tab: sliders in, one live curve out.
 *
 * Every number comes from `POST /api/preview` (computed in Python); this file
 * moves sliders, debounces, drops out-of-order answers and draws.  The ghost is
 * the saved run's own curve, so the live one is always compared with what was
 * actually built (ADR-0013, Task 6).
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
    error: null
  };

  function fmt(v, digits) {
    if (v === null || v === undefined || v !== v) { return 'n/a'; }
    return Number(v).toFixed(digits === undefined ? 1 : digits);
  }

  function currentValue(view, key) {
    if (Object.prototype.hasOwnProperty.call(state.overrides, key)) {
      return state.overrides[key];
    }
    return ((view.bench || {}).values || {})[key];
  }

  function schedule(view) {
    if (state.timer) { window.clearTimeout(state.timer); }
    state.timer = window.setTimeout(function () { request(view); }, DEBOUNCE_MS);
  }

  function request(view) {
    if (!view.run || !view.run.run_id) { return; }
    var seq = state.seq + 1;
    state.seq = seq;
    post('/api/preview', { run_id: view.run.run_id, overrides: state.overrides })
      .then(function (out) {
        // A slower, older answer must never overwrite a newer curve.
        if (seq <= state.drawn) { return; }
        state.drawn = seq;
        state.result = out;
        state.error = null;
        render(window.HornflowView || view);
      })
      .catch(function (err) {
        if (seq <= state.drawn) { return; }
        state.drawn = seq;
        state.result = null;
        state.error = err.message;
        render(window.HornflowView || view);
      });
  }

  function set(key, value) {
    var view = state.view;
    if (!view) { return; }
    var base = ((view.bench || {}).values || {})[key];
    if (String(value) === String(base)) { delete state.overrides[key]; }
    else { state.overrides[key] = value; }
    schedule(view);
  }

  function reset(view) {
    state.overrides = {};
    if (state.timer) { window.clearTimeout(state.timer); state.timer = null; }
    state.result = null;
    state.error = null;
    state.drawn = state.seq;
    render(view);
  }


  function row(view, key, spec) {
    var value = currentValue(view, key);
    var label = el('label', { class: 'bench-row', 'data-key': key });
    label.appendChild(el('span', { class: 'bench-name', text: spec.label || key }));
    var input;
    if (spec.kind === 'enum') {
      input = el('select', { class: 'bench-input' });
      (spec.options || []).forEach(function (option) {
        var opt = el('option', { value: String(option), text: String(option) });
        if (String(option) === String(value)) { opt.setAttribute('selected', 'selected'); }
        input.appendChild(opt);
      });
      input.addEventListener('change', function () { set(key, input.value); });
    } else {
      input = el('input', { class: 'bench-input', type: 'range',
                            min: spec.min, max: spec.max, step: spec.step,
                            value: value === undefined || value === null ? '' : value });
      input.addEventListener('input', function () { set(key, Number(input.value)); });
    }
    label.appendChild(input);
    label.appendChild(el('span', { class: 'bench-value',
                                   text: fmt(value, spec.kind === 'enum' ? 0 : 2) }));
    label.appendChild(el('span', { class: 'bench-unit', text: spec.unit || '' }));
    return label;
  }

  function staticPane(pane, view) {
    var box = el('div', { class: 'bench' }, []);
    box.appendChild(el('div', { class: 'placeholder',
      text: 'Live tuning needs the local host: open this run with ' +
            'python3 -m hornflow.app and the sliders work.' }));
    var values = (view.bench || {}).values || {};
    var list = el('dl', { class: 'kv' });
    Object.keys(values).forEach(function (key) {
      list.appendChild(el('dt', { text: key }));
      list.appendChild(el('dd', { text: fmt(values[key], 2) }));
    });
    box.appendChild(list);
    pane.appendChild(box);
  }

  function charts(box, view) {
    var ghost = view.curves;
    var live = state.result && state.result.curves;
    var wrap = el('div', { class: 'charts' }, []);
    var series = [];
    if (ghost) {
      series.push({ name: 'saved run', y: ghost.spl_db, style: 'ghost',
                    tone: 'ghost' });
    }
    if (live) {
      series.push({ name: 'preview', y: live.spl_db, style: 'solid',
                    tone: 'model' });
    }
    var head = el('div', { class: 'chart-title', text: 'On-axis level (dB)' });
    wrap.appendChild(head);
    if (series.length && window.HornflowCharts) {
      window.HornflowCharts.line(wrap, {
        x: (live || ghost).f_hz, xLog: true,
        band: (ghost || live).band_hz, series: series,
        hLines: []
      });
    } else {
      wrap.appendChild(el('div', { class: 'muted',
        text: 'Move a slider to see the preview curve.' }));
    }
    box.appendChild(wrap);
    return box;
  }

  function statusLine(result, error) {
    if (error) {
      return el('div', { class: 'muted bench-status bad', text: 'Preview refused: ' + error });
    }
    if (!result) {
      return el('div', { class: 'muted bench-status', text: 'No preview yet.' });
    }
    var mean = null;
    (result.headline || []).forEach(function (item) {
      if (mean === null && /mean level/i.test(item.label || '')) { mean = item.value; }
    });
    return el('div', { class: 'muted bench-status', id: 'bench-status',
                       text: 'Preview: mean ' + fmt(mean, 1) + ' dB, answered in ' +
                             fmt(result.elapsed_ms, 0) + ' ms' });
  }

  function livePane(pane, view) {
    var bench = view.bench || {};
    var box = el('div', { class: 'bench' }, []);
    var controlsBox = el('div', { class: 'bench-controls' });
    Object.keys(bench.sliders || {}).forEach(function (key) {
      controlsBox.appendChild(row(view, key, bench.sliders[key]));
    });
    box.appendChild(controlsBox);

    var resetBtn = el('button', { class: 'btn', type: 'button', text: 'Reset' });
    resetBtn.addEventListener('click', function () { reset(view); });
    var save = el('button', { class: 'btn', type: 'button',
                              text: 'Save as new run' });
    if (bench.can_save_variant) {
      save.addEventListener('click', function () {
        post('/api/variant', { run_id: view.run.run_id,
                               overrides: state.overrides })
          .then(function (out) {
            state.error = null;
            state.result = null;
            render(window.HornflowView || view);
            window.console.log('[hornflow-bench] variant started: ' + out.definition);
          })
          .catch(function (err) { state.error = err.message; render(view); });
      });
    } else {
      save.setAttribute('disabled', 'disabled');
      save.setAttribute('title', 'Saving a variant as a new run arrives next (HORN-56).');
    }
    box.appendChild(el('div', { class: 'bench-actions' }, [resetBtn, save]));
    box.appendChild(statusLine(state.result, state.error));
    charts(box, view);
    pane.appendChild(box);
  }

  function render(pane, view) {
    if (!pane && view) { pane = document.getElementById('pane-bench'); }
    if (!pane) { return; }
    if (view) { state.view = view; }
    while (pane.firstChild) { pane.removeChild(pane.firstChild); }
    var v = state.view || {};
    if (v.host !== 'local') { staticPane(pane, v); return; }
    livePane(pane, v);
  }

  window.HornflowBench = { render: render, set: set, reset: reset, state: state };

  if (window.HornflowTabs) {
    window.HornflowTabs.register('bench', 'Bench', function () {
      window.HornflowBench.render(document.getElementById('pane-bench'),
                                 window.HornflowView || null);
    });
  }
}());
