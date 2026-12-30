/* The Diary tab: what was tried, how two runs differ, how they overlay.
 *
 * Every list, number and refusal comes from the model (`/api/diary*`); this file
 * only renders it (ADR-0013).  A note is the one write, and the model decides
 * whether it may happen at all.
 */
(function () {
  'use strict';

  var DEBOUNCE_NONE = null;

  var el = window.HornflowDom.el;

  function get(url) {
    return fetch(url, { cache: 'no-store', credentials: 'same-origin' })
      .then(function (r) {
        return r.json().then(function (j) {
          if (!r.ok) {
            var err = (j && j.error) || {};
            throw new Error(err.message || ('HTTP ' + r.status));
          }
          return j;
        });
      });
  }

  var post = window.HornflowDom.post;

  var fmt = window.HornflowDom.fmt;

  // A missing value is a gap, not the word "null" in a table cell.
  function show(v) {
    return (v === null || v === undefined) ? 'n/a' : String(v);
  }

  var state = {
    data: null,
    a: null,
    b: null,
    diff: null,
    overlay: null,
    compare: null,
    error: null,
    note: '',
    seq: 0                 // the pick whose answer is allowed on screen
  };

  function pane() { return document.getElementById('pane-diary'); }

  // A run's moment as a reader's date and time, in the browser's own zone: the
  // stored value is UTC, and printing it raw showed an ISO timestamp instead of a
  // date (T16, HORN-204).
  function when(iso) {
    if (!iso) { return ''; }
    var moment = new Date(iso);
    if (isNaN(moment.getTime())) { return String(iso); }
    return moment.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' }) +
           ', ' + moment.toLocaleTimeString('en-GB', { hour: '2-digit',
                                                      minute: '2-digit' });
  }

  function timelineRow(row, withActions) {
    var line = el('div', { class: 'diary-row', 'data-run': row.run_id });
    line.appendChild(el('div', { class: 'diary-head' }, [
      el('strong', { text: row.label || row.run_id }),
      el('span', { class: 'muted', text: ' ' + (row.status || '') }),
      el('span', { class: 'muted', text: row.created_utc ? ' ' + when(row.created_utc) : '' })
    ]));
    var head = row.headline || {};
    line.appendChild(el('div', { class: 'muted',
      text: 'mean ' + fmt(head.spl_mean_db, 1) + ' dB' +
            (head.spl_mean_label ? ' ' + head.spl_mean_label : '') +
            ', outside ' +
            (head.outside_mm === null || head.outside_mm === undefined
              ? 'n/a' : head.outside_mm + ' mm') }));
    var badges = el('div', { class: 'diary-badges' });
    (row.badges || []).forEach(function (badge) {
      badges.appendChild(el('span', { class: 'chip optional', text: badge.text }));
    });
    line.appendChild(badges);
    if (row.note) { line.appendChild(el('div', { class: 'muted', text: row.note })); }
    if (withActions !== false) {
      var pickers = el('div', { class: 'diary-actions' });
      ['a', 'b'].forEach(function (which) {
        var chosen = (state.picks || {})[which] === row.run_id;
        var btn = el('button', { class: 'btn', type: 'button',
                                 'data-pick': which,
                                 'aria-pressed': chosen ? 'true' : 'false',
                                 text: chosen ? 'Chosen as ' + which.toUpperCase()
                                              : 'Compare ' + which.toUpperCase() });
        btn.addEventListener('click', function () { pick(which, row.run_id); });
        pickers.appendChild(btn);
      });
      line.appendChild(pickers);
    }
    return line;
  }

  function diffTable(diff) {
    if (!diff) { return null; }
    var box = el('div', { class: 'table-box' });
    if (!diff.rows) {
      box.appendChild(el('div', { class: 'muted', text: diff.reason || 'no snapshot' }));
      return box;
    }
    if (!diff.rows.length) {
      box.appendChild(el('div', { class: 'muted',
        text: 'The two runs have identical inputs.' }));
      return box;
    }
    var table = el('table', { class: 'data' }, [
      el('tr', {}, [el('th', { text: 'Input' }), el('th', { text: 'A' }),
                    el('th', { text: 'B' })])
    ]);
    diff.rows.forEach(function (row) {
      table.appendChild(el('tr', {}, [
        el('td', { text: row.label || row.key }),
        el('td', { text: show(row.a) }),
        el('td', { text: show(row.b) })
      ]));
    });
    box.appendChild(table);
    return box;
  }

  // The previous run's input diff, as mockup 04 draws it: what changed, with the
  // two runs' labels over their own columns.  The rows and the labels are the
  // model's (views/diary.py, HORN-247).
  function previousDiff(change) {
    if (!change) { return null; }
    if (!change.rows) {
      return el('p', { class: 'muted', text: change.reason || 'no snapshot' });
    }
    if (!change.rows.length) {
      return el('p', { class: 'muted', text: 'The two runs have identical inputs.' });
    }
    var table = el('table', { class: 'data' }, [
      el('tr', {}, [el('th', { text: 'Input' }),
                    el('th', { text: change.label_a || 'before' }),
                    el('th', { text: change.label_b || 'this run' })])]);
    change.rows.forEach(function (row) {
      table.appendChild(el('tr', {}, [
        el('td', { text: row.label || row.key }),
        el('td', { text: show(row.a) }),
        el('td', { text: show(row.b) })]));
    });
    return table;
  }

  function overlayChart(overlay) {
    var box = el('div', { class: 'charts' });
    if (overlay && overlay.title) {
      box.appendChild(el('div', { class: 'muted', 'data-drive': 'level',
                                  text: overlay.title + '.' }));
    } else {
      var drive = driveLine(state.view || {});
      if (drive) { box.appendChild(drive); }
    }
    if (overlay && overlay.refused) {
      box.appendChild(el('div', { class: 'muted diary-refusal',
                                  text: overlay.refused }));
      return box;
    }
    if (!overlay || !overlay.series || !overlay.series.length) {
      box.appendChild(el('div', { class: 'muted',
        text: 'Pick two runs to overlay their level curves.' }));
      return box;
    }
    // The model names which curve is A and which is B, and the drive each was
    // drawn at; the chart only places one letter in front of that name.
    function nameOf(s, i) { return (i === 0 ? 'A · ' : 'B · ') +
                                    (s.label || s.run_id); }
    function driveOf(s) {
      var drive = s.drive_vrms == null ? 'simulation voltage not stored'
        : fmt(s.drive_vrms, 2) + ' V';
      var distance = s.distance_m == null ? 'distance not stored'
        : fmt(s.distance_m, 1) + ' m';
      return drive + ', ' + distance;
    }
    var legend = el('div', { class: 'chart-legend' });
    overlay.series.forEach(function (s, i) {
      // The swatch is drawn like its line: the model's cyan solid for A, the
      // grey ghost dashed for B, the same tone and dash the series carries below
      // (T16 follow-up).
      var tone = i === 0 ? 'model' : 'ghost';
      legend.appendChild(el('span', { class: 'legend-item' }, [
        el('span', { class: 'legend-swatch ' + tone + (i === 0 ? '' : ' dashed'),
                     'data-tone': tone, 'data-dash': i === 0 ? '0' : '1' }),
        el('span', { text: nameOf(s, i) + ' (' + driveOf(s) + ')' })
      ]));
    });
    box.appendChild(legend);
    var series = overlay.series.map(function (s, i) {
      return { name: nameOf(s, i), y: s.spl_db, style: i === 0 ? 'solid' : 'dashed',
               tone: i === 0 ? 'model' : 'ghost' };
    });
    if (window.HornflowCharts) {
      window.HornflowCharts.line(box, { x: overlay.series[0].f_hz, xLog: true,
                                        xLabel: overlay.x_label,
                                        yLabel: overlay.y_label, series: series,
                                        legend: false });
    }
    return box;
  }


  // The level curve's own conditions, the same words the Bench prints (HORN-224).
  function driveLine(view) {
    var drive = ((view || {}).diary || {}).drive ||
                (((view || {}).tables || {}).diary || {}).drive || {};
    if (!drive.conditions) { return null; }
    return el('div', { class: 'muted', 'data-drive': 'level',
                       text: 'The level curve is ' + drive.conditions + '.' });
  }

  function noteBox(view) {
    var runId = (view.run || {}).run_id;
    var box = el('div', { class: 'diary-note' }, [
      el('label', { class: 'sub muted', text: 'Your note, kept with the run' })
    ]);
    var area = el('textarea', { class: 'diary-text', rows: '3',
      placeholder: 'What did you try, and what did it show?' });
    area.value = state.note || '';
    area.addEventListener('input', function () { state.note = area.value; });
    var save = el('button', { class: 'btn primary', type: 'button', text: 'Save note' });
    save.addEventListener('click', function () { saveNote(view); });
    box.appendChild(area);
    box.appendChild(el('div', { class: 'diary-actions' }, [
      save,
      el('span', { class: 'sub muted',
                   text: 'Inputs of every run are kept with it, so any run can ' +
                         'be rerun exactly.' })]));
    if (!runId) {
      save.setAttribute('disabled', 'disabled');
      save.setAttribute('title', 'A note belongs to a run; open one first.');
    }
    return box;
  }

  // Two designs side by side: every number the model sent, the difference it signed,
  // the side it named and the badge for where the number comes from.  The page formats
  // and places; it derives nothing (HORN-231).
  function compareTable(compare) {
    if (!compare) { return null; }
    var box = tableCard('Designs side by side');
    box.setAttribute('data-compare', 'card');
    if (!compare.rows) {
      box.appendChild(el('p', { class: 'note muted',
        text: compare.reason || 'no comparison' }));
      return box;
    }
    if (compare.a || compare.b) {
      box.appendChild(el('p', { class: 'note', 'data-compare': 'names', text:
        'A: ' + ((compare.a || {}).label || 'not named') + '.  B: ' +
        ((compare.b || {}).label || 'not named') + '.' }));
    }
    if (compare.note) {
      // One sentence for the two mouths, above the table and never on a row
      // (mockup 08, round 3).
      box.appendChild(el('p', { class: 'compare-note', 'data-compare': 'mouth-note',
                                text: compare.note }));
    }
    function value(row, number, words) {
      if (number === null || number === undefined) {
        return words || 'no 3-D result yet';
      }
      return window.HornflowDom.fmt(number, row.digits) +
             (row.unit ? ' ' + row.unit : '');
    }
    function signed(row) {
      var d = row.delta;
      if (d === null || d === undefined) { return 'n/a'; }
      var text = window.HornflowDom.fmt(Math.abs(d), row.digits);
      return (d > 0 ? '+' : d < 0 ? '-' : '') + text +
             (row.unit ? ' ' + row.unit : '');
    }
    function tableFor(rows, heading) {
      if (heading) {
        box.appendChild(el('h3', { class: 'k', 'data-compare': 'group', text: heading }));
      }
      var only_model = heading === 'Quick 1-D model only';
      var table = el('table', { class: 'data compare-table' +
                                (only_model ? ' compare-model' : ''),
                                'data-compare': 'designs' }, [
        el('tr', {}, [el('th', { text: 'Metric' }),
                      el('th', { class: 'num', text: 'A' }),
                      el('th', { class: 'num', text: 'B' }),
                      el('th', { class: 'num', text: 'B minus A' }),
                      el('th', { text: 'Result' })])]);
      rows.forEach(function (row) {
        var label = el('td', {}, [el('span', { text: row.label })]);
        if (row.note) { label.appendChild(el('div', { class: 'muted', text: row.note })); }
        if (row.badge) {
          label.appendChild(el('div', {}, [
            el('span', { class: 'chip optional', text: row.badge })]));
        }
        table.appendChild(el('tr', { 'data-metric': row.key }, [
          label,
          el('td', { class: 'num', text: value(row, row.a, row.a_text) }),
          el('td', { class: 'num', text: value(row, row.b, row.b_text) }),
          el('td', { class: 'num', text: signed(row) }),
          el('td', { text: row.better_text || '' })]));
      });
      box.appendChild(table);
    }
    // A comparison of two different mouths is read in three blocks: the 3-D
    // numbers decide, the 1-D numbers are the quick model only, then what differs.
    var heading = null;
    var batch = [];
    compare.rows.forEach(function (row) {
      var name = row.group || null;
      if (name !== heading) {
        if (batch.length) { tableFor(batch, heading); }
        batch = [];
        heading = name;
      }
      batch.push(row);
    });
    if (batch.length) { tableFor(batch, heading); }
    return box;
  }

  function labelOf(runId) {
    var rows = (state.data || {}).timeline || [];
    var row = rows.filter(function (r) { return r.run_id === runId; })[0];
    return (row && row.label) || runId;
  }

  // The two picks, named, with the one control that empties them (round 3).
  function picksBar() {
    if (!state.a && !state.b) { return null; }
    var box = el('div', { class: 'diary-picks', 'data-picks': 'row' }, []);
    [['a', 'A'], ['b', 'B']].forEach(function (pair) {
      var id = pair[0] === 'a' ? state.a : state.b;
      box.appendChild(el('span', { class: 'chip optional', 'data-picked': pair[1],
        text: pair[1] + ': ' + (id ? labelOf(id) : 'not picked') }));
    });
    var clear = el('button', { class: 'btn', type: 'button', 'data-clear': 'picks',
                               text: 'Clear comparison' });
    clear.addEventListener('click', clearPicks);
    box.appendChild(clear);
    return box;
  }

  function clearPicks() {
    state.a = null;
    state.b = null;
    state.picks = {};
    state.diff = null;
    state.overlay = null;
    state.compare = null;
    state.error = null;
    // An answer in flight belongs to the picks that were just cleared.
    state.seq += 1;
    render();
  }

  function pick(which, runId) {
    state.picks = state.picks || {};
    state.picks[which] = runId;
    if (which === 'a') { state.a = runId; } else { state.b = runId; }
    state.diff = null;
    state.overlay = null;
    state.compare = null;
    // Every pick is a new question, whether or not it starts a comparison: an
    // answer already in flight belongs to the previous pick and must not paint
    // (HORN-75).
    state.seq += 1;
    // The pick shows on the card at once, before any answer arrives.
    render();
    if (state.a && state.b && state.a !== state.b) {
      var qa = encodeURIComponent(state.a);
      var qb = encodeURIComponent(state.b);
      // One number for this comparison: an answer for an earlier pick must not
      // replace the table or the chart on screen (review of HORN-57).
      var seq = state.seq;
      get('/api/diary/diff?a=' + qa + '&b=' + qb).then(function (d) {
        if (seq !== state.seq) { return; }
        state.diff = d;
        state.error = null;
        render();
      }).catch(function (err) {
        if (seq !== state.seq) { return; }
        state.error = err.message;
        render();
      });
      get('/api/diary/overlay?ids=' + qa + ',' + qb).then(function (o) {
        if (seq !== state.seq) { return; }
        state.overlay = o;
        state.error = null;
        render();
      }).catch(function (err) {
        if (seq !== state.seq) { return; }
        state.error = err.message;
        render();
      });
      get('/api/diary/compare?a=' + qa + '&b=' + qb).then(function (c) {
        if (seq !== state.seq) { return; }
        state.compare = c;
        state.error = null;
        render();
      }).catch(function (err) {
        if (seq !== state.seq) { return; }
        state.error = err.message;
        render();
      });
    }
    render();
  }

  function saveNote(view) {
    var runId = (view.run || {}).run_id;
    if (!runId) { return Promise.reject(new Error('no run on screen')); }
    var text = String(state.note || '').trim();
    if (!text) {
      state.error = 'write something in the note first';
      render();
      return Promise.resolve();
    }
    return post('/api/diary/note', { run_id: runId, text: text })
      .then(function (out) {
        // The note is stored now: the box is empty for the next thought, not
        // filled with the model's echo (review of HORN-57).
        state.note = '';
        state.error = null;
        load();
      })
      .catch(function (err) { state.error = err.message; render(); });
  }

  function load() {
    if (!window.fetch) { return Promise.resolve(); }
    return get('/api/diary').then(function (data) {
      state.data = data;
      state.error = null;
      render();
    }).catch(function (err) {
      state.error = err.message;
      render();
    });
  }

  function staticPane(view) {
    // A file:// page has no host to list the other runs, but the model still
    // knows the one it was written for: show it, and say what needs the host.
    // Same two columns and cards as the live page (mockup 04, HORN-247).
    var shell = el('div', { class: 'diary-shell', 'data-diary': 'shell' });
    shell.appendChild(timelineSide(view));
    var main = el('div', { class: 'diary-main' });
    var top = topCard(view);
    if (top) { main.appendChild(top); }
    main.appendChild(el('p', { class: 'placeholder',
      text: 'Comparing runs and adding a note need the local host: open this '
            + 'run with python3 -m hornflow.app.' }));
    main.appendChild(whatChangedCard(view));
    main.appendChild(overlayCard(view));
    main.appendChild(sectionCard('Why this run was chosen', [
      el('p', { class: 'muted',
                text: 'The note belongs to the run and needs the local host.' })]));
    main.appendChild(architectureCard(view));
    main.appendChild(sensitivityCard(view));
    shell.appendChild(main);
    return shell;
  }

  // One card: a title in sentence case and its content (the layout check reads the
  // card each h3 sits in, mockup 04).
  function sectionCard(title, kids, attrs) {
    var section = el('section', { class: 'card diary-card' });
    Object.keys(attrs || {}).forEach(function (key) {
      section.setAttribute(key, attrs[key]);
    });
    if (title) {
      section.appendChild(el('h3', { class: 'card-title', text: title }));
    }
    (kids || []).forEach(function (kid) { if (kid) { section.appendChild(kid); } });
    return section;
  }

  function timelineSide(view) {
    var side = el('aside', { class: 'diary-side', 'aria-label': 'Timeline' });
    side.appendChild(el('h2', { class: 'card-title', text: 'Timeline' }));
    var list = el('div', { class: 'diary-list' });
    // The host's list when it has arrived; until then the view's own run, so the
    // screen never says it carries no run while the run is on it (HORN-249).
    var loaded = (state.data && (state.data.timeline || []).length)
      ? state.data.timeline : null;
    var rows = loaded || ((view || {}).diary || {}).timeline || [];
    rows.forEach(function (row) {
      list.appendChild(timelineRow(row, (view || {}).host === 'local'));
    });
    if (!rows.length) {
      list.appendChild(el('div', { class: 'muted', text: 'This page carries no run of its own.' }));
    }
    side.appendChild(list);
    return side;
  }

  // The three lines the mockup puts on top, in their own card: the design, the
  // open question and the next step, all worded by the model (T5, HORN-186).
  function topCard(view) {
    var top = ((view || {}).diary || {}).top;
    if (!top) { return null; }
    var box = el('div', { class: 'diary-top', 'data-diary': 'top' }, []);
    [["Current design", top.current_design],
     ["Open question", top.open_question],
     ["Next step", top.next_step]].forEach(function (row) {
      box.appendChild(el('div', { class: 'diary-top-item' }, [
        el('span', { class: 'sub muted', text: row[0] }),
        el('span', { class: 'diary-top-value', text: row[1] })]));
    });
    return el('section', { class: 'card diary-stand' }, [box]);
  }

  function whatChangedCard(view) {
    var previous = ((view || {}).diary || {}).what_changed;
    var title = (previous && previous.heading) || 'What changed';
    var body;
    if (state.diff) { body = diffTable(state.diff); }
    else if (previous) { body = previousDiff(previous); }
    else {
      body = el('p', { class: 'muted',
        text: 'No earlier run of this brief to compare yet.' });
    }
    return sectionCard(title, [body], { 'data-diary': 'changed' });
  }

  function overlayCard(view) {
    var overlay = state.overlay || ((view || {}).diary || {}).overlay;
    return sectionCard('Level, overlaid', [overlayChart(overlay)],
                       { 'data-diary': 'overlay' });
  }

  function whyCard(view) {
    return sectionCard('Why this run was chosen', [noteBox(view)],
                       { 'data-diary': 'why' });
  }

  // Two runs picked: the one full-width comparison card mockup 08 draws, with
  // the picks and the one control that empties them (round 3).
  function comparisonScreen(view) {
    var card = compareTable(state.compare);
    if (!card) { return null; }
    var picks = picksBar();
    if (picks) { card.insertBefore(picks, card.children[1] || null); }
    return el('div', { class: 'diary-compare', 'data-diary': 'compare' }, [card]);
  }

  function twoColumnScreen(view) {
    var shell = el('div', { class: 'diary-shell', 'data-diary': 'shell' });
    shell.appendChild(timelineSide(view));
    var main = el('div', { class: 'diary-main' });
    if (state.error) {
      main.appendChild(el('div', { class: 'bench-status bad', text: state.error }));
    }
    var top = topCard(view);
    if (top) { main.appendChild(top); }
    var picks = picksBar();
    if (picks) { main.appendChild(picks); }
    var row = el('div', { class: 'diary-cards' },
                 [whatChangedCard(view), overlayCard(view)]);
    main.appendChild(row);
    main.appendChild(whyCard(view));
    main.appendChild(architectureCard(view));
    main.appendChild(sensitivityCard(view));
    shell.appendChild(main);
    return shell;
  }

  function render(view) {
    var host = pane();
    if (!host) { return; }
    if (view) { state.view = view; }
    view = state.view || window.HornflowView || {};
    while (host.firstChild) { host.removeChild(host.firstChild); }
    if (view.host !== 'local') { host.appendChild(staticPane(view)); return; }
    // Two runs picked and their comparison answered: the full-width screen of
    // mockup 08.  A compare that has no rows (a refusal) keeps the two columns,
    // where the diff and the overlay still say what they know (mockup 04).
    var answered = state.a && state.b && state.compare && state.compare.rows;
    var compare = answered ? comparisonScreen(view) : null;
    host.appendChild(compare || twoColumnScreen(view));
  }


  // The architecture and sensitivity tables moved here from Results (T1): they
  // describe the run on screen, so they sit under its card.  Every sentence and
  // every score is the model's (`view.tables`).
  function tableCard(title, note) {
    var box = el('section', { class: 'card' }, [
      el('div', { class: 'card-head' }, [
        el('h2', { class: 'card-title', text: title })])]);
    if (note) { box.appendChild(el('p', { class: 'note muted', text: note })); }
    return box;
  }

  function architectureCard(view) {
    var tables = (view || {}).tables || {};
    var rows = tables.architecture || [];
    var box = tableCard('Architecture comparison', tables.winner_note || '');
    var table = el('table', { class: 'data' }, [
      el('tr', {}, [el('th', { text: 'Architecture' }),
                    el('th', { text: 'Feasible' }),
                    el('th', { class: 'num', text: 'Raw score' }),
                    el('th', { class: 'num', text: 'Score' })])]);
    rows.forEach(function (row) {
      table.appendChild(el('tr', { class: row.decisive ? 'decisive' : '' }, [
        el('td', { text: (row.display_name || '') + (row.decisive ? ' (best)' : '') }),
        el('td', { text: row.feasible ? 'yes' : 'no' }),
        el('td', { class: 'num', text: window.HornflowDom.fmt(row.raw_score, 2) }),
        el('td', { class: 'num', text: window.HornflowDom.fmt(row.score, 2) })]));
    });
    if (!rows.length) {
      box.appendChild(el('p', { class: 'note muted',
        text: 'No architecture comparison in this run.' }));
    }
    box.appendChild(table);
    return box;
  }

  function sensitivityCard(view) {
    var rows = (((view || {}).tables || {}).sensitivity) || [];
    var box = tableCard('Sensitivity');
    if (!rows.length) {
      box.appendChild(el('p', { class: 'note muted', text: 'No sensitivity run yet.' }));
      return box;
    }
    var table = el('table', { class: 'data' }, [
      el('tr', {}, [el('th', { text: 'Limit' }), el('th', { class: 'num', text: 'Stricter' }),
                    el('th', { class: 'num', text: 'Relaxed' }),
                    el('th', { class: 'num', text: 'Mean level change (dB)' }),
                    el('th', { text: 'Note' })])]);
    rows.forEach(function (row) {
      var delta = (row.delta_relaxed || {}).spl_mean_db_delta;
      var digits = row.digits === undefined ? 2 : row.digits;
      var follows = row.follows || null;
      function followText(side) {
        if (!follows || follows[side] === null || follows[side] === undefined) {
          return '';
        }
        var factor = follows[side + '_factor'];
        return follows.label + ' ' +
               window.HornflowDom.fmt(follows[side], follows.digits) +
               (follows.unit ? ' ' + follows.unit : '') +
               (factor === null || factor === undefined ? ''
                : ' (x' + window.HornflowDom.fmt(factor, 2) + ')');
      }
      function numberCell(value, extra) {
        var td = el('td', { class: 'num' }, [
          el('span', { class: 'cell-value',
                       text: window.HornflowDom.fmt(value, digits) })]);
        if (extra) { td.appendChild(el('span', { class: 'cell-3d', text: extra })); }
        return td;
      }
      table.appendChild(el('tr', {}, [
        el('td', { text: (row.label || row.limit || '') +
                        (row.unit ? ' (' + row.unit + ')' : '') }),
        numberCell(row.stricter, followText('stricter')),
        numberCell(row.relaxed, followText('relaxed')),
        el('td', { class: 'num', text: window.HornflowDom.fmt(delta, 2) }),
        el('td', { text: row.note || '' })]));
    });
    box.appendChild(table);
    return box;
  }

  // The three lines the mockup puts on top: the design, the open question and the
  // next step, all worded by the model (T5, HORN-186).
  window.HornflowDiary = { render: render, load: load, pick: pick,
                           saveNote: saveNote, clear: clearPicks, state: state,
                           // the two-run table: the Bench draws the same rows
                           // with the same code, never a second comparison
                           compareTable: compareTable };

  if (window.HornflowTabs) {
    window.HornflowTabs.register('diary', 'Diary', function () {
      var view = window.HornflowView || null;
      render(view);
      load();
    });
  }
}());
