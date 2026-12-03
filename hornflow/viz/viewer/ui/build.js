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
