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

  // A slider value as it reads: an enum is its own name, a number is rounded.
  function show(v) {
    if (v === null || v === undefined) { return 'n/a'; }
    return (typeof v === 'number') ? fmt(v, 2) : String(v);
  }

  function legend(entries) {
    var row = el('div', { class: 'chart-legend' });
    entries.forEach(function (entry) {
      row.appendChild(el('span', { class: 'legend-item' }, [
        el('span', { class: 'legend-swatch ' + (entry.cls || '') }),
        el('span', { text: entry.text })
      ]));
    });
    return row;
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
    var runId = view.run.run_id;
    var seq = state.seq + 1;
    state.seq = seq;
    post('/api/preview', { run_id: runId, overrides: state.overrides })
      .then(function (out) {
        // A slower, older answer must never overwrite a newer curve, and an answer
        // for the previous run must never paint on this one.
        if (state.runId !== runId || seq <= state.drawn) { return; }
        state.drawn = seq;
        state.result = out;
        state.error = null;
        paint();
      })
      .catch(function (err) {
        if (state.runId !== runId || seq <= state.drawn) { return; }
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
    // The mockup's control: label and value (with its unit) on one row, the
    // input full width below it, so a 320 px panel still leaves a slider a real
    // track (whole-phase review, item 6).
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
    label.appendChild(readout);
    label.appendChild(el('span', { class: 'bench-unit', text: spec.unit || '' }));
    label.appendChild(input);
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
    var sliders = (view.bench || {}).sliders || {};
    var list = el('dl', { class: 'kv' });
    // The sliders' own labels and units, and an enum as its own name: this table
    // used to print the raw key and `NaN` for every enum (whole-phase review,
    // item 6).
    Object.keys(values).forEach(function (key) {
      var spec = sliders[key] || {};
      var value = show(values[key]);
      var unit = spec.unit && value !== 'n/a' ? ' ' + spec.unit : '';
      list.appendChild(el('dt', { text: spec.label || key }));
      list.appendChild(el('dd', { text: value + unit }));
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
  // derives it from the geometry it just solved and says whether it can be
  // built.  Areas read in m2 above 1 m2 and in cm2 below it (UI skill, 4).
  function paintReadout(node) {
    var derived = (state.result || {}).derived || {};
    var parts = [];
    var m2 = derived.mouth_area_m2;
    if (m2 !== null && m2 !== undefined && m2 >= 1) {
      parts.push('mouth area ' + fmt(m2, 2) + ' m2');
    } else if (derived.mouth_area_cm2 !== null &&
               derived.mouth_area_cm2 !== undefined) {
      parts.push('mouth area ' + fmt(derived.mouth_area_cm2, 0) + ' cm2');
    }
    if (derived.length_mm !== null && derived.length_mm !== undefined) {
      parts.push('path ' + fmt(derived.length_mm, 0) + ' mm');
    }
    var text = parts.length ? ('Geometry: ' + parts.join(', ')) : '';
    // The sentence is the model's, never written here: it can name the input
    // that made the mouth unbuildable (HORN-88, HORN-103).
    if (derived.mouth_area_buildable === false && derived.mouth_area_note) {
      text += (text ? ' ' : '') + derived.mouth_area_note;
    }
    node.textContent = text;
    node.hidden = !text;
  }

  function paintChart(box) {
    while (box.firstChild) { box.removeChild(box.firstChild); }
    var ghost = (state.view || {}).curves;
    var live = state.result && state.result.curves;
    var source = live || ghost;
    if (!source) {
      box.appendChild(el('div', { class: 'chart-title', text: 'On-axis level (dB)' }));
      box.appendChild(el('div', { class: 'muted',
        text: 'Move a slider to see the preview curve.' }));
      return;
    }
    var series = [];
    if (ghost) {
      series.push({ name: 'ghost: the run as saved', y: ghost.spl_db,
                    style: 'ghost', tone: 'ghost' });
    }
    if (live) {
      series.push({ name: 'this tweak', y: live.spl_db, style: 'solid',
                    tone: 'model' });
    }
    var band = source.band_hz;
    box.appendChild(el('div', { class: 'chart-title', text: 'On-axis level (dB)' }));
    box.appendChild(legend([
      { cls: 'model', text: 'this tweak' },
      { cls: 'ghost', text: 'ghost: the run as saved' },
      { cls: 'band', text: 'your band ' + (band ? band[0] + ' to ' + band[1]
                                                 : 'n/a') + ' Hz' }
    ]));
    if (window.HornflowCharts) {
      window.HornflowCharts.line(box, {
        x: source.f_hz, xLog: true,
        xLabel: 'Frequency (Hz)', yLabel: 'Level (dB)',
        band: band, series: series, hLines: []
      });
    }
    // The label and the reason a 3-D check is still needed are the model's
    // (view.acoustics); this only prints them (HORN-98).
    var a = (state.view || {}).acoustics || {};
    if (a.label) {
      var note = el('div', { class: 'acoustics-note', 'data-acoustics': 'label' },
                    [el('span', { class: 'chart-title', text: a.label })]);
      if (a.needs_3d && a.reason) {
        note.appendChild(el('div', { class: 'muted', text: a.reason }));
      }
      box.appendChild(note);
    }
  }

  // Cone travel against Xmax, with and without the high-pass: the one chart that
  // says whether this tweak is safe to drive (mockup 01-bench).
  function paintTravel(box) {
    while (box.firstChild) { box.removeChild(box.firstChild); }
    var ghost = (state.view || {}).curves;
    var live = state.result && state.result.curves;
    var source = live || ghost;
    box.appendChild(el('div', { class: 'chart-title',
                                text: 'Cone travel (one-way peak, mm)' }));
    if (!source) {
      box.appendChild(el('div', { class: 'muted', text: 'No travel curve in this run.' }));
      return;
    }
    var series = [];
    if (source.excursion_peak_hp_mm) {
      series.push({ name: 'with high-pass', y: source.excursion_peak_hp_mm,
                    style: 'solid', tone: 'model' });
      box.appendChild(legend([{ cls: 'model', text: 'with high-pass' },
                              { cls: 'ghost', text: 'without' }]));
    }
    series.push({ name: 'without the high-pass', y: source.excursion_peak_mm,
                  style: 'ghost', tone: 'ghost' });
    var hLines = [];
    if (typeof source.xmax_one_way_peak_mm === 'number') {
      hLines.push({ y: source.xmax_one_way_peak_mm,
                    label: 'Xmax ' + fmt(source.xmax_one_way_peak_mm, 2) + ' mm',
                    tone: 'xmax' });
    }
    if (window.HornflowCharts) {
      window.HornflowCharts.line(box, {
        x: source.f_hz, xLog: true, band: source.band_hz,
        xLabel: 'Frequency (Hz)', yLabel: 'Travel (mm)',
        series: series, hLines: hLines
      });
    }
  }

  // What this tweak changed, in the sliders' own words: the labels and the run's
  // values come from the model, the comparison is formatting.
  function paintChanges(node) {
    while (node.firstChild) { node.removeChild(node.firstChild); }
    var view = state.view || {};
    var run = view.run || {};
    node.appendChild(el('div', { class: 'chart-title',
      text: 'What changed against ' + (run.run_id || 'the saved run') }));
    var applied = (state.result && state.result.overrides) || {};
    var keys = Object.keys(applied).sort();
    if (!keys.length) {
      node.appendChild(el('div', { class: 'muted',
        text: state.result ? 'Nothing: every slider is where the run left it.'
                           : 'No preview yet.' }));
      return;
    }
    var sliders = (view.bench || {}).sliders || {};
    var values = benchValues(view);
    var list = el('ul', { class: 'bench-changes-list' });
    keys.forEach(function (key) {
      var spec = sliders[key] || {};
      var unit = spec.unit ? ' ' + spec.unit : '';
      list.appendChild(el('li', { text: (spec.label || key) + ': ' +
                                        show(values[key]) + unit + ' -> ' +
                                        show(applied[key]) + unit }));
    });
    node.appendChild(list);
  }

  function paintTiles(node) {
    if (!node) { return; }
    while (node.firstChild) { node.removeChild(node.firstChild); }
    if (!(window.HornflowResults && window.HornflowResults.tiles)) { return; }
    // The same renderer Results uses. With a preview on screen the four tiles
    // are the preview's numbers; without one they are the saved run's. They
    // used to be built once from the run, so the curve answered the slider and
    // the tiles above it did not (whole-phase review, item 6).
    var headline = (state.result && state.result.headline) ||
                   (state.view || {}).headline || [];
    node.appendChild(window.HornflowResults.tiles({ headline: headline }));
  }

  function paint() {
    var nodes = state.nodes;
    if (!nodes) { return; }
    paintTiles(nodes.tiles);
    paintStatus(nodes.status);
    paintReadout(nodes.readout);
    paintChart(nodes.level);
    paintTravel(nodes.travel);
    paintChanges(nodes.changes);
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
    // Two columns, as the mockup: the Tune panel on the left, and on the right the
    // tiles, the level chart, the cone travel and what this tweak changed.  Every
    // number is the model's; this file only places them.
    var tune = el('aside', { class: 'bench-tune', 'aria-label': 'Tune' }, [
      el('div', { class: 'bench-tune-head' }, [
        el('h2', { class: 'bench-title', text: 'Tune' }),
        el('span', { class: 'chip optional', text: 'live 1-D preview' })
      ]),
      controls,
      el('div', { class: 'bench-actions' }, [resetBtn, save])
    ]);

    var status = el('div', { class: 'muted bench-status', id: 'bench-status' });
    var readout = el('div', { class: 'muted bench-readout', hidden: 'hidden' });
    var level = el('div', { class: 'chart-box', 'role': 'group',
                           'aria-label': 'Level' });
    var travel = el('div', { class: 'chart-box', 'role': 'group',
                            'aria-label': 'Cone travel' });
    var changes = el('div', { class: 'chart-box bench-changes',
                              'role': 'group', 'aria-label': 'What changed' });
    var main = el('div', { class: 'bench-main' }, []);
    var tiles = el('div', { class: 'bench-tiles' });
    main.appendChild(tiles);
    main.appendChild(status);
    main.appendChild(readout);
    main.appendChild(level);
    main.appendChild(travel);
    main.appendChild(changes);

    box.appendChild(tune);
    box.appendChild(main);
    pane.appendChild(box);
    state.nodes = { pane: pane, rows: rows, status: status, readout: readout,
                    tiles: tiles, level: level, travel: travel,
                    changes: changes };
    // The mockup's bench opens with a curve on it, so one preview runs on load.
    if (!Object.keys(state.overrides).length) { schedule(); }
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
