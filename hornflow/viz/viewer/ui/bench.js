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

  var el = window.HornflowDom.el;

  var post = window.HornflowDom.post;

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

  var fmt = window.HornflowDom.fmt;

  // A slider value as it reads: an enum is its own name, a number is rounded.
  function show(v) {
    if (v === null || v === undefined) { return 'n/a'; }
    return (typeof v === 'number') ? fmt(v, 2) : String(v);
  }

  // The four cards' own headings are the model's (mockup 01, HORN-247): the
  // distance the level was taken at and the power the cone gate reads.  The page
  // places them and never composes a number.
  function heading(part, fallback) {
    var block = ((state.view || {}).bench || {})[part] || {};
    return block.title || fallback;
  }

  function changesHeading() {
    var label = ((state.view || {}).run || {}).label || 'the saved run';
    return 'What changed: against ' + label;
  }

  // One card: a title in sentence case and its content, never a bare chart box
  // (the layout check reads the card each h3 sits in).
  function card(title, kids, attrs) {
    var section = el('section', { class: 'card bench-card' });
    Object.keys(attrs || {}).forEach(function (key) {
      section.setAttribute(key, attrs[key]);
    });
    if (title) {
      section.appendChild(el('h3', { class: 'card-title', text: title }));
    }
    (kids || []).forEach(function (kid) { if (kid) { section.appendChild(kid); } });
    return section;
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
    // Invalidate an in-flight answer immediately, not after the debounce delay.
    state.drawn = state.seq;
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
    // A value the run does not carry arrives as the gate's recommendation.  It is
    // marked as one, and moving the slider takes the mark off: what is on screen
    // is then the owner's value, not the model's proposal (T16 follow-up).
    var mark = el('span', { class: 'chip optional bench-recommended', text: 'recommended',
                            'data-recommended-for': key });
    var input;

    function isRecommended() {
      var list = ((state.view || {}).bench || {}).recommended || [];
      return list.indexOf(key) !== -1 &&
        !Object.prototype.hasOwnProperty.call(state.overrides, key);
    }

    function show() {
      var value = currentValue(key);
      if (spec.kind === 'enum') {
        // an enum reads as itself: Number('exponential') used to print NaN
        readout.textContent = (value === null || value === undefined)
          ? 'not set' : String(value);
      } else {
        readout.textContent = (value === null || value === undefined)
          ? 'not set' : fmt(value, 2);
      }
      mark.hidden = !isRecommended();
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
      var min = start == null ? spec.min : Math.min(spec.min, start);
      var max = start == null ? spec.max : Math.max(spec.max, start);
      // The saved value can fall between slider steps; do not silently snap it.
      var step = start != null && Math.abs((start - min) / spec.step -
        Math.round((start - min) / spec.step)) > 1e-8 ? 'any' : spec.step;
      input = el('input', { class: 'bench-input', type: 'range',
                            min: min, max: max, step: step,
                            value: (start === null || start === undefined)
                              ? '' : start });
      input.addEventListener('input', function () {
        set(key, Number(input.value));
        show();
      });
    }
    label.appendChild(readout);
    label.appendChild(el('span', { class: 'bench-unit', text: spec.unit || '' }));
    label.appendChild(mark);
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

  // The previous completed run of the same brief, as the Diary's own table: the
  // same rows, so the two tabs cannot describe one pair of runs differently
  // (HORN-224).  It sits inside the What changed card, under the tweak's bullets.
  function whatChangedBody(view) {
    var change = ((view || {}).bench || {}).what_changed;
    if (!change) { return null; }
    if (change.rows && change.rows.length) {
      var box = el('div', { 'data-what-changed': 'table' });
      box.appendChild(el('div', { class: 'chart-title',
                                  text: 'Against the previous run of this brief' }));
      var table = el('table', { class: 'data' }, [
        el('tr', {}, [el('th', { text: 'Metric' }),
                      el('th', { class: 'num', text: 'This run' }),
                      el('th', { class: 'num', text: 'Previous run' })])]);
      change.rows.forEach(function (row) {
        var digits = (row.digits === undefined) ? 1 : row.digits;
        var unit = row.unit ? ' ' + row.unit : '';
        table.appendChild(el('tr', {}, [
          el('td', { text: row.label || row.key }),
          el('td', { class: 'num',
                     text: fmt(row.b, digits) + unit }),
          el('td', { class: 'num',
                     text: fmt(row.a, digits) + unit })]));
      });
      box.appendChild(table);
      return box;
    }
    return el('p', { class: 'muted', 'data-what-changed': 'note',
                     text: change.note || '' });
  }

  function staticDl(view) {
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
      var dd = el('dd', { text: value + unit });
      // A recommended value says so here too: the static page shows the same
      // numbers as the live one, and neither may pass a proposal off as a
      // setting the run was solved with (T16 follow-up).
      if ((((view || {}).bench || {}).recommended || []).indexOf(key) !== -1) {
        dd.appendChild(el('span', { class: 'chip optional bench-recommended',
                                    text: 'recommended',
                                    'data-recommended-for': key }));
      }
      list.appendChild(dd);
    });
    return list;
  }

  // The screen's own skeleton, shared by the live and the static page (mockup 01,
  // HORN-247): Tune on the left, then the four tiles, the level card, and the row
  // of the cone travel and what changed cards.  Only the controls (sliders or a
  // table) and the actions differ between the two hosts.
  function paneSkeleton(pane, view, live, controls, actions) {
    var bench = view.bench || {};
    var levelBox = el('div', { class: 'chart-box', role: 'group', 'aria-label': 'Level' });
    var travelBox = el('div', { class: 'chart-box', role: 'group',
                                'aria-label': 'Cone travel' });
    var changesBox = el('div', { class: 'bench-changes-body' });
    var previous = whatChangedBody(view);
    if (previous) { changesBox.appendChild(previous); }
    var drive = bench.drive || {};
    var driveLine = drive.conditions
      ? el('p', { class: 'note muted', 'data-drive': 'level',
                  text: 'The saved reference is ' + drive.conditions + '.' })
      : null;
    var tune = el('aside', { class: 'bench-tune', 'aria-label': 'Tune' }, [
      el('div', { class: 'bench-tune-head' }, [
        el('h2', { class: 'bench-title', text: 'Tune' }),
        el('span', { class: 'chip optional',
                     text: live ? 'live 1-D preview' : 'the run as saved' })]),
      controls,
      amplifierCard(view),
      actions]);
    var tiles = el('div', { class: 'bench-tiles' });
    var status = el('div', { class: 'muted bench-status', id: 'bench-status' });
    var readout = el('div', { class: 'muted bench-readout', hidden: 'hidden' });
    var level = card(heading('level', "Level at this run's distance"),
                     [driveLine, levelBox], { 'data-chart': 'level' });
    var travel = card(heading('travel', 'Cone travel'), [travelBox],
                      { 'data-chart': 'travel' });
    var changed = card(changesHeading(), [changesBox], { 'data-chart': 'changes' });
    var row = el('div', { class: 'bench-cards' }, [travel, changed]);
    var main = el('div', { class: 'bench-main' }, [tiles, status, readout, level]);
    // The 1-D preview understates the mouth-size effect: the 3-D record is
    // what the mouth decision rests on (HORN-180).
    main.appendChild(el('p', { class: 'muted bench-mouth-note',
      text: 'The 1-D preview is an approximation. A 3-D check is separate; ' +
            'the JBL mouth example is not a result for this design.' }));
    main.appendChild(row);
    var oneD = el('div', { class: 'bench-one-d' });
    main.appendChild(oneD);
    var measured = el('div', { class: 'bench-measured' });
    main.appendChild(measured);
    pane.appendChild(el('div', { class: 'bench-shell', 'data-bench': 'shell' },
                        [tune, main]));
    return { pane: pane, status: status, readout: readout, tiles: tiles,
             level: levelBox, travel: travelBox, changes: changesBox,
             oneD: oneD, measured: measured, cardsView: null };
  }

  function staticPane(pane, view) {
    while (pane.firstChild) { pane.removeChild(pane.firstChild); }
    var controls = el('div', { class: 'bench-controls' }, [
      el('div', { class: 'placeholder',
        text: 'Live tuning needs the local host: open this run with ' +
              'python3 -m hornflow.app and the sliders work.' }),
      staticDl(view)]);
    state.nodes = paneSkeleton(pane, view, false, controls, el('div'));
    state.view = view;
    state.result = null;
    paintTiles(state.nodes.tiles);
    paintChart(state.nodes.level);
    paintTravel(state.nodes.travel);
    paintChanges(state.nodes.changes);
    paintCards();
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
      box.appendChild(el('div', { class: 'muted',
        text: 'Move a slider to see the preview curve.' }));
      return;
    }
    function conditions(c) {
      return (c.drive_vrms == null ? 'voltage unknown' : fmt(c.drive_vrms, 2) + ' V')
        + ', ' + (c.distance_m == null ? 'distance unknown' : fmt(c.distance_m, 2) + ' m');
    }
    var sameGrid = !live || !ghost || (live.f_hz.length === ghost.f_hz.length &&
      live.f_hz.every(function (f, i) { return f === ghost.f_hz[i]; }));
    var series = [];
    if (ghost && sameGrid) {
      series.push({ name: 'reference (' + conditions(ghost) + ')', y: ghost.spl_db,
                    style: 'ghost', tone: 'ghost' });
    }
    if (live) {
      series.push({ name: 'variant (' + conditions(live) + ')', y: live.spl_db, style: 'solid',
                    tone: 'model' });
    }
    var measured = (state.view || {}).measurement;
    var measuredFits = measured && Array.isArray(measured.f_hz) &&
      Array.isArray(measured.spl_db) && source.f_hz &&
      measured.spl_db.length === source.f_hz.length &&
      measured.f_hz.length === source.f_hz.length &&
      measured.f_hz.every(function (f, i) { return f === source.f_hz[i]; });
    if (measuredFits) {
      series.push({ name: 'MEASURED (' +
                    (measured.chart_vrms == null ? 'voltage unknown'
                     : fmt(measured.chart_vrms, 2) + ' V') + ', ' +
                    (measured.model_distance_m == null ? 'distance unknown'
                     : fmt(measured.model_distance_m, 2) + ' m') + ')',
                    y: measured.spl_db, style: 'solid',
                    tone: 'measured' });
    }
    var band = source.band_hz;
    if (window.HornflowCharts) {
      var chart = window.HornflowCharts.line(box, {
        x: source.f_hz, xLog: true,
        xLabel: 'Frequency (Hz)', yLabel: 'Level (dB)',
        band: band, series: series, hLines: []
      });
      // The measured series is an overlay on the model curve: the test and the
      // reader both find it on the chart's own box.
      if (chart && measuredFits && chart.root) {
        chart.root.setAttribute('data-measured', 'overlay');
      }
      if (!sameGrid) {
        box.appendChild(el('p', { class: 'note muted',
          text: 'Reference omitted: its frequency grid differs from the preview.' }));
      }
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
    if (!source) {
      box.appendChild(el('div', { class: 'muted', text: 'No travel curve in this run.' }));
      return;
    }
    var series = [];
    var sameGrid = !live || !ghost || (live.f_hz.length === ghost.f_hz.length &&
      live.f_hz.every(function (f, i) { return f === ghost.f_hz[i]; }));
    function voltage(c) {
      return c.drive_vrms == null ? 'voltage unknown' : fmt(c.drive_vrms, 2) + ' V';
    }
    if (ghost && live && sameGrid) {
      series.push({ name: 'reference (' + voltage(ghost) + '): without high-pass',
                    y: ghost.excursion_peak_mm,
                    style: 'ghost', tone: 'ghost' });
    }
    if (source.excursion_peak_hp_mm) {
      series.push({ name: (live ? 'variant' : 'reference') + ' (' + voltage(source) +
                          '): with high-pass', y: source.excursion_peak_hp_mm,
                    style: 'solid', tone: 'model' });
    }
    series.push({ name: (live ? 'variant' : 'reference') + ' (' + voltage(source) +
                        '): without high-pass',
                  y: source.excursion_peak_mm, style: live ? 'solid' : 'ghost',
                  tone: live ? 'model' : 'ghost' });
    var hLines = [];
    if (typeof source.xmax_one_way_peak_mm === 'number') {
      // The limit is drawn and named in the failing colour, the same one the
      // legend entry for it uses (T16 follow-up).
      hLines.push({ y: source.xmax_one_way_peak_mm,
                    label: 'Xmax ' + fmt(source.xmax_one_way_peak_mm, 2) + ' mm',
                    tone: 'bad' });
    }
    if (window.HornflowCharts) {
      window.HornflowCharts.line(box, {
        x: source.f_hz, xLog: true, band: source.band_hz,
        xLabel: 'Frequency (Hz)', yLabel: 'Travel (mm)',
        series: series, hLines: hLines
      });
    }
    if (!sameGrid) {
      box.appendChild(el('p', { class: 'note muted',
        text: 'Reference omitted: its frequency grid differs from the preview.' }));
    }
  }

  // What this tweak changed, in the sliders' own words: the labels and the run's
  // values come from the model, the comparison is formatting.  The previous run's
  // own table stays under the bullets (HORN-224, HORN-247).
  function paintChanges(node) {
    while (node.firstChild) { node.removeChild(node.firstChild); }
    var view = state.view || {};
    var applied = (state.result && state.result.overrides) || {};
    var keys = Object.keys(applied).sort();
    if (!keys.length) {
      node.appendChild(el('p', { class: 'muted',
        text: state.result ? 'Nothing: every slider is where the run left it.'
                           : 'No preview yet: move a slider to see what it changes.' }));
    } else {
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
    var previous = whatChangedBody(view);
    if (previous) { node.appendChild(previous); }
  }

  function paintTiles(node) {
    if (!node) { return; }
    while (node.firstChild) { node.removeChild(node.firstChild); }
    // The shared tile renderer. With a preview on screen the four tiles are the
    // preview's numbers; without one they are the saved run's. They used to be
    // built once from the run, so the curve answered the slider and the tiles
    // above it did not (whole-phase review, item 6).
    var headline = (state.result && state.result.headline) ||
                   (state.view || {}).headline || [];
    node.appendChild(window.HornflowDom.tiles({ headline: headline }));
  }

  // The measured curve and the import that produced it (Phase 5, Task 5).  The
  // overlay itself is drawn by paintChart; T4 (HORN-185) turns the form into the
  // dialog the 01 mockup shows.
  function measurementCard(view) {
    var m = (view || {}).measurement;
    if (!m) { return null; }
    var box = el('section', { class: 'card', 'data-measured': 'section' }, [
      el('div', { class: 'card-head' }, [
        el('h2', { class: 'card-title', text: 'Measured against modelled' }),
        el('span', { class: 'chip validated', text: m.label || 'MEASURED' })])]);
    box.appendChild(el('p', { class: 'note muted',
      text: (m.source_name || 'measurement') + ': ' + fmt(m.distance_m, 2) +
            ' m, ' + fmt(m.drive_vrms, 2) + ' V rms' +
            (m.on_ground ? ', on the ground' : ', free space') }));
    if (m.drive_note) { box.appendChild(el('p', { class: 'note muted', text: m.drive_note })); }
    box.appendChild(el('p', { class: 'note muted',
      text: 'worst ' + fmt(m.worst_db, 2) + ' dB at ' + fmt(m.worst_hz, 0) + ' Hz' }));
    (m.rules || []).forEach(function (rule) {
      box.appendChild(el('p', { class: 'note muted', text: 'rule: ' + rule }));
    });
    (m.warnings || []).forEach(function (warning) {
      box.appendChild(el('p', { class: 'note muted', text: 'warning: ' + warning }));
    });
    var table = el('table', { class: 'data' }, [
      el('tr', {}, [el('th', { text: 'Third octave (Hz)' }),
                    el('th', { class: 'num', text: 'Mean deviation (dB)' })])]);
    (m.third_octave || []).forEach(function (row) {
      table.appendChild(el('tr', {}, [
        el('td', { class: 'num', text: fmt(row.hz, 0) }),
        el('td', { class: 'num', text: fmt(row.mean_db, 2) })]));
    });
    box.appendChild(table);
    if (m.three_d) {
      box.appendChild(el('p', { class: 'note muted',
        text: '3-D: ' + (m.three_d.badge || '') }));
      var three = el('table', { class: 'data' }, [
        el('tr', {}, [el('th', { text: 'Third octave (Hz)' }),
                      el('th', { class: 'num', text: 'Mean deviation (dB)' }),
                      el('th', { text: 'Badge' })])]);
      (m.three_d.rows || []).forEach(function (row) {
        three.appendChild(el('tr', {}, [
          el('td', { class: 'num', text: fmt(row.hz, 0) }),
          el('td', { class: 'num', text: fmt(row.mean_db, 2) }),
          el('td', { text: row.badge || m.three_d.badge || '' })]));
      });
      box.appendChild(three);
    }
    return box;
  }

  // Add measurement is a secondary button that opens the platform's own dialog
  // (mockup 01-bench); the form is the Phase 5 import and nothing else changed.
  function importForm(view, meta, note) {
    var form = el('form', { 'data-import': 'form' }, []);
    var file = el('input', { type: 'file', name: 'measurement_file',
                             accept: '.txt,.csv' });
    var distance = el('input', { type: 'number', name: 'measurement_distance',
                                 step: '0.01', min: '0.1',
                                 placeholder: 'distance (m)' });
    var drive = el('input', { type: 'number', name: 'measurement_drive',
                              step: '0.01', min: '0.01',
                              placeholder: 'drive (V rms)' });
    var ground = el('input', { type: 'checkbox', name: 'measurement_ground' });
    var button = el('button', { class: 'btn-secondary', type: 'submit' },
                    [el('span', { text: 'Import' })]);
    form.appendChild(file);
    form.appendChild(distance);
    form.appendChild(drive);
    form.appendChild(el('label', {}, [ground, el('span', { text: ' on the ground' })]));
    form.appendChild(button);
    form.appendChild(note);
    form.addEventListener('submit', function (event) {
      event.preventDefault();
      if (distance.value === '') {
        note.textContent = 'give the measurement distance in metres';
        return;
      }
      if (drive.value === '') {
        note.textContent = 'give the measurement drive in V rms';
        return;
      }
      var chosen = file.files && file.files[0];
      if (!chosen) {
        note.textContent = 'choose a REW text export';
        return;
      }
      var reader = new FileReader();
      reader.onload = function () {
        post(meta.action, {
          text: String(reader.result), source_name: chosen.name,
          distance_m: Number(distance.value), drive_vrms: Number(drive.value),
          on_ground: ground.checked
        }).then(function () {
          return fetch('/api/view');
        }).then(function (response) {
          return response.ok ? response.json() : null;
        }).then(function (next) {
          if (next && window.HornflowApplyView) { window.HornflowApplyView(next); }
        }).catch(function (error) {
          note.textContent = error.message || 'the import failed';
        });
      };
      reader.readAsText(chosen);
    });
    return form;
  }

  function importDialog(view) {
    var meta = (view || {}).measurement_import || {};
    if (!meta.enabled) { return null; }
    var note = el('div', { class: 'note muted', 'data-import': 'note' });
    var dialog = el('dialog', { 'data-import': 'dialog' }, [
      el('div', { class: 'card-head' }, [
        el('h2', { class: 'card-title', text: 'Add a measurement' })]),
      el('p', { class: 'note muted',
                text: 'A REW text export, its distance and the drive it was measured at. ' +
                      'The curve joins the level chart as measured.' }),
      importForm(view, meta, note), note,
      (function () {
        var close = el('button', { class: 'btn-secondary', type: 'button',
                                   text: 'Close' });
        close.addEventListener('click', function () { dialog.close(); });
        return close;
      }())
    ]);
    return dialog;
  }

  // The 1-D model check's own sentence (ADR-0018): it describes the 1-D model,
  // so it sits under the 1-D curves and is never a verdict on the 3-D solve.
  function oneDNote(view) {
    var text = (view || {}).one_d_note;
    return text ? el('p', { class: 'note muted one-d-note', 'data-one-d': 'note',
                            text: text }) : null;
  }

  // The amplifier and the high-pass the run was solved with: the model's values,
  // printed beside the sliders they belong to (mockup 01, HORN-247).  The sliders
  // still edit the same numbers; this block is the aside's readout of them, with
  // the mark that says the high-pass is the gate's recommendation.
  function amplifierCard(view) {
    var bench = view.bench || {};
    var values = benchValues(view);
    var recommended = bench.recommended || [];
    var power = (bench.travel || {}).power_w;
    var volts = values['simulation.amp_max_vrms'];
    var fc = values['simulation.highpass.fc_hz'];
    var order = values['simulation.highpass.order'];
    function part(number, unit, digits) {
      return (number === null || number === undefined)
        ? 'not set' : fmt(number, digits) + ' ' + unit;
    }
    var list = el('div', { class: 'bench-amplifier', 'data-amplifier': 'values' });
    var rows = 0;
    if (power !== null && power !== undefined || volts !== null && volts !== undefined) {
      list.appendChild(el('div', { class: 'bench-amp-row' }, [
        el('span', { text: 'Full power' }),
        el('span', { class: 'bench-amp-value', 'data-amp': 'power',
                     text: (power === null || power === undefined
                            ? '' : fmt(power, 0) + ' W, ') +
                           part(volts, 'V rms', 1) })]));
      rows += 1;
    }
    if (fc !== null && fc !== undefined || order !== null && order !== undefined) {
      var corner = el('div', { class: 'bench-amp-row' }, [
        el('span', { text: (recommended.indexOf('simulation.highpass.fc_hz') !== -1
                            ? 'Recommended DSP high-pass' : 'DSP high-pass') }),
        el('span', { class: 'bench-amp-value', 'data-amp': 'highpass',
                     text: part(fc, 'Hz', 0) +
                           (order === null || order === undefined
                            ? '' : ' · order ' + String(order)) })]);
      if (recommended.indexOf('simulation.highpass.fc_hz') !== -1) {
        corner.setAttribute('data-recommended', 'highpass');
      }
      list.appendChild(corner);
      rows += 1;
    }
    if (!rows) { return null; }
    return el('div', { class: 'bench-amp' }, [
      el('h3', { class: 'bench-subtitle', text: 'Your amplifier' }), list]);
  }

  // The measured card, the import form and the 1-D note belong to the view, not
  // to a preview answer: they are rebuilt only when the view object changes, so
  // a half-typed import survives the next preview.
  function paintCards() {
    var nodes = state.nodes;
    if (!nodes || nodes.cardsView === state.view) { return; }
    nodes.cardsView = state.view;
    [nodes.measured, nodes.oneD].forEach(function (node) {
      while (node.firstChild) { node.removeChild(node.firstChild); }
    });
    var measured = measurementCard(state.view);
    if (measured) { nodes.measured.appendChild(measured); }
    var note = oneDNote(state.view);
    if (note) { nodes.oneD.appendChild(note); }
  }

  function paint() {
    var nodes = state.nodes;
    if (!nodes || !nodes.rows) { return; }
    paintTiles(nodes.tiles);
    paintStatus(nodes.status);
    paintReadout(nodes.readout);
    paintChart(nodes.level);
    paintTravel(nodes.travel);
    paintChanges(nodes.changes);
    paintCards();
    Object.keys(nodes.rows).forEach(function (key) { nodes.rows[key].show(); });
  }

  function buildLive(pane, view) {
    while (pane.firstChild) { pane.removeChild(pane.firstChild); }
    var bench = view.bench || {};
    var controls = el('div', { class: 'bench-controls' });
    var rows = {};
    // A slider whose value the run does not carry is still a control: it says
    // "not set" and stays usable (T16).
    Object.keys(bench.sliders || {}).forEach(function (key) {
      rows[key] = row(key, bench.sliders[key]);
      controls.appendChild(rows[key].node);
    });
    var resetBtn = el('button', { class: 'btn btn-secondary', type: 'button',
                                  text: 'Reset' });
    resetBtn.addEventListener('click', function () { reset(); });
    var save = el('button', { class: 'btn btn-primary bench-save', type: 'button',
                              text: 'Save as new run' });
    var variantName = el('input', { class: 'bench-variant-name',
                                    type: 'text', maxlength: '100',
                                    placeholder: 'Variant name (optional)',
                                    'aria-label': 'Variant name' });
    var saveStatus = el('span', { class: 'note', role: 'status' });
    if (bench.can_save_variant) {
      save.addEventListener('click', function () {
        var current = state.view;
        if (!current || !current.run) { return; }
        save.disabled = true;
        saveStatus.textContent = 'Starting the variant...';
        post('/api/variant', { run_id: current.run.run_id,
                               overrides: state.overrides, name: variantName.value })
          .then(function (out) {
            state.error = null;
            state.result = null;
            paint();
            saveStatus.textContent = (out.notice || {}).text || 'Variant started.';
            if (window.HornflowPoll) { window.HornflowPoll(true); }
          })
          .catch(function (err) {
            save.disabled = false;
            saveStatus.textContent = 'Could not save variant: ' + err.message;
          });
      });
    } else {
      save.setAttribute('disabled', 'disabled');
      save.setAttribute('title',
        'Saving a variant as a new run arrives next (HORN-56).');
    }
    // Two columns, as the mockup: the Tune panel on the left, and on the right the
    // tiles, the level chart, then the cone travel and what this tweak changed.
    // Every number is the model's; this file only places them.
    var dialog = importDialog(view);
    var actions = [variantName, save, resetBtn, saveStatus];
    if (dialog) {
      var add = el('button', { class: 'btn btn-secondary', type: 'button',
                               text: 'Add a measurement' });
      add.addEventListener('click', function () { dialog.showModal(); });
      actions.push(add);
    }
    var buttons = el('div', { class: 'bench-actions' }, actions);
    if (dialog) { buttons.appendChild(dialog); }
    state.nodes = paneSkeleton(pane, view, true, controls, buttons);
    state.nodes.rows = rows;
    paint();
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
    // A skeleton without rows is the static (snapshot) pane: the live host has
    // arrived, so build the live one over it.  Without this a page opened on
    // Bench with no run threw in paint() and the view apply stopped half way.
    if (!state.nodes || state.nodes.pane !== pane || !state.nodes.rows) {
      buildLive(pane, v);
    }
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
