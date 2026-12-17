/* The Sound tab: what the 3-D checks found, in the model's own words.
 *
 * Every block here is one view-model region (acoustics, ground, field, event)
 * printed as it arrives: the badges, the conditions and the figures are the
 * model's.  A region the run does not carry has no block at all (T6, HORN-187,
 * adds its empty state from the mockup 03).
 */
(function () {
  'use strict';

  var el = window.HornflowDom.el;

  function num(v, digits) {
    if (v === null || v === undefined || v !== v) { return 'n/a'; }
    return Number(v).toFixed(digits === undefined ? 1 : digits);
  }

  // The chip class keys on the model's evidence label, never on the badge
  // wording (review of HORN-54).
  var EVIDENCE_CLASS = {
    MEASURED: 'validated',
    BEM_SIMULATION: 'validated',
    FEM_SIMULATION: 'validated',
    ONE_DIMENSIONAL_SIMULATION: 'running',
    ANALYTICAL_ESTIMATE: 'optional',
    STRUCTURAL_SCREENING: 'optional',
    USER_INPUT: 'optional'
  };

  function evidenceClass(evidence) {
    return EVIDENCE_CLASS[evidence] || 'optional';
  }

  // A bent design's curve is a 1-D result: the label, the badge and the reason a
  // 3-D check is still needed all come from `view.acoustics` (HORN-98).
  function acousticsNote(view) {
    var a = view.acoustics || {};
    if (!a.label) { return null; }
    var kids = [el('span', { class: 'chart-title', text: a.label })];
    if (a.evidence) {
      kids.push(el('span', { class: 'chip ' + evidenceClass(a.evidence),
                             text: '1-D model' }));
    }
    var box = el('div', { class: 'acoustics-note', 'data-acoustics': 'label' }, kids);
    if (a.needs_3d && a.reason) {
      box.appendChild(el('div', { class: 'muted', text: a.reason }));
    }
    return box;
  }

  // The 3.8 ground comparison: both cases, their difference and the -8.6 dB
  // verdict are the model's (`view.ground`); this only prints them.
  function groundNote(view) {
    var g = view.ground || {};
    if (!g.available) { return null; }
    var kids = [el('span', { class: 'chart-title', text: g.label || '' }),
                el('span', { class: 'chip ' + (g.badge_class || 'attention'),
                             text: g.badge || '' })];
    // Every 3-D level names its conditions: drive voltage, distance and ground
    // against free-standing, from `view.ground.conditions` (review, blocking 2).
    if (g.conditions) {
      kids.push(el('div', { class: 'muted block-conditions', 'data-ground': 'conditions',
                            text: g.conditions }));
    }
    (g.cases || []).forEach(function (c) {
      kids.push(el('div', { class: 'muted', 'data-ground-case': c.key,
                            text: c.what + ': ' + (c.mesh || '') }));
    });
    var box = el('div', { class: 'acoustics-note', 'data-ground': 'comparison' }, kids);
    if (g.difference) { box.appendChild(el('div', { class: 'muted', text: g.difference })); }
    if (g.verdict && g.verdict.text) {
      box.appendChild(el('div', { class: 'muted', 'data-ground': 'verdict',
                                 text: g.verdict.question + ': ' + g.verdict.text }));
    }
    return box;
  }

  // The 3.10 field map: the key, the badge and the two polar plots, all from
  // `view.field`; the page colours the map and prints the model's labels.
  function fieldNote(view) {
    var f = view.field || {};
    if (!f.available) { return null; }
    var legend = el('div', { class: 'heat-key', 'data-field': 'legend' }, []);
    (f.legend || []).forEach(function (s) {
      legend.appendChild(el('span', { class: 'heat-stop' }, [
        el('span', { class: 'heat-swatch ' + s.class }),
        el('span', { text: s.label })]));
    });
    var box = el('div', { class: 'acoustics-note', 'data-field': 'map' }, [
      el('span', { class: 'chart-title', text: f.label || '' }),
      el('span', { class: 'chip ' + (f.badge_class || 'attention'), text: f.badge || '' }),
      legend]);
    // The conditions and the key: what the colours mean and under what drive,
    // distance and placement they were solved (review, blocking 2).
    if (f.key) {
      box.appendChild(el('div', { class: 'muted', 'data-field': 'key', text: f.key }));
    }
    if (f.conditions) {
      box.appendChild(el('div', { class: 'muted block-conditions', 'data-field': 'conditions',
                                  text: f.conditions }));
    }
    if (f.polar) {
      box.appendChild(el('div', { class: 'muted', 'data-field': 'polar-legend',
                                  text: f.polar.legend || '' }));
      if ((f.polar.legend_rows || []).length) {
        var polarKey = el('div', { class: 'heat-key', 'data-polar': 'legend' }, []);
        f.polar.legend_rows.forEach(function (row) {
          polarKey.appendChild(el('span', { class: 'heat-stop' }, [
            el('span', { class: 'polar-swatch ' + row.tone }),
            el('span', { text: row.label })]));
        });
        box.appendChild(polarKey);
      }
      if (f.polar.condition) {
        box.appendChild(el('div', { class: 'muted', 'data-polar': 'conditions',
                                    text: f.polar.condition }));
      }
      [['horizontal', f.polar.horizontal], ['vertical', f.polar.vertical]]
        .forEach(function (row) {
          var cell = el('div', { class: 'polar-cell', 'data-polar': row[0] }, [
            el('div', { class: 'muted', text: (row[1] || {}).title || row[0] })]);
          if (window.HornflowCharts && window.HornflowCharts.polar) {
            window.HornflowCharts.polar(cell, {
              angles_deg: f.polar.angles_deg,
              series: (row[1] || {}).series || [],
              min_db: f.polar.min_db, max_db: f.polar.max_db,
              label: ((row[1] || {}).title || row[0]) + ' coverage, ' +
                     (f.polar.legend || '') +
                     (f.polar.condition ? ', ' + f.polar.condition : '')});
          }
          box.appendChild(cell);
        });
    }
    if (f.note) { box.appendChild(el('div', { class: 'muted', text: f.note })); }
    return box;
  }

  // The 3.11 sound-at-the-event sub-view: the map from above, the floor, the two
  // distance curves, the key figures and the coverage, all from `view.event`.
  function eventNote(view) {
    var e = view.event || {};
    if (!e.available) { return null; }
    var box = el('div', { class: 'event-view', 'data-event': 'sound' }, [
      el('span', { class: 'chart-title', text: e.label || '' }),
      el('span', { class: 'chip ' + (e.badge_class || 'attention'), text: e.badge || '' })]);
    // The key and the conditions of the whole block: drive, ear height, placement
    // (review, blocking 2).  The figures carry their own.
    if (e.key) {
      box.appendChild(el('div', { class: 'muted', 'data-event': 'key', text: e.key }));
    }
    if (e.conditions) {
      box.appendChild(el('div', { class: 'muted block-conditions', 'data-event': 'conditions',
                                  text: e.conditions }));
    }
    var legend = el('div', { class: 'heat-key', 'data-event': 'legend' }, []);
    (e.legend || []).forEach(function (s) {
      legend.appendChild(el('span', { class: 'heat-stop' }, [
        el('span', { class: 'heat-swatch ' + s.class }), el('span', { text: s.label })]));
    });
    box.appendChild(legend);
    if (e.map && window.HornflowCharts && window.HornflowCharts.map) {
      var mapCell = el('div', { 'data-event': 'map' });
      window.HornflowCharts.map(mapCell, { cells: (e.map.cells || []), shape: e.map.shape,
                                           floor: e.map.floor, label: e.map.label });
      box.appendChild(mapCell);
    }
    if (e.distance && window.HornflowCharts) {
      var dist = el('div', { 'data-event': 'distance' }, [
        el('div', { class: 'chart-title', text: e.distance.title || '' })]);
      window.HornflowCharts.line(dist, { x: e.distance.x, series: e.distance.series,
                                         xLog: true,
                                         xLabel: e.distance.x_label || 'm',
                                         yLabel: e.distance.y_label || 'dB' });
      box.appendChild(dist);
    }
    if (e.polar && window.HornflowCharts && window.HornflowCharts.polar) {
      var polar = el('div', { 'data-event': 'polar' }, [
        el('div', { class: 'muted', text: e.polar.legend || '' })]);
      [['horizontal', e.polar.horizontal], ['vertical', e.polar.vertical]]
        .forEach(function (row) {
          var cell = el('div', { class: 'polar-cell', 'data-polar': row[0] }, [
            el('div', { class: 'muted', text: (row[1] || {}).title || row[0] })]);
          window.HornflowCharts.polar(cell, { angles_deg: e.polar.angles_deg,
                                              series: (row[1] || {}).series || [],
                                              min_db: e.polar.min_db,
                                              max_db: e.polar.max_db,
                                              label: row[0] + ' coverage' +
                                                     (e.polar.condition
                                                       ? ', ' + e.polar.condition : '') });
          polar.appendChild(cell);
        });
      box.appendChild(polar);
    }
    if ((e.figures || []).length) {
      var figures = el('div', { class: 'event-figures', 'data-event': 'figures' }, []);
      e.figures.forEach(function (f) {
        figures.appendChild(el('div', { class: 'event-figure' }, [
          el('span', { text: f.label }), el('strong', { text: f.value })]));
      });
      box.appendChild(figures);
    }
    if (e.note) { box.appendChild(el('div', { class: 'muted', text: e.note })); }
    return box;
  }


  function note(text) {
    return el('p', { class: 'note muted', text: text || '' });
  }

  // The 3-D check's two buttons: the run's own stage, and the mouth comparison.
  // A page load asks GitHub nothing; the card prints each button's plan and the
  // time it really took the last time it was measured, from the run's own record.
  // While a dispatch is in flight it asks the host, which downloads a finished
  // run's artifact, merges it, and hands back the view the tabs redraw from.
  var CHECK3D_POLL_MS = 10000;

  function checkCard(check) {
    check = check || {};
    var box = el('section', { class: 'card', 'data-sound-check': 'true' }, [
      el('div', { class: 'card-head' }, [
        el('h2', { class: 'card-title', text: 'The 3-D check' })])
    ]);
    var out = el('div', { class: 'note muted', 'data-check3d': 'state',
                          text: 'Nothing started here yet.' });

    function show(entry) {
      var run = (entry || {}).run || null;
      while (out.firstChild) { out.removeChild(out.firstChild); }
      if (run && run.url) {
        out.appendChild(document.createTextNode(
          'Run ' + run.databaseId + ': ' + ((entry || {}).state || run.status) + ' '));
        out.appendChild(el('a', { href: run.url, text: 'open the run' }));
        if ((entry || {}).message) {
          // the solver's own progress: points solved, the phase it is in
          out.appendChild(el('div', { class: 'note muted',
                                      'data-check3d-progress': 'true',
                                      text: entry.message }));
        }
        return;
      }
      out.textContent = (entry || {}).message || '';
    }

    function settle(kind) {
      fetch('/api/check3d')
        .then(function (r) { return r.json(); })
        .then(function (data) {
          var entry = data[kind] || {};
          show(entry);
          if (data.view) { window.HornflowApplyView(data.view); return; }
          var state = String(entry.state || '');
          if (state === 'queued' || state === 'requested' || state === 'waiting' ||
              state === 'in_progress' || state === 'unknown') {
            window.setTimeout(function () { settle(kind); }, CHECK3D_POLL_MS);
          }
        })
        .catch(function () {
          window.setTimeout(function () { settle(kind); }, CHECK3D_POLL_MS);
        });
    }

    function start(kind, plan) {
      if (!window.confirm('Start ' + plan.label + ' in CI?')) { return; }
      out.textContent = plan.label + ': starting...';
      fetch('/api/check3d', { method: 'POST',
                              headers: { 'Content-Type': 'application/json' },
                              body: JSON.stringify({ kind: kind }) })
        .then(function (response) { return response.json(); })
        .then(function (data) {
          if (data.error) { out.textContent = data.error.message; return; }
          show(data);
          settle(kind);
        })
        .catch(function (err) {
          out.textContent = 'The check did not start: ' + err.message;
        });
    }

    ['stage', 'mouths'].forEach(function (kind) {
      var plan = check[kind] || {};
      if (!plan.label) { return; }
      var button = el('button', { class: 'btn', type: 'button', text: plan.label });
      button.addEventListener('click', function () { start(kind, plan); });
      box.appendChild(el('div', { class: 'ba', 'data-check3d-kind': kind }, [
        button,
        el('div', { class: 'ba-why muted', 'data-check3d-last': kind,
                    text: plan.last_text || '' })]));
    });
    box.appendChild(out);
    return box;
  }

  function render(pane, view) {
    if (!pane) { return; }
    while (pane.firstChild) { pane.removeChild(pane.firstChild); }
    view = view || {};
    var regions = (view.sound || {}).regions || [];
    var makers = { acoustics: acousticsNote, ground: groundNote,
                   field: fieldNote, event: eventNote };
    var grid = el('div', { class: 'card-grid', 'data-sound': 'regions' }, []);
    regions.forEach(function (region) {
      var box = el('section', { class: 'card', 'data-sound-region': region.key }, [
        el('div', { class: 'card-head' }, [
          el('h2', { class: 'card-title', text: region.title })])]);
      var block = region.available ? makers[region.key](view) : null;
      if (block) {
        box.appendChild(block);
      } else {
        box.appendChild(el('p', { class: 'note muted',
                                  'data-sound-empty': region.key,
                                  text: region.empty }));
        box.appendChild(el('p', { class: 'note muted', text: region.produces }));
      }
      grid.appendChild(box);
    });
    if (!regions.length) {
      grid.appendChild(el('section', { class: 'card' }, [
        el('p', { class: 'note muted', text: 'This page carries no Sound regions.' })]));
    }
    if (view.host === 'local') { grid.appendChild(checkCard((view.sound || {}).check)); }
    pane.appendChild(grid);
  }

  window.HornflowSound = { render: render };

  // Register the pane with the shell's tab registry, so the tab draws
  // whether the page lands here first or the user clicks in later.
  if (window.HornflowTabs) {
    window.HornflowTabs.register('sound', 'Sound', function () {
      render(document.getElementById('pane-sound'), window.HornflowView || {});
    });
  }
}());
