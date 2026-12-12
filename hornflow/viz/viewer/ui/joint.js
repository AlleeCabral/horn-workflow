/* The joint page: drawing 14 B, cut through one lap, and the seal every joint needs.
 *
 * The owner's final joint (2026-12-11): the smaller section's tile end with its stiff
 * bar, the foam strip, the bigger section's tile lapping 40 mm over it, the caul and
 * the strap.  Every size and every number is the run's `joint_detail` block (built by
 * `hornflow/manufacturing/skeleton.py`); this file places them.  The page opens on the
 * joint with the highest peak pressure and its picker lists J1 to J5 and the mouth
 * (HORN-223).  It has no tab of its own: Build's Joint detail button opens it and
 * Build stays the selected tab.
 */
(function () {
  'use strict';

  var el = window.HornflowDom.el;
  var picked = null;      // the joint the page shows; the model picks the hardest

  function num(value, digits) {
    if (value === null || value === undefined || value !== value) { return 'n/a'; }
    return Number(value).toFixed(digits === undefined ? 1 : digits);
  }

  function shape(name, attrs, text) {
    var node = document.createElementNS('http://www.w3.org/2000/svg', name);
    Object.keys(attrs).forEach(function (key) { node.setAttribute(key, attrs[key]); });
    if (text !== undefined) { node.appendChild(document.createTextNode(text)); }
    return node;
  }

  // A drawing label at the mockup's 15 px, marked so a test can hold it to that.
  function label(x, y, text, cls, anchor) {
    var node = shape('text', { x: x, y: y, class: 'joint-label ' + (cls || ''),
                               'text-anchor': anchor || 'start' }, text);
    node.setAttribute('data-joint-label', text);
    return node;
  }

  // A leader line from a part of the drawing to its label, as drawing 14 B has them.
  function leader(x1, y1, x2) {
    return shape('line', { x1: x1, y1: y1, x2: x2, y2: y1, class: 'joint-leader' });
  }

  function pickedRow(detail) {
    var rows = detail.seal_rows || [];
    var wanted = picked || detail.selected;
    return rows.filter(function (row) { return row.label === wanted; })[0] || rows[0] || {};
  }

  // Drawing 14 B: the smaller tile end with its stiff bar, the foam, the bigger tile
  // lapping over it, the caul and the strap.  At the mouth the strap only holds the
  // corners, so the lap, the foam and the caul are not drawn.  The parts are drawn at
  // 1.35 across and 1.5 up on the mockup's own coordinates, so the drawing fills its
  // card while every name stays the mockup's 15 px (HORN-248).
  var SX = 1.35, SY = 1.5, X0 = 60, Y0 = 124, LABEL_X = 840;

  function px(x) { return (X0 + (Number(x) - X0) * SX).toFixed(1); }

  function py(y) { return (Y0 + (Number(y) - Y0) * SY).toFixed(1); }

  function drawing(detail, row) {
    var caul = detail.drawing.caul_mm || [];
    var kids = [];
    var title = el('div', { class: 'card-head' }, [
      el('h2', { class: 'card-title', text: 'The joint, cut along the horn' })]);
    var box = el('section', { class: 'card joint-drawing', 'data-joint': 'drawing' }, [title]);
    box.appendChild(el('p', { class: 'note muted', 'data-joint': 'reading', text:
      'A cut through the top wall. Outside is up, inside of the horn is down. Green: ' +
      'the smaller section, towards the throat. Purple: the next, bigger one.' }));
    // The parts on the left, their names stacked on the right with a leader each, as
    // drawing 14 B sets them out.
    kids.push(shape('rect', { x: px(60), y: py(230), width: (340 * SX).toFixed(1),
                              height: (40 * SY).toFixed(1), rx: '2',
                              class: 'joint-tile joint-tile-a',
                              'data-joint-part': 'smaller tile' }));
    if (row.seal) {
      kids.push(shape('rect', { x: px(200), y: py(208), width: (200 * SX).toFixed(1),
                                height: (22 * SY).toFixed(1), rx: '2',
                                class: 'joint-stiff',
                                'data-joint-part': 'stiff bar' }));
      kids.push(shape('rect', { x: px(300), y: py(194), width: (170 * SX).toFixed(1),
                                height: (14 * SY).toFixed(1), rx: '2',
                                class: 'joint-foam',
                                'data-joint-part': 'foam strip' }));
      kids.push(shape('rect', { x: px(300), y: py(154), width: (320 * SX).toFixed(1),
                                height: (40 * SY).toFixed(1), rx: '2',
                                class: 'joint-tile joint-tile-b',
                                'data-joint-part': 'bigger tile' }));
      kids.push(shape('rect', { x: px(280), y: py(138), width: (220 * SX).toFixed(1),
                                height: (16 * SY).toFixed(1), rx: '2',
                                class: 'joint-caul', 'data-joint-part': 'caul' }));
      kids.push(shape('rect', { x: px(260), y: py(124), width: (260 * SX).toFixed(1),
                                height: (14 * SY).toFixed(1), rx: '2',
                                class: 'joint-strap',
                                'data-joint-part': 'strap' }));
      kids.push(label(LABEL_X, py(124), 'strap, one round the joint', 'strap'));
      kids.push(leader(px(520), py(131), LABEL_X - 4));
      kids.push(label(LABEL_X, py(148), 'caul over the overlap, ' + num(caul[1], 0) +
                      ' mm wide', 'caul'));
      kids.push(leader(px(500), py(146), LABEL_X - 4));
      kids.push(label(LABEL_X, py(172), row.bigger || 'the bigger tile laps 40 mm',
                      'tile-b'));
      kids.push(leader(px(620), py(174), LABEL_X - 4));
      kids.push(label(LABEL_X, py(200), 'foam strip in the overlap', 'foam'));
      kids.push(leader(px(470), py(201), LABEL_X - 4));
      kids.push(label(LABEL_X, py(224), 'stiff bar on the ' + (row.smaller || 'tile end'),
                      'stiff'));
      kids.push(leader(px(400), py(219), LABEL_X - 4));
      kids.push(label(LABEL_X, py(250), row.smaller || 'the smaller tile end', 'tile-a'));
      kids.push(leader(px(400), py(250), LABEL_X - 4));
      kids.push(label(px(64), py(320), 'Nothing sticks into the horn: the bore steps ' +
                      'outward by ' + num(detail.drawing.step_mm, 1) + ' mm, the way the ' +
                      'horn grows anyway.', 'note'));
    } else {
      kids.push(shape('rect', { x: px(300), y: py(154), width: (320 * SX).toFixed(1),
                                height: (40 * SY).toFixed(1), rx: '2',
                                class: 'joint-tile joint-tile-b',
                                'data-joint-part': 'mouth corner' }));
      kids.push(shape('rect', { x: px(260), y: py(124), width: (260 * SX).toFixed(1),
                                height: (14 * SY).toFixed(1), rx: '2',
                                class: 'joint-strap',
                                'data-joint-part': 'strap' }));
      kids.push(label(LABEL_X, py(124), 'strap, one at the mouth', 'strap'));
      kids.push(leader(px(520), py(131), LABEL_X - 4));
      kids.push(label(LABEL_X, py(176), 'the mouth: strap only, no seal', 'tile-b'));
      kids.push(leader(px(620), py(178), LABEL_X - 4));
      kids.push(label(LABEL_X, py(250), row.smaller || 'the smaller tile end', 'tile-a'));
      kids.push(leader(px(400), py(250), LABEL_X - 4));
      kids.push(label(px(64), py(320), 'At the mouth the strap only holds the corners: ' +
                      'no foam, no caul and no seal are needed there.', 'note'));
    }
    var node = shape('svg', { viewBox: '0 0 1080 440', class: 'joint-svg', role: 'img' },
                     null);
    node.setAttribute('aria-label', 'The joint, cut along the horn: the smaller tile end ' +
      'with its stiff bar, the foam strip, the bigger tile lapping 40 mm over it, the ' +
      'caul and the strap');
    kids.forEach(function (kid) { node.appendChild(kid); });
    box.appendChild(node);
    return box;
  }

  function picker(detail) {
    var select = el('select', { class: 'joint-picker', 'data-joint': 'picker',
                                'aria-label': 'Joint' });
    (detail.seal_rows || []).forEach(function (row) {
      var option = el('option', { value: row.label, text: row.label + ', ' +
                                  Number(row.x_m).toFixed(2) + ' m' });
      if (row.label === pickedRow(detail).label) {
        option.setAttribute('selected', 'selected');
      }
      select.appendChild(option);
    });
    select.addEventListener('change', function () {
      picked = select.value;
      render(document.getElementById('pane-joint'), window.HornflowView || {});
    });
    return select;
  }

  function thisJoint(detail, row, picked) {
    var rails = detail.corner_rails || {};
    var box = el('div', { class: 'build-checks', 'data-joint': 'this-joint' }, []);
    function line(name, value, tone) {
      return el('div', { class: 'check' }, [el('span', { text: name }),
        el('span', { class: tone || '', text: value })]);
    }
    box.appendChild(line('Lap', num(detail.this_joint.lap_mm, 0) + ' mm, over the foam'));
    box.appendChild(line('Strap', String(row.straps || 0) + ' round the joint'));
    box.appendChild(line('Cauls', num(row.cauls, 0) + ', one per wall'));
    box.appendChild(line('Foam', num(detail.this_joint.foam_mm, 2) +
                         ' mm closed cell EPDM'));
    box.appendChild(line('Bore step', num(detail.this_joint.step_mm, 1) + ' mm'));
    box.appendChild(line('Corner rails',
                         num(row.cauls === 0 ? 0 : 4, 0) + ' rails, ' +
                         (row.seal ? '2 latches on each, about ' + (rails.latch_text || 'n/a') +
                                     ' each' : 'no latches at the mouth')));
    box.appendChild(line('Leak check', 'not measured yet', 'term-warn'));
    return box;
  }

  function sealAside(detail) {
    var row = pickedRow(detail);
    var box = el('aside', { class: 'joint-aside', 'data-joint': 'seal' }, []);
    var drive = detail.drive === null || detail.drive === undefined
      ? 'the gate drive' : Number(detail.drive).toFixed(0) + ' V rms';
    box.appendChild(el('h2', { class: 'aside-title', text: 'Seal at ' + drive }));
    box.appendChild(el('p', { class: 'note muted', text: detail.note || '' }));
    // One badge for the whole table, in its header: every value under it is the same
    // analytical estimate (HORN-223).
    var gapHead = el('th', { class: 'num' }, [
      el('span', { text: 'Bare gap' }),
      el('span', { class: 'badge joint-evidence', 'data-evidence': detail.evidence || '',
                   'data-joint': 'badge', text: 'estimate' })]);
    var table = el('table', { class: 'data joint-table', 'data-joint': 'seal-table' }, [
      el('tr', {}, [el('th', { text: 'Joint' }), el('th', { class: 'num', text: 'Peak' }),
                    el('th', { class: 'num', text: 'Level' }), gapHead])]);
    (detail.seal_rows || []).forEach(function (line) {
      table.appendChild(el('tr', { 'data-seal-row': line.label,
                                  'data-seal-x': String(line.x_m),
                                  class: line.label === row.label ? 'joint-picked' : '' }, [
        el('td', { class: 'joint-name',
                   text: line.label + '  ' + Number(line.x_m).toFixed(2) + ' m' }),
        el('td', { class: 'num', text: num(line.peak_pa, 0) + ' Pa' }),
        el('td', { class: 'num', text: num(line.level_db, 1) + ' dB' }),
        el('td', { class: 'num', text: line.seal ? num(line.allowed_gap_mm, 2) + ' mm'
                                                 : 'no seal' })]));
    });
    box.appendChild(table);
    box.appendChild(el('h3', { class: 'k', text: 'This joint' }));
    box.appendChild(thisJoint(detail, row, picked));
    var actions = el('div', { class: 'aside-actions' }, [
      (function () {
        var b = el('button', { class: 'btn-primary', type: 'button',
                               text: 'Build one test lap first', 'data-open': 'test-lap' });
        b.addEventListener('click', function () {
          if (window.HornflowTabs) { window.HornflowTabs.activate('build'); }
          var card = document.querySelector('[data-test-lap="card"]');
          if (card && card.scrollIntoView) { card.scrollIntoView({ block: 'center' }); }
        });
        return b;
      }()),
      (function () {
        var b = el('button', { class: 'btn-secondary', type: 'button', text: 'Back to Build',
                               'data-open': 'build' });
        b.addEventListener('click', function () {
          if (window.HornflowTabs) { window.HornflowTabs.activate('build'); }
        });
        return b;
      }())]);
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
          'This run has no skeleton horn block, so it has no joint to draw: the lap ' +
          'and its seal come from the skeleton build.' })]));
      return;
    }
    var row = pickedRow(detail);
    var head = el('div', { class: 'joint-head' }, [
      el('p', { class: 'note', text: detail.title || 'Joint B, cut along the horn' }),
      picker(detail)]);
    pane.appendChild(el('div', { class: 'joint-layout' }, [
      el('div', { class: 'joint-main' }, [head, drawing(detail, row)]),
      sealAside(detail)]));
  }

  window.HornflowJoint = { render: render };
  (function () {
    var panes = document.getElementById('panes');
    if (panes && !document.getElementById('pane-joint')) {
      var section = el('section', { class: 'pane inactive', id: 'pane-joint',
                                    role: 'tabpanel', 'aria-hidden': 'true' });
      panes.appendChild(section);
    }
    if (window.HornflowTabs) {
      // No label: the joint page has no tab of its own, it opens from Build's
      // button and Build stays the selected tab (HORN-223).
      window.HornflowTabs.register('joint', null, function () {
        render(document.getElementById('pane-joint'), window.HornflowView || {});
      });
      if (/[?&]tab=joint\b/.test(window.location.search)) {
        window.HornflowTabs.activate('joint');
      }
    }
  }());
}());
