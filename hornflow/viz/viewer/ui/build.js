/* The Build tab: what to cut, what to print, and the mouth sizes that fit.
 *
 * Every number, badge and note is the model's (`view.tables.portable`, built by
 * `hornflow/portable/report.py`); this file only places them.  T3 (HORN-184)
 * turns these cards into the 05b mockup.
 */
(function () {
  'use strict';

  var el = window.HornflowDom.el;

  function num(v, digits) {
    if (v === null || v === undefined || v !== v) { return 'n/a'; }
    return Number(v).toFixed(digits === undefined ? 1 : digits);
  }

  function card(title, sub) {
    var head = el('div', { class: 'card-head' }, [
      el('h2', { class: 'card-title', text: title })]);
    if (sub) { head.appendChild(el('span', { class: 'sub muted', text: sub })); }
    return el('section', { class: 'card' }, [head]);
  }

  function dataTable(rows, columns) {
    var table = el('table', { class: 'data' }, [
      el('tr', {}, columns.map(function (c) {
        return el('th', { class: c.num ? 'num' : '', text: c.label });
      }))]);
    rows.forEach(function (cells) {
      table.appendChild(el('tr', {}, cells.map(function (cell, i) {
        var spec = columns[i] || {};
        return el('td', { class: spec.num ? 'num' : '',
                          text: cell === null || cell === undefined ? 'n/a' : String(cell) });
      })));
    });
    return table;
  }

  function piecesCard(p) {
    var box = card('Parts to cut and print',
                   (p.pieces || []).length
                     ? num((p.pieces || []).length, 0) + ' piece groups' : '');
    if (p.corners_note) {
      box.appendChild(el('p', { class: 'note muted', text: p.corners_note }));
    }
    if (p.evidence_note) {
      box.appendChild(el('p', { class: 'note muted', text: p.evidence_note }));
    }
    box.appendChild(dataTable((p.pieces || []).map(function (row) {
      return [row.name, num(row.area_m2, 2), num(row.sheet_thickness_mm, 1),
              num(row.sheet_mass_kg, 2),
              num(row.bbox_width_mm, 0) + ' x ' + num(row.bbox_height_mm, 0)];
    }), [{ label: 'Piece' }, { label: 'Area (m2)', num: true },
         { label: 'Thickness (mm)', num: true }, { label: 'Sheet mass (kg)', num: true },
         { label: 'Bounding box (mm)', num: true }]));
    if ((p.pieces || []).length && p.pieces[0].note) {
      box.appendChild(el('p', { class: 'note muted', text: p.pieces[0].note }));
    }
    return box;
  }

  function mouthCard(p) {
    var box = card('Mouth size', 'same length and throat');
    box.appendChild(dataTable((p.mouth_options || []).map(function (row) {
      return [num(row.area_m2, 2), num(row.width_m, 3), num(row.height_m, 3),
              num(row.flare_fc_hz, 1) + ' Hz'];
    }), [{ label: 'Mouth (m2)', num: true }, { label: 'Width (m)', num: true },
         { label: 'Height (m)', num: true }, { label: 'Flare', num: true }]));

    var cost = el('table', { class: 'data' }, [
      el('tr', {}, [el('th', { text: 'Case' }),
                    el('th', { class: 'num', text: '60 Hz' }),
                    el('th', { class: 'num', text: '65 Hz' }),
                    el('th', { class: 'num', text: '80 Hz' }),
                    el('th', { class: 'num', text: '100 Hz' }),
                    el('th', { class: 'num', text: '150 Hz' }),
                    el('th', { class: 'num', text: 'Mean 60 to 200 (dB)' }),
                    el('th', { class: 'num', text: 'Ripple 60 to 200 (dB)' }),
                    el('th', { class: 'num', text: 'Against the brief (dB)' })])
    ]);
    function costRow(row, label, spl, mean, ripple, delta) {
      return el('tr', { 'data-mouth': label }, [
        el('td', { text: label + ', ' + num(row.area_m2, 2) + ' m2' }),
        el('td', { class: 'num', text: num(spl['60'], 1) }),
        el('td', { class: 'num', text: num(spl['65'], 1) }),
        el('td', { class: 'num', text: num(spl['80'], 1) }),
        el('td', { class: 'num', text: num(spl['100'], 1) }),
        el('td', { class: 'num', text: num(spl['150'], 1) }),
        el('td', { class: 'num', text: num(mean, 2) }),
        el('td', { class: 'num', text: num(ripple, 2) }),
        el('td', { class: 'num', text: num(delta, 2) })]);
    }
    (p.mouth_options || []).forEach(function (row) {
      cost.appendChild(costRow(row, 'Free space', row.spl_db || {},
        row.mean_db_60_200, row.ripple_db_60_200, row.delta_db_vs_brief));
      cost.appendChild(costRow(row, 'On the ground', row.ground_spl_db || {},
        row.ground_mean_db_60_200, row.ground_ripple_db_60_200,
        row.ground_delta_db_vs_brief));
    });
    box.appendChild(cost);
    if (p.one_d_note) {
      box.appendChild(el('p', { class: 'note muted one-d-note', text: p.one_d_note }));
    }
    return box;
  }

  // The mouth decision (T3a, HORN-184): one column per size, every number with the
  // label the model gave it, the three 3-D curves and their 1-D ground curves, and
  // one button.  The page ranks nothing; the owner reads and picks.
  function mouthDecisionCard(view, mount) {
    var d = ((view || {}).tables || {}).portable || {};
    d = d.mouth_decision;
    if (!d) { return null; }
    var box = card(d.title, 'the owner decides: nothing here is ranked or suggested');
    var chosen = d.select ? d.select.default_area_m2 : null;

    function paintSelection() {
      var cells = box.querySelectorAll('[data-area]');
      Array.prototype.forEach.call(cells, function (cell) {
        cell.setAttribute('data-chosen',
                          String(cell.getAttribute('data-area')) === String(chosen)
                            ? 'true' : 'false');
      });
      Array.prototype.forEach.call(box.querySelectorAll('.seg button'), function (b) {
        b.setAttribute('aria-pressed',
                       String(b.getAttribute('data-area')) === String(chosen)
                         ? 'true' : 'false');
      });
      var label = box.querySelector('[data-chosen-label]');
      if (label) { label.textContent = 'Selected: ' + Number(chosen).toFixed(2) + ' m2'; }
    }

    var seg = el('div', { class: 'seg', role: 'group', 'aria-label': 'Mouth size' });
    d.columns.forEach(function (column) {
      var b = el('button', { type: 'button', 'data-area': String(column.area_m2),
                             text: column.label });
      b.addEventListener('click', function () {
        chosen = column.area_m2;
        paintSelection();
      });
      seg.appendChild(b);
    });
    box.appendChild(seg);

    var table = el('table', { class: 'data mouth-decision' }, [
      el('tr', {}, [el('th', { text: 'Row' })].concat(d.columns.map(function (c) {
        return el('th', { class: 'num', 'data-area': String(c.area_m2),
                          text: c.label });
      })))]);
    (d.rows || []).forEach(function (row) {
      var tr = el('tr', { 'data-row': row.key }, [el('td', { text: row.label })]);
      row.cells.forEach(function (cell, index) {
        var td = el('td', { class: 'num',
                            'data-area': String(d.columns[index].area_m2) });
        td.appendChild(document.createTextNode(cell.text));
        if (cell.label) {
          td.appendChild(el('span', { class: 'chip optional badge-in-cell',
                                      text: cell.label }));
        }
        tr.appendChild(td);
      });
      table.appendChild(tr);
    });
    box.appendChild(table);

    var notes = el('div', { class: 'mouth-dips' });
    (d.dips || []).forEach(function (line) {
      notes.appendChild(el('p', { class: 'note muted', text: line }));
    });
    box.appendChild(notes);

    var chart = el('div', { class: 'chart-box', 'role': 'group',
                            'aria-label': 'Mouth curves' });
    box.appendChild(chart);
    if (window.HornflowCharts && d.chart) {
      window.HornflowCharts.line(chart, {
        x: d.chart.f_hz, xLog: true, band: d.chart.band_hz,
        xLabel: d.chart.x_label, yLabel: d.chart.y_label,
        label: d.chart.label, series: d.chart.series
      });
    }

    var actions = el('div', { class: 'mouth-actions' }, [
      el('span', { class: 'note muted', 'data-chosen-label': 'true' }),
      (function () {
        var b = el('button', { class: 'btn-primary', type: 'button',
                               text: 'Use the selected size' });
        b.addEventListener('click', function () {
          var runId = (view.run || {}).run_id;
          if (!runId || view.host !== 'local' || !d.select) { return; }
          b.disabled = true;
          window.HornflowDom.post(d.select.action, {
            run_id: runId, overrides: {}, mouth_area_m2: chosen
          }).then(function () {
            return fetch('/api/view');
          }).then(function (r) {
            return r.ok ? r.json() : null;
          }).then(function (next) {
            if (next && window.HornflowApplyView) { window.HornflowApplyView(next); }
            if (window.HornflowTabs) { window.HornflowTabs.activate('diary'); }
          }).catch(function (error) {
            b.disabled = false;
            mount.appendChild(el('p', { class: 'note bad',
                                        text: error.message || 'the run did not start' }));
          });
        });
        return b;
      }())
    ]);
    box.appendChild(actions);
    box.appendChild(el('p', { class: 'note muted',
                              text: (d.select || {}).why || '' }));
    paintSelection();
    return box;
  }

  function mouthCheckCard(p) {
    var m = p.mouth_3d;
    if (!m) { return null; }
    var box = card('3-D mouth check');
    box.appendChild(el('p', { class: 'note muted', 'data-mouth-3d': 'label',
                              text: m.label || '' }));
    box.appendChild(dataTable((m.sizes || []).map(function (row) {
      return [num(row.area_m2, 2), num((row.mean_db_60_200 || {}).value, 2),
              num((row.ripple_db_60_200 || {}).value, 2)];
    }), [{ label: 'Mouth (m2)', num: true },
         { label: 'Mean 60 to 200 (dB)', num: true },
         { label: 'Ripple 60 to 200 (dB)', num: true }]));
    var delta = m.delta_090_minus_160_db || {};
    var rippleDelta = m.delta_ripple_090_minus_160_db || {};
    box.appendChild(el('p', { class: 'note muted', 'data-mouth-3d': 'delta',
      text: '0.90 minus 1.60: ' + num(delta.value, 2) + ' dB mean, ' +
            num(rippleDelta.value, 2) + ' dB ripple. ' + (m.label || '') }));
    return box;
  }

  function empty() {
    var box = card('Build');
    box.appendChild(el('p', { class: 'note muted',
      text: 'Not built yet: the portable build step writes the pieces, the mouth ' +
            'sizes and the checks after the fold is evaluated.' }));
    return box;
  }

  function render(pane, view) {
    if (!pane) { return; }
    while (pane.firstChild) { pane.removeChild(pane.firstChild); }
    var p = ((view || {}).tables || {}).portable;
    if (!p) { pane.appendChild(empty()); return; }
    // One column until T3 (HORN-184): the mouth cost table is nine columns and
    // does not fit two cards at 1440.  The 05b mockup's five-column mouth table
    // is T3's layout.
    var grid = el('div', { class: 'card-grid single',
                          'data-portable': 'section' }, []);
    grid.appendChild(piecesCard(p));
    grid.appendChild(mouthCard(p));
    var decision = mouthDecisionCard(view, pane);
    if (decision) { grid.appendChild(decision); }
    var check = mouthCheckCard(p);
    if (check) { grid.appendChild(check); }
    pane.appendChild(grid);
  }

  window.HornflowBuild = { render: render };

  // Register the pane with the shell's tab registry, so the tab draws
  // whether the page lands here first or the user clicks in later.
  if (window.HornflowTabs) {
    window.HornflowTabs.register('build', 'Build', function () {
      render(document.getElementById('pane-build'), window.HornflowView || {});
    });
  }
}());
