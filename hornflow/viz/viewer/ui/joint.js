/* The joint page: a section through one joint, and the seal every joint needs.
 *
 * Mockup 07b.  Every size and every number is the run's `joint_detail` block
 * (built by `hornflow/manufacturing/skeleton.py` from `joints.joint_report`); this
 * file places them.  The lamp on the right is the joint the picture opens on: the
 * one with the highest peak pressure (HORN-223).
 */
(function () {
  'use strict';

  var el = window.HornflowDom.el;

  function num(value, digits) {
    if (value === null || value === undefined || value !== value) { return 'n/a'; }
    return Number(value).toFixed(digits === undefined ? 1 : digits);
  }

  function shape(name, attrs) {
    var node = document.createElementNS('http://www.w3.org/2000/svg', name);
    Object.keys(attrs).forEach(function (key) { node.setAttribute(key, attrs[key]); });
    return node;
  }

  // A drawing label at the mockup's 15 px, marked so a test can hold it to that.
  function label(x, y, text, cls) {
    var node = shape('text', { x: x, y: y, class: 'joint-label ' + (cls || ''),
                               'font-size': '15', 'data-joint-label': text });
    node.appendChild(document.createTextNode(text));
    return node;
  }

  function drawingPanel(detail) {
    var draw = detail.drawing || {};
    var box = el('section', { class: 'card joint-drawing', 'data-joint': 'drawing' }, []);
    box.appendChild(el('div', { class: 'card-head' }, [
      el('h2', { class: 'card-title', text: detail.title || 'Frame at the joint' })]));
    var kids = [];
    // Two frame bars face to face, a tile on each, the cord in its groove next to the
    // bore, the inserts and the latch on the outside (mockup 07b).
    kids.push(shape('rect', { x: '470', y: '170', width: '90', height: '240',
                              class: 'joint-bar', 'data-joint-part': 'bar' }));
    kids.push(shape('rect', { x: '560', y: '170', width: '90', height: '240',
                              class: 'joint-bar joint-bar-far', 'data-joint-part': 'bar 2' }));
    kids.push(shape('rect', { x: '50', y: '410', width: '510', height: '54',
                              class: 'joint-tile joint-tile-a', 'data-joint-part': 'tile' }));
    kids.push(shape('rect', { x: '560', y: '410', width: '510', height: '54',
                              class: 'joint-tile joint-tile-b', 'data-joint-part': 'tile 2' }));
    kids.push(shape('rect', { x: '560', y: '368', width: '18.6', height: '31.2',
                              class: 'joint-groove', 'data-joint-part': 'groove' }));
    kids.push(shape('circle', { cx: '560', cy: '383.6', r: '12',
                                class: 'joint-cord', 'data-joint-part': 'cord' }));
    kids.push(shape('rect', { x: '398', y: '134', width: '324', height: '36',
                              class: 'joint-latch', 'data-joint-part': 'latch' }));
    kids.push(shape('rect', { x: '446', y: '98', width: '60', height: '36',
                              class: 'joint-strap', 'data-joint-part': 'strap' }));
    kids.push(shape('rect', { x: '488', y: '170', width: '24', height: '84',
                              class: 'joint-insert', 'data-joint-part': 'insert' }));
    kids.push(shape('rect', { x: '608', y: '170', width: '24', height: '84',
                              class: 'joint-insert', 'data-joint-part': 'insert 2' }));
    kids.push(label(110, 86, 'latch, outside face'));
    kids.push(label(62, 542, 'near tile, ' + num(draw.tile_mm, 0) + ' mm', 'ok'));
    kids.push(label(710, 542, 'far tile, ' + num(draw.tile_mm, 0) + ' mm', 'far'));
    kids.push(label(170, 290, 'near bar'));
    kids.push(label(674, 290, 'far bar, both ' + num(draw.bar_mm, 0) + ' mm'));
    kids.push(label(660, 368, num(draw.cord_mm, 0) + ' mm EPDM cord, ' +
                              num((draw.groove_mm || [])[0], 2) + ' x ' +
                              num((draw.groove_mm || [])[1], 2) + ' mm groove', 'cord'));
    kids.push(label(674, 218, 'threaded wood inserts', 'insert'));
    kids.push(label(50, 26, 'section through one wall, drawn to scale, bar face ' +
                            num(draw.face_mm, 0) + ' mm', 'note'));
    var node = shape('svg', { viewBox: '0 0 960 560', class: 'joint-svg', role: 'img',
                              'aria-label': 'Section through one joint: two frame bars face ' +
                                'to face, a tile on each, the EPDM cord in its groove next to ' +
                                'the bore, and the latch outside' });
    kids.forEach(function (kid) { node.appendChild(kid); });
    box.appendChild(node);
    return box;
  }

  function sealAside(detail) {
    var box = el('aside', { class: 'joint-aside', 'data-joint': 'seal' }, []);
    var drive = detail.drive === null || detail.drive === undefined
      ? 'the gate drive' : Number(detail.drive).toFixed(0) + ' V rms';
    box.appendChild(el('h2', { class: 'aside-title',
                               text: 'Seal at ' + drive }));
    box.appendChild(el('p', { class: 'note muted',
                              text: detail.note || '' }));
    var table = el('table', { class: 'data joint-table', 'data-joint': 'seal-table' }, [
      el('tr', {}, [el('th', { text: 'Joint' }), el('th', { class: 'num', text: 'Peak' }),
                    el('th', { class: 'num', text: 'Level' }),
                    el('th', { class: 'num', text: 'Bare gap allowed' })])]);
    (detail.seal_rows || []).forEach(function (row) {
      table.appendChild(el('tr', { 'data-seal-row': row.label,
                                   'data-seal-x': String(row.x_m),
                                   class: row.label === detail.selected ? 'joint-picked' : '' }, [
        el('td', { class: 'joint-name',
                   text: row.label + ' ' + Number(row.x_m).toFixed(2) + ' m' }),
        el('td', { class: 'num', text: num(row.peak_pa, 0) + ' Pa' }),
        el('td', { class: 'num', text: num(row.level_db, 1) + ' dB' }),
        (function () {
          var cell = el('td', { class: 'num joint-gap' }, [
            el('span', { text: num(row.allowed_gap_mm, 2) + ' mm' })]);
          cell.appendChild(el('span', { class: 'badge joint-evidence',
                                        'data-evidence': row.evidence,
                                        text: row.evidence }));
          return cell;
        }())]));
    });
    box.appendChild(table);
    box.appendChild(el('h3', { class: 'k', text: 'This joint' }));
    var picked = (detail.seal_rows || []).filter(function (row) {
      return row.label === detail.selected;
    })[0] || {};
    var rows = el('div', { class: 'aside-rows', 'data-joint': 'this-joint' }, [
      el('div', { class: 'row' }, [el('span', { text: 'Latches' }),
        el('span', { class: 'v', text: (picked.latches || 0) + ' along the joint, one ' +
                     'every ' + num((detail.drawing || {}).latch_spacing_mm, 0) + ' mm' })]),
      el('div', { class: 'row' }, [el('span', { text: 'Cord, whole horn' }),
        el('span', { class: 'v', text: 'about ' + num(detail.cord_total_m, 1) + ' m' })]),
      el('div', { class: 'row' }, [el('span', { text: 'Step in the bore' }),
        el('span', { class: 'v ok', text: 'none, frames flush' })]),
      el('div', { class: 'row' }, [el('span', { text: 'Leak check' }),
        el('span', { class: 'v warn', text: 'not measured yet' })])]);
    box.appendChild(rows);
    var actions = el('div', { class: 'aside-actions' }, [
      (function () {
        var b = el('button', { class: 'btn-secondary', type: 'button', text: 'Back to Build',
                               'data-open': 'build' });
        b.addEventListener('click', function () {
          if (window.HornflowTabs) { window.HornflowTabs.activate('build'); }
        });
        return b;
      }()),
      el('p', { class: 'note muted', 'data-joint': 'corner', text:
        'Build one test corner first (HORN-169): the corner card on Build prints the ' +
        'joint this table measures.' })]);
    box.appendChild(actions);
    return box;
  }

  function render(pane, view) {
    if (!pane) { return; }
    while (pane.firstChild) { pane.removeChild(pane.firstChild); }
    var detail = (view || {}).joint_detail || {};
    if (!detail.seal_rows || !detail.seal_rows.length) {
      pane.appendChild(el('section', { class: 'card', 'data-no-joint': 'sentence' }, [
        el('p', { class: 'note', text:
          'This run has no skeleton horn block, so it has no joint to draw: the ' +
          'frames and their seal come from the skeleton build.' })]));
      return;
    }
    pane.appendChild(el('div', { class: 'joint-layout' },
                        [el('div', { class: 'joint-main' }, [drawingPanel(detail)]),
                         sealAside(detail)]));
  }

  window.HornflowJoint = { render: render };
  (function () {
    var panes = document.getElementById('panes');
    if (panes && !document.getElementById('pane-joint')) {
      var section = el('section', { class: 'pane inactive', id: 'pane-joint', role: 'tabpanel',
                                    'aria-labelledby': 'tab-joint', 'aria-hidden': 'true' });
      panes.appendChild(section);
    }
    if (window.HornflowTabs) {
      window.HornflowTabs.register('joint', 'Joint', function () {
        render(document.getElementById('pane-joint'), window.HornflowView || {});
      });
      var wanted = /[?&]tab=joint\b/.test(window.location.search);
      if (wanted) { window.HornflowTabs.activate('joint'); }
    }
  }());
}());
