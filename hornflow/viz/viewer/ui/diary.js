/* The Diary tab: what was tried, how two runs differ, how they overlay.
 *
 * Every list, number and refusal comes from the model (`/api/diary*`); this file
 * only renders it (ADR-0013).  A note is the one write, and the model decides
 * whether it may happen at all.
 */
(function () {
  'use strict';

  var DEBOUNCE_NONE = null;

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

  function post(url, body) {
    return fetch(url, {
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

  function fmt(v, digits) {
    if (v === null || v === undefined || v !== v) { return 'n/a'; }
    return Number(v).toFixed(digits === undefined ? 1 : digits);
  }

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
    error: null,
    note: '',
    seq: 0                 // the pick whose answer is allowed on screen
  };

  function pane() { return document.getElementById('pane-diary'); }

  function timelineRow(row, withActions) {
    var line = el('div', { class: 'diary-row', 'data-run': row.run_id });
    line.appendChild(el('div', { class: 'diary-head' }, [
      el('strong', { text: row.label || row.run_id }),
      el('span', { class: 'muted', text: ' ' + (row.status || '') }),
      el('span', { class: 'muted', text: row.created_utc ? ' ' + row.created_utc : '' })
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
        var btn = el('button', { class: 'btn', type: 'button',
                                 text: 'Compare ' + which.toUpperCase() });
        btn.addEventListener('click', function () { pick(which, row.run_id); });
        pickers.appendChild(btn);
      });
      line.appendChild(pickers);
    }
    return line;
  }

  function currentCard(current) {
    if (!current || !current.run_id) { return null; }
    return el('div', { class: 'diary-card' }, [
      el('div', { class: 'chart-title', text: 'Current design' }),
      el('div', { text: current.label || current.run_id }),
      el('div', { class: 'muted',
                  text: 'open question: ' + (current.open_question || 'none') }),
      el('div', { class: 'muted', text: 'next: ' + (current.next_step || 'n/a') })
    ]);
  }

  function diffTable(diff) {
    if (!diff) { return null; }
    var box = el('div', { class: 'table-box' }, [
      el('div', { class: 'chart-title', text: 'What differs' })
    ]);
    if (!diff.rows) {
      box.appendChild(el('div', { class: 'muted', text: diff.reason || 'no snapshot' }));
      return box;
    }
    if (!diff.rows.length) {
      box.appendChild(el('div', { class: 'muted',
        text: 'The two runs have identical inputs.' }));
      return box;
    }
    var table = el('table', { class: 'tbl' }, [
      el('tr', {}, [el('th', { text: 'input' }), el('th', { text: 'A' }),
                    el('th', { text: 'B' })])
    ]);
    diff.rows.forEach(function (row) {
      table.appendChild(el('tr', {}, [
        el('td', { text: row.key }),
        el('td', { text: show(row.a) }),
        el('td', { text: show(row.b) })
      ]));
    });
    box.appendChild(table);
    return box;
  }

  function overlayChart(overlay) {
    var box = el('div', { class: 'charts' }, [
      el('div', { class: 'chart-title', text: (overlay && overlay.title) || 'Level' })
    ]);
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
      if (s.drive_vrms === null || s.drive_vrms === undefined) {
        return 'the simulation level';
      }
      return fmt(s.drive_vrms, 2) + ' V, ' + fmt(s.distance_m, 1) + ' m';
    }
    var legend = el('div', { class: 'chart-legend' });
    overlay.series.forEach(function (s, i) {
      legend.appendChild(el('span', { class: 'legend-item' }, [
        el('span', { class: 'legend-swatch ' + (i === 0 ? 'model' : 'ghost') }),
        el('span', { text: nameOf(s, i) + ' (' + driveOf(s) + ')' })
      ]));
    });
    box.appendChild(legend);
    var series = overlay.series.map(function (s, i) {
      return { name: nameOf(s, i), y: s.spl_db, style: i === 0 ? 'solid' : 'dashed',
               tone: i === 0 ? 'model' : 'highpass' };
    });
    if (window.HornflowCharts) {
      window.HornflowCharts.line(box, { x: overlay.series[0].f_hz, xLog: true,
                                        xLabel: overlay.x_label,
                                        yLabel: overlay.y_label, series: series });
    }
    return box;
  }


  function noteBox(view) {
    var runId = (view.run || {}).run_id;
    var box = el('div', { class: 'diary-note' }, [
      el('div', { class: 'chart-title', text: 'Add a note' })
    ]);
    var area = el('textarea', { class: 'diary-text', rows: '3',
      placeholder: 'What did you try, and what did it show?' });
    area.value = state.note || '';
    area.addEventListener('input', function () { state.note = area.value; });
    var save = el('button', { class: 'btn primary', type: 'button', text: 'Save note' });
    save.addEventListener('click', function () { saveNote(view); });
    box.appendChild(area);
    box.appendChild(el('div', { class: 'diary-actions' }, [save]));
    if (!runId) {
      save.setAttribute('disabled', 'disabled');
      save.setAttribute('title', 'A note belongs to a run; open one first.');
    }
    return box;
  }

  function pick(which, runId) {
    if (which === 'a') { state.a = runId; } else { state.b = runId; }
    state.diff = null;
    state.overlay = null;
    // Every pick is a new question, whether or not it starts a comparison: an
    // answer already in flight belongs to the previous pick and must not paint
    // (HORN-75).
    state.seq += 1;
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
    // Same two columns as the live page, so the layout is the mockup's either way.
    var diary = view.diary || {};
    var box = el('div', { class: 'diary' }, []);
    var side = el('div', { class: 'diary-side', 'aria-label': 'Timeline' }, []);
    var main = el('div', { class: 'diary-main', 'aria-label': 'Comparison' }, [
      el('div', { class: 'placeholder',
        text: 'Comparing runs and adding a note need the local host: open this '
              + 'run with python3 -m hornflow.app.' })
    ]);
    var card = currentCard(diary.current);
    if (card) { side.appendChild(card); }
    side.appendChild(el('div', { class: 'chart-title', text: 'Timeline' }));
    var list = el('div', { class: 'diary-list' });
    (diary.timeline || []).forEach(function (row) {
      list.appendChild(timelineRow(row, false));
    });
    if (!(diary.timeline || []).length) {
      list.appendChild(el('div', { class: 'muted',
        text: 'This page carries no run of its own.' }));
    }
    side.appendChild(list);
    box.appendChild(side);
    box.appendChild(main);
    return box;
  }

  function render(view) {
    var host = pane();
    if (!host) { return; }
    if (view) { state.view = view; }
    view = state.view || window.HornflowView || {};
    while (host.firstChild) { host.removeChild(host.firstChild); }
    if (view.host !== 'local') { host.appendChild(staticPane(view)); return; }
    // Two columns, as mockup 04-diary: the timeline on the left, the comparison
    // (what changed, the overlay, the note) on the right.
    var box = el('div', { class: 'diary' }, []);
    var side = el('div', { class: 'diary-side', 'aria-label': 'Timeline' }, []);
    var main = el('div', { class: 'diary-main', 'aria-label': 'Comparison' }, []);
    if (state.error) {
      main.appendChild(el('div', { class: 'bench-status bad', text: state.error }));
    }
    var data = state.data || {};
    var card = currentCard(data.current);
    if (card) { side.appendChild(card); }
    side.appendChild(el('div', { class: 'chart-title', text: 'Timeline' }));
    var list = el('div', { class: 'diary-list' });
    (data.timeline || []).forEach(function (row) {
      list.appendChild(timelineRow(row));
    });
    side.appendChild(list);
    var diff = diffTable(state.diff);
    if (diff) { main.appendChild(diff); }
    main.appendChild(overlayChart(state.overlay));
    main.appendChild(noteBox(view));
    box.appendChild(side);
    box.appendChild(main);
    host.appendChild(box);
  }

  window.HornflowDiary = { render: render, load: load, pick: pick,
                           saveNote: saveNote, state: state };

  if (window.HornflowTabs) {
    window.HornflowTabs.register('diary', 'Diary', function () {
      var view = window.HornflowView || null;
      render(view);
      load();
    });
  }
}());
