/* The Results tab: headline tiles, three curves and two tables.
 *
 * It draws the JSON the model returns (ADR-0013): badges, decimals, "No
 * acoustic winner" and the DSP note all come from `view`, never from a rule
 * invented here.  Charts are inline SVG from `charts.js`.
 */
(function () {
  'use strict';

  var el = window.HornflowDom.el;

  function num(v, digits) {
    if (v === null || v === undefined || v !== v) { return 'n/a'; }
    return Number(v).toFixed(digits === undefined ? 1 : digits);
  }

  // The chip class keys on the model's evidence label, never on the badge
  // wording: two labels may print the same short text, and a renamed badge must
  // not silently change what the colour claims (review of HORN-54).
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

  function tiles(view) {
    var wrap = el('div', { class: 'tiles' });
    (view.headline || []).forEach(function (item) {
      // A value that does not exist says what the model says ("Not run yet") and
      // carries no evidence badge: an unperformed check is not evidence (item 5).
      var missing = item.value === null || item.value === undefined;
      wrap.appendChild(el('div', { class: 'tile' }, [
        el('div', { class: 'tile-label', text: item.label || '' }),
        el('div', { class: 'tile-value', text: missing ? (item.text || 'n/a')
                                                       : num(item.value, 1) }),
        // A missing value is not a number, so it carries no unit line either:
        // "Not run yet" over a "dB" reads as a level that was measured at zero
        // (HORN-104).
        missing ? null : el('div', { class: 'tile-unit', text: item.unit || '' }),
        item.badge ? el('span', { class: 'chip ' + evidenceClass(item.evidence),
                                  text: item.badge }) : null,
        el('div', { class: 'muted', text: item.detail || '' })
      ]));
    });
    return wrap;
  }

  function chartBlock(title, spec) {
    var box = el('div', { class: 'chart-box' }, []);
    box.appendChild(el('div', { class: 'chart-title', text: title }));
    if (window.HornflowCharts) { window.HornflowCharts.line(box, spec); }
    return box;
  }

  function chartList(view) {
    var c = view.curves;
    var wrap = el('div', { class: 'charts' });
    if (!c) {
      wrap.appendChild(el('div', { class: 'placeholder',
        text: 'No curves in this page yet: run the pipeline and re-emit the UI.' }));
      return wrap;
    }
    var x = c.f_hz || [];
    var splSeries = [{ name: '1-D model', y: c.spl_db, style: 'solid',
                       tone: 'model' }];
    var measured = view.measurement;
    if (measured && measured.spl_db && measured.f_hz &&
        measured.f_hz.length === x.length) {
      splSeries.push({ name: 'MEASURED', y: measured.spl_db, style: 'solid',
                       tone: 'measured' });
    }
    wrap.appendChild(chartBlock('On-axis level (dB)', {
      x: x, xLog: true, band: c.band_hz,
      xLabel: 'Frequency (Hz)', yLabel: 'Level (dB)',
      series: splSeries
    }));
    if (measured) {
      wrap.appendChild(el('div', { class: 'chart-legend', 'data-measured': 'overlay' }, [
        el('span', { class: 'legend-item' }, [
          el('span', { class: 'legend-swatch model' }), el('span', { text: '1-D model' })]),
        el('span', { class: 'legend-item' }, [
          el('span', { class: 'legend-swatch measured' }),
          el('span', { text: 'MEASURED at ' + num(measured.model_vrms, 2) + ' V' })])
      ]));
    }
    wrap.appendChild(chartBlock('|Ze| (ohm)', {
      x: x, xLog: true,
      xLabel: 'Frequency (Hz)', yLabel: '|Ze| (ohm)',
      series: [{ name: 'impedance', y: c.impedance_ohm, style: 'solid',
                 tone: 'model' }]
    }));
    var series = [{ name: 'peak travel, no high-pass', y: c.excursion_peak_mm,
                    style: 'solid', tone: 'model' }];
    if (c.excursion_peak_hp_mm) {
      series.push({ name: 'peak travel, with high-pass',
                    y: c.excursion_peak_hp_mm, style: 'dashed', tone: 'highpass' });
    }
    wrap.appendChild(chartBlock('One-way peak travel (mm)', {
      x: x, xLog: true, band: c.band_hz,
      xLabel: 'Frequency (Hz)', yLabel: 'One-way peak travel (mm)',
      series: series,
      hLines: [{ y: c.xmax_one_way_peak_mm, label: 'Xmax', tone: 'xmax' }]
    }));
    return wrap;
  }


  function architectureTable(view) {
    var tables = view.tables || {};
    var rows = tables.architecture || [];
    var wrap = el('div', { class: 'table-box' }, []);
    wrap.appendChild(el('div', { class: 'chart-title',
                                 text: 'Architecture comparison' }));
    // The sentence is the model's (tables.winner_note): a tie and "nothing
    // feasible" read differently, and neither is the page's invention.
    if (tables.winner_note) {
      wrap.appendChild(el('div', { class: 'muted'
                                    + (tables.decisive_winner ? '' : ' no-winner'),
                                   text: tables.winner_note }));
    }
    var table = el('table', { class: 'tbl' }, [
      el('tr', {}, [el('th', { text: 'architecture' }),
                    el('th', { text: 'feasible' }),
                    el('th', { text: 'raw score' }),
                    el('th', { text: 'score' })])
    ]);
    rows.forEach(function (row) {
      table.appendChild(el('tr', { class: row.decisive ? 'decisive' : '' }, [
        el('td', { text: (row.display_name || '') + (row.decisive ? ' *' : '') }),
        el('td', { text: row.feasible ? 'yes' : 'no' }),
        el('td', { text: num(row.raw_score, 2) }),
        el('td', { text: num(row.score, 2) })
      ]));
    });
    wrap.appendChild(table);
    return wrap;
  }

  function sensitivityTable(view) {
    var rows = ((view.tables || {}).sensitivity) || [];
    var wrap = el('div', { class: 'table-box' }, []);
    wrap.appendChild(el('div', { class: 'chart-title', text: 'Sensitivity' }));
    if (!rows.length) {
      wrap.appendChild(el('div', { class: 'muted', text: 'No sensitivity run yet.' }));
      return wrap;
    }
    var table = el('table', { class: 'tbl' }, [
      el('tr', {}, [el('th', { text: 'limit' }),
                    el('th', { text: 'stricter' }),
                    el('th', { text: 'relaxed' }),
                    el('th', { text: 'mean SPL delta' }),
                    el('th', { text: 'note' })])
    ]);
    rows.forEach(function (row) {
      var delta = (row.delta_relaxed || {}).spl_mean_db_delta;
      table.appendChild(el('tr', {}, [
        el('td', { text: (row.limit || '') + (row.unit ? ' (' + row.unit + ')' : '') }),
        el('td', { text: num(row.stricter, 2) }),
        el('td', { text: num(row.relaxed, 2) }),
        el('td', { text: num(delta, 2) }),
        el('td', { text: row.note || '' })
      ]));
    });
    wrap.appendChild(table);
    return wrap;
  }

  function dspNote(view) {
    var note = null;
    (view.headline || []).forEach(function (item) {
      if (note === null && item.detail && /high-pass/i.test(item.label || '')) {
        note = item.label + ': ' + num(item.value, 1) + ' ' + (item.unit || '') +
               ' (' + item.detail + ')';
      }
    });
    return note ? el('div', { class: 'muted dsp-note', text: note }) : null;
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

  function portableSection(view) {
    var p = (view.tables || {}).portable;
    if (!p) { return null; }
    var wrap = el('div', { class: 'table-box', 'data-portable': 'section' }, []);
    wrap.appendChild(el('div', { class: 'chart-title', text: 'Portable build' }));
    wrap.appendChild(el('div', { class: 'muted', text: p.corners_note || '' }));
    if (p.evidence_note) {
      wrap.appendChild(el('div', { class: 'muted', text: p.evidence_note }));
    }
    var pieces = el('table', { class: 'tbl' }, [
      el('tr', {}, [el('th', { text: 'piece' }), el('th', { text: 'area (m2)' }),
                    el('th', { text: 'thickness (mm)' }),
                    el('th', { text: 'sheet mass (kg)' }),
                    el('th', { text: 'bounding box (mm)' })])
    ]);
    (p.pieces || []).forEach(function (row) {
      pieces.appendChild(el('tr', {}, [
        el('td', { text: row.name }),
        el('td', { text: num(row.area_m2, 2) }),
        el('td', { text: num(row.sheet_thickness_mm, 1) }),
        el('td', { text: num(row.sheet_mass_kg, 2) }),
        el('td', { text: num(row.bbox_width_mm, 0) + ' x ' + num(row.bbox_height_mm, 0) })
      ]));
    });
    wrap.appendChild(pieces);
    if ((p.pieces || []).length) {
      wrap.appendChild(el('div', { class: 'muted', text: p.pieces[0].note || '' }));
    }
    var size = el('table', { class: 'tbl' }, [
      el('tr', {}, [el('th', { text: 'mouth (m2)' }), el('th', { text: 'width (m)' }),
                    el('th', { text: 'height (m)' }), el('th', { text: 'flare (Hz)' })])
    ]);
    (p.mouth_options || []).forEach(function (row) {
      size.appendChild(el('tr', {}, [
        el('td', { text: num(row.area_m2, 2) }),
        el('td', { text: num(row.width_m, 3) }),
        el('td', { text: num(row.height_m, 3) }),
        el('td', { text: num(row.flare_fc_hz, 1) })
      ]));
    });
    wrap.appendChild(el('div', { class: 'chart-title', text: 'Mouth size' }));
    wrap.appendChild(size);

    var cost = el('table', { class: 'tbl' }, [
      el('tr', {}, [el('th', { text: 'mouth (m2)' }), el('th', { text: 'case' }),
                    el('th', { text: '60 Hz' }), el('th', { text: '65 Hz' }),
                    el('th', { text: '80 Hz' }), el('th', { text: '100 Hz' }),
                    el('th', { text: '150 Hz' }), el('th', { text: 'mean 60-200 (dB)' }),
                    el('th', { text: 'ripple 60-200 (dB)' }),
                    el('th', { text: 'delta vs brief (dB)' })])
    ]);
    function costRow(row, label, spl, mean, ripple, delta) {
      return el('tr', { 'data-mouth': label }, [
        el('td', { text: num(row.area_m2, 2) }),
        el('td', { text: label }),
        el('td', { text: num(spl['60'], 1) }),
        el('td', { text: num(spl['65'], 1) }),
        el('td', { text: num(spl['80'], 1) }),
        el('td', { text: num(spl['100'], 1) }),
        el('td', { text: num(spl['150'], 1) }),
        el('td', { text: num(mean, 2) }),
        el('td', { text: num(ripple, 2) }),
        el('td', { text: num(delta, 2) })
      ]);
    }
    (p.mouth_options || []).forEach(function (row) {
      cost.appendChild(costRow(row, 'free space', row.spl_db || {},
        row.mean_db_60_200, row.ripple_db_60_200, row.delta_db_vs_brief));
      cost.appendChild(costRow(row, 'on the ground', row.ground_spl_db || {},
        row.ground_mean_db_60_200, row.ground_ripple_db_60_200,
        row.ground_delta_db_vs_brief));
    });
    wrap.appendChild(el('div', { class: 'chart-title', text: 'Mouth cost' }));
    wrap.appendChild(cost);
    if (p.mouth_3d) {
      var m = p.mouth_3d;
      wrap.appendChild(el('div', { class: 'chart-title', text: '3-D mouth check' }));
      wrap.appendChild(el('div', { class: 'muted', 'data-mouth-3d': 'label',
                                  text: m.label || '' }));
      var check = el('table', { class: 'tbl' }, [
        el('tr', {}, [el('th', { text: 'mouth (m2)' }),
                      el('th', { text: '3-D mean 60-200 (dB)' }),
                      el('th', { text: '3-D ripple 60-200 (dB)' })])
      ]);
      (m.sizes || []).forEach(function (row) {
        check.appendChild(el('tr', { 'data-mouth-3d': String(row.area_m2) }, [
          el('td', { text: num(row.area_m2, 2) }),
          el('td', { text: num((row.mean_db_60_200 || {}).value, 2) }),
          el('td', { text: num((row.ripple_db_60_200 || {}).value, 2) })
        ]));
      });
      wrap.appendChild(check);
      var delta = m.delta_090_minus_160_db || {};
      var rippleDelta = m.delta_ripple_090_minus_160_db || {};
      wrap.appendChild(el('div', { class: 'muted', 'data-mouth-3d': 'delta',
        text: '0.90 minus 1.60: ' + num(delta.value, 2) + ' dB mean, ' +
              num(rippleDelta.value, 2) + ' dB ripple, ' + (m.label || '') }));
    }
    if (p.one_d_note) {
      wrap.appendChild(el('div', { class: 'muted one-d-note', text: p.one_d_note }));
    }
    return wrap;
  }

  function measurementSection(view) {
    var m = view.measurement;
    if (!m) { return null; }
    var wrap = el('div', { class: 'table-box', 'data-measured': 'section' }, []);
    wrap.appendChild(el('div', { class: 'chart-title',
                                 text: 'Measured against modelled' }));
    wrap.appendChild(el('div', { class: 'muted',
      text: (m.source_name || 'measurement') + ': ' + num(m.distance_m, 2) +
            ' m, ' + num(m.drive_vrms, 2) + ' V rms' +
            (m.on_ground ? ', on the ground' : ', free space') }));
    if (m.drive_note) {
      wrap.appendChild(el('div', { class: 'muted', text: m.drive_note }));
    }
    wrap.appendChild(el('div', { class: 'muted',
      text: 'worst ' + num(m.worst_db, 2) + ' dB at ' + num(m.worst_hz, 0) +
            ' Hz; label ' + (m.label || 'MEASURED') }));
    (m.rules || []).forEach(function (rule) {
      wrap.appendChild(el('div', { class: 'muted', text: 'rule: ' + rule }));
    });
    (m.warnings || []).forEach(function (warning) {
      wrap.appendChild(el('div', { class: 'muted', text: 'warning: ' + warning }));
    });
    var table = el('table', { class: 'tbl' }, [
      el('tr', {}, [el('th', { text: 'third octave (Hz)' }),
                    el('th', { text: 'mean deviation (dB)' })])
    ]);
    (m.third_octave || []).forEach(function (row) {
      table.appendChild(el('tr', {}, [
        el('td', { text: num(row.hz, 0) }),
        el('td', { text: num(row.mean_db, 2) })
      ]));
    });
    wrap.appendChild(el('div', { class: 'chart-title', text: 'third octave' }));
    wrap.appendChild(table);
    if (m.three_d) {
      wrap.appendChild(el('div', { class: 'muted',
                                   text: '3-D: ' + (m.three_d.badge || '') }));
      var three = el('table', { class: 'tbl' }, [
        el('tr', {}, [el('th', { text: 'third octave (Hz)' }),
                      el('th', { text: 'mean deviation (dB)' }),
                      el('th', { text: 'badge' })])
      ]);
      (m.three_d.rows || []).forEach(function (row) {
        three.appendChild(el('tr', {}, [
          el('td', { text: num(row.hz, 0) }),
          el('td', { text: num(row.mean_db, 2) }),
          el('td', { text: row.badge || m.three_d.badge || '' })
        ]));
      });
      wrap.appendChild(three);
    }
    return wrap;
  }

  function importPanel(view) {
    var meta = view.measurement_import || {};
    if (!meta.enabled) { return null; }
    var form = el('form', { class: 'table-box', 'data-import': 'panel' }, []);
    form.appendChild(el('div', { class: 'chart-title', text: 'Import measurement' }));
    var file = el('input', { type: 'file', name: 'measurement_file',
                             accept: '.txt,.csv' });
    var distance = el('input', { type: 'number', name: 'measurement_distance',
                                 step: '0.01', min: '0.1',
                                 placeholder: 'distance (m)' });
    var drive = el('input', { type: 'number', name: 'measurement_drive',
                              step: '0.01', min: '0.01',
                              placeholder: 'drive (V rms)' });
    var ground = el('input', { type: 'checkbox', name: 'measurement_ground' });
    var note = el('div', { class: 'muted', 'data-import': 'note' });
    var button = el('button', { type: 'submit' }, [el('span', { text: 'Import' })]);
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
        window.HornflowDom.post(meta.action, {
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

  function render(pane, view) {
    if (!pane) { return; }
    while (pane.firstChild) { pane.removeChild(pane.firstChild); }
    pane.appendChild(tiles(view));
    var acoustics = acousticsNote(view);
    if (acoustics) { pane.appendChild(acoustics); }
    var ground = groundNote(view);
    if (ground) { pane.appendChild(ground); }
    var field = fieldNote(view);
    if (field) { pane.appendChild(field); }
    var event = eventNote(view);
    if (event) { pane.appendChild(event); }
    // The 1-D model check's own sentence (ADR-0018, D1 as amended): it describes the
    // 1-D model, so it sits over the 1-D curves and is never a verdict on the solver.
    if (view.one_d_note) {
      pane.appendChild(el('div', { class: 'muted one-d-note', 'data-one-d': 'note',
                                   text: view.one_d_note }));
    }
    // The portable build sits above the acoustic charts so the ui-shots
    // artifact shows it; the charts and tables follow.
    var portable = portableSection(view);
    if (portable) { pane.appendChild(portable); }
    var measured = measurementSection(view);
    if (measured) { pane.appendChild(measured); }
    var importer = importPanel(view);
    if (importer) { pane.appendChild(importer); }
    pane.appendChild(chartList(view));
    pane.appendChild(architectureTable(view));
    pane.appendChild(sensitivityTable(view));
    var note = dspNote(view);
    if (note) { pane.appendChild(note); }
  }

  // The Bench draws the same tiles as Results, so it uses this renderer rather
  // than a second copy of the badge and colour rules.
  window.HornflowResults = { render: render, tiles: tiles,
                             evidenceClass: evidenceClass };

  // Register the pane with the shell's tab registry (app.js defines it).  The
  // registry re-renders when this tab is the one on screen, so the page works
  // whether the user lands here first or clicks in later.
  if (window.HornflowTabs) {
    window.HornflowTabs.register('results', 'Results', function () {
      window.HornflowResults.render(document.getElementById('pane-results'),
                                   window.HornflowView || {});
    });
  }
}());
