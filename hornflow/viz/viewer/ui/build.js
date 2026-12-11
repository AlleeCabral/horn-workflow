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

  // The mouth decision (T3a, HORN-184): one column per size, every number with the
  // label the model gave it, the three 3-D curves and their 1-D ground curves, and
  // one button.  The page ranks nothing; the owner reads and picks.
  function mouthDecisionCard(view) {
    var d = ((view || {}).tables || {}).portable || {};
    d = d.mouth_decision;
    if (!d) { return null; }
    var box = card(d.title, 'the owner decides: nothing here is ranked or suggested');
    var chosen = pickedArea(d);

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
        pickedSize = chosen;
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
        td.appendChild(el('span', { class: 'cell-value', text: cell.text }));
        if (cell.label) {
          td.appendChild(el('span', { class: 'cell-3d', text: cell.label }));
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
    if (d.note) {
      notes.appendChild(el('p', { class: 'note muted', 'data-mouth-note': 'true',
                                  text: d.note }));
    }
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

    // The selected size and the model's confirmation sit on the button's own row, so
    // a person reads the answer where they clicked (round 3).
    var notice = el('span', { class: 'note ok', 'data-started': 'notice',
                              text: startedNotice || '' });
    var problem = el('span', { class: 'note bad', 'data-start-error': 'true' });
    var actions = el('div', { class: 'mouth-actions' }, [
      el('span', { class: 'note muted', 'data-chosen-label': 'true' }),
      (function () {
        var b = el('button', { class: 'btn-primary', type: 'button',
                               text: 'Use the selected size' });
        b.addEventListener('click', function () {
          var runId = (view.run || {}).run_id;
          if (!runId || view.host !== 'local' || !d.select) { return; }
          b.disabled = true;
          problem.textContent = '';
          window.HornflowDom.post(d.select.action, {
            run_id: runId, overrides: {}, mouth_area_m2: chosen
          }).then(function (out) {
            // The sentence is the model's; the page prints it beside the button and
            // moves to the design that was just started (HORN-237).
            startedNotice = (out && out.notice && out.notice.text) || null;
            notice.textContent = startedNotice || '';
            return fetch('/api/view');
          }).then(function (r) {
            return r.ok ? r.json() : null;
          }).then(function (next) {
            if (next && window.HornflowApplyView) { window.HornflowApplyView(next); }
          }).catch(function (error) {
            b.disabled = false;
            problem.textContent = error.message || 'the run did not start';
          });
        });
        return b;
      }()),
      notice,
      problem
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

  // ---------------------------------------------------------------- 05b
  var variant = 'ls';
  // The size the person picked stays marked on the button row while the page
  // lives, so a view refresh does not snap it back to the model's default.
  var pickedSize = null;
  // The model's one sentence about the design this page just started, kept across
  // the view refresh so the person sees it beside the button (HORN-237).
  var startedNotice = null;

  function pickedArea(d) {
    var columns = d.columns || [];
    var kept = columns.filter(function (column) {
      return String(column.area_m2) === String(pickedSize);
    })[0];
    if (kept) { return kept.area_m2; }
    return d.select ? d.select.default_area_m2 : null;
  }

  function svg(view_box, kids, label) {
    var node = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    node.setAttribute('viewBox', view_box);
    node.setAttribute('class', 'build-svg');
    node.setAttribute('role', 'img');
    node.setAttribute('aria-label', label);
    kids.forEach(function (kid) { node.appendChild(kid); });
    return node;
  }

  function shape(name, attrs) {
    var node = document.createElementNS('http://www.w3.org/2000/svg', name);
    Object.keys(attrs).forEach(function (key) { node.setAttribute(key, attrs[key]); });
    return node;
  }

  function textAt(x, y, body, cls, anchor) {
    var node = shape('text', { x: x, y: y, class: cls || 'build-label' });
    if (anchor) { node.setAttribute('text-anchor', anchor); }
    node.appendChild(document.createTextNode(body));
    return node;
  }

  function sideCard(build) {
    var side = build.side;
    var box = card('Playing: on the ground',
                   'side view, to scale, ' + (side.length_mm / 1000).toFixed(2) + ' m');
    // The picture keeps its own height (about 420 px at 1440) and the viewBox
    // scales inside it: a wider window shows the duct longer, not taller.
    box.classList.add('build-side');
    var kids = [];
    var half = Math.max.apply(null, side.outline.map(function (point) {
      return Math.abs(point[1]);
    }));
    var width = side.length_mm + 80;
    var height = 2 * half + 40;
    var centre = half + 20;
    var path = side.outline.map(function (point, index) {
      return (index ? 'L' : 'M') + (point[0] + 40) + ' ' + (centre - point[1]);
    }).join(' ') + ' Z';
    kids.push(shape('path', { d: path, class: 'build-outline' }));
    side.rings.forEach(function (ring) {
      var x = ring.s_mm[0] + 40;
      var w = Math.max(4, ring.s_mm[1] - ring.s_mm[0]);
      kids.push(shape('rect', { x: x, y: centre - ring.height_mm / 2, width: w,
                                height: ring.height_mm, class: 'build-ring' }));
    });
    kids.push(shape('line', { x1: side.split_mm + 40, y1: 6, x2: side.split_mm + 40,
                              y2: height - 20, class: 'build-joint' }));
    kids.push(textAt(side.split_mm / 2 + 40, height - 10, side.ring_note,
                     'build-label', 'middle'));
    kids.push(textAt((side.split_mm + side.length_mm) / 2 + 40, centre + 4,
                     side.mouth.width_mm + ' x ' + side.mouth.height_mm + ' mm mouth',
                     'build-label', 'middle'));
    kids.push(textAt(side.split_mm + 44, 16, side.joint_note, 'build-label'));
    [[0, '0.0 m'], [0.5, '0.5 m'], [1.0, '1.0 m'], [1.5, '1.5 m']].forEach(function (tick) {
      var x = tick[0] * 1000 + 40;
      if (tick[0] * 1000 > side.length_mm) { return; }
      kids.push(textAt(x, height - 1, tick[1], 'build-tick', 'middle'));
    });
    box.appendChild(svg('0 0 ' + width + ' ' + height, kids,
                        'Side view: ' + side.rings.length + ' printed rings, then the ' +
                        'mouth part, ' + (side.length_mm / 1000).toFixed(2) + ' m in total'));
    return box;
  }

  // The skeleton horn from the side (HORN-222, round 3): the printed throat, then
  // the five plywood sections between the frames, at the height the parts are cut.
  // It sits under the card's title, where the mockup puts it; nothing is computed
  // here, every point comes from the run's skeleton block.
  function skeletonSideView(sk) {
    var side = sk.side;
    if (!side) { return null; }
    var box = el('div', { class: 'skeleton-side', 'data-skeleton-side': 'view' }, []);
    var kids = [];
    var half = Math.max.apply(null, side.outline.map(function (point) {
      return Math.abs(point[1]);
    }));
    // The drawing's own scale: the duct fills 980 px across and 170 px up, the way
    // the mockup draws it.  A millimetre is not a pixel here; the shape, the sizes
    // and the joints are the run's.
    var span = 980;
    var rise = 170;
    var view_width = span + 240;
    var view_height = 232;
    function px(point) {
      return [40 + point[0] * span / side.length_mm,
              100 - point[1] * rise / (2 * Math.max(1, half))];
    }
    // Each section is drawn as itself, in the tone the 3-D viewer gives that piece
    // (mockup 09 and 11): the printed throat grey, then S1 to S5.
    (side.sections || []).forEach(function (section) {
      var points = (section.outline || []).map(px);
      var d = points.map(function (point, index) {
        return (index ? 'L' : 'M') + point[0].toFixed(1) + ' ' + point[1].toFixed(1);
      }).join(' ') + ' Z';
      var group = shape('g', { class: 'build-sec build-sec-' + section.index,
                               'data-section': String(section.index) });
      group.appendChild(shape('path', { d: d }));
      var label = shape('text', {
        x: (40 + (section.from_mm + section.to_mm) / 2 * span / side.length_mm).toFixed(1),
        y: 104, 'text-anchor': 'middle' });
      label.appendChild(document.createTextNode(section.label));
      group.appendChild(label);
      kids.push(group);
    });
    (side.joints_mm || []).forEach(function (joint) {
      var x = 40 + joint * span / side.length_mm;
      kids.push(shape('line', { x1: x, y1: 8, x2: x, y2: view_height - 40,
                                class: 'build-joint' }));
    });
    kids.push(textAt(40 + side.printed_to_mm / 2 * span / side.length_mm,
                     view_height - 22, 'Printed throat to ' +
                     (side.printed_to_mm / 1000).toFixed(2) + ' m',
                     'build-label', 'middle'));
    kids.push(textAt(40 + span + 12, 104,
                     side.mouth.width_mm + ' x ' + side.mouth.height_mm + ' mm mouth',
                     'build-label', 'start'));
    [[0, '0.0 m'], [0.5, '0.5 m'], [1.0, '1.0 m'], [1.5, '1.5 m']].forEach(function (tick) {
      if (tick[0] * 1000 > side.length_mm) { return; }
      kids.push(textAt(40 + tick[0] * 1000 * span / side.length_mm, view_height - 2,
                       tick[1], 'build-tick', 'middle'));
    });
    box.appendChild(svg('0 0 ' + view_width + ' ' + view_height, kids,
      'Side view of the skeleton horn: the printed throat to ' +
      (side.printed_to_mm / 1000).toFixed(2) + ' m, then ' + sk.sections +
      ' plywood sections to the ' + side.mouth.width_mm + ' by ' +
      side.mouth.height_mm + ' mm mouth'));
    box.appendChild(el('p', { class: 'note muted', 'data-skeleton-side': 'note', text:
      'Side view, drawn from this run: the printed throat in grey, then the five ' +
      'plywood sections, a frame at every joint.' }));
    return box;
  }

  function cutSheetsCard(build) {
    var box = card('Cut sheets');
    var seg = el('div', { class: 'seg', role: 'group', 'aria-label': 'Mouth build',
                          'data-cut-sheets': 'head' });
    build.cut_sheets.forEach(function (row) {
      var button = el('button', { type: 'button', 'data-variant': row.variant,
                                  text: row.label + ', ' + row.parts.length + ' pieces' });
      button.addEventListener('click', function () {
        variant = row.variant;
        // The card sits in the See group, so it is replaced in its own parent, not
        // in the page's main column (round 3: the click did nothing).
        var fresh = cutSheetsCard(build);
        box.parentNode.replaceChild(fresh, box);
      });
      seg.appendChild(button);
    });
    var frames = el('button', { type: 'button', disabled: 'disabled',
                                title: 'Planned: frames at the joints', text: 'Frames (later)' });
    seg.appendChild(frames);
    box.appendChild(seg);

    var chosen = build.cut_sheets.filter(function (row) { return row.variant === variant; })[0]
                 || build.cut_sheets[0];
    // One outline per piece, side by side in a grid: four full-size drawings made
    // the card a page long and hid the comparison (T16).
    var grid = el('div', { class: 'build-parts-grid' });
    chosen.parts.forEach(function (part) {
      var all = part.outlines;
      var maxX = Math.max.apply(null, all.map(function (line) {
        return Math.max.apply(null, line.map(function (p) { return p[0]; }));
      }));
      var maxY = Math.max.apply(null, all.map(function (line) {
        return Math.max.apply(null, line.map(function (p) { return p[1]; }));
      }));
      var kids = all.map(function (line) {
        var d = line.map(function (p, i) {
          return (i ? 'L' : 'M') + p[0] + ' ' + (maxY - p[1]);
        }).join(' ') + ' Z';
        return shape('path', { d: d, class: 'build-sheet' });
      });
      var group = el('div', { class: 'build-part', 'data-part': part.name });
      group.appendChild(svg('0 0 ' + (maxX + 2) + ' ' + (maxY + 2), kids,
                            'Cut outline of ' + part.name + ': ' +
                            part.bbox_mm[0] + ' by ' + part.bbox_mm[1] + ' millimetres'));
      group.appendChild(el('p', { class: 'note muted',
        text: part.name + ', ' + part.bbox_mm[0] + ' x ' + part.bbox_mm[1] + ' mm, ' +
              part.mass_kg + ' kg' }));
      grid.appendChild(group);
    });
    box.appendChild(grid);
    box.appendChild(el('p', { class: 'note muted', 'data-cut-sheets': 'note',
      text: chosen.parts.length + ' pieces, ' + chosen.sheet + '.' }));
    return box;
  }

  function downloadsEl(build) {
    // The files this run wrote: the cut files for the sheets and the printed throat.
    // They stay reachable from Build whichever build the top of the page lists.
    var box = el('div', { class: 'build-downloads', 'data-downloads': 'files' }, []);
    var sheets = build.downloads.sheets.filter(function (row) {
      return row.variant === variant;
    })[0] || build.downloads.sheets[0];
    box.appendChild(el('p', { class: 'note muted',
      text: 'Download cut files (' + sheets.files.length + ' DXF, ' + sheets.label + ')' }));
    sheets.files.forEach(function (file) {
      box.appendChild(el('a', { class: 'btn-secondary', href: file.href,
                                download: file.name, text: file.name }));
    });
    box.appendChild(el('p', { class: 'note muted',
      text: 'Throat prints (' + build.downloads.throat.count + ' STL)' }));
    build.downloads.throat.files.forEach(function (file) {
      box.appendChild(el('a', { class: 'btn-secondary', href: file.href,
                                download: file.name, text: file.name }));
    });
    box.appendChild(el('p', { class: 'note muted', text: build.downloads.note }));
    return box;
  }

  function asideCard(build) {
    var box = card('Parts and checks');
    // A part is placed by its section and its ring, so each is its own column: a
    // count alone left a builder guessing which ring went where (HORN-227).
    var table = el('table', { class: 'data' }, [
      el('tr', {}, [el('th', { class: 'num', text: 'Section' }),
                    el('th', { class: 'num', text: 'Ring' }),
                    el('th', { text: 'Part' }),
                    el('th', { class: 'num', text: 'Size' }),
                    el('th', { class: 'num', text: 'Mass' })])]);
    build.parts.forEach(function (row) {
      table.appendChild(el('tr', { 'data-parts': row.name }, [
        el('td', { class: 'num', text: row.section == null ? 'n/a' : String(row.section) }),
        el('td', { class: 'num', text: row.ring == null ? 'n/a' : String(row.ring) }),
        el('td', { text: row.label || row.name }),
        el('td', { class: 'num', text: row.size }), el('td', { class: 'num', text: row.mass })]));
    });
    box.appendChild(table);
    if (build.l_size_note) {
      box.appendChild(el('p', { class: 'note muted', 'data-l-size': 'note',
                                text: build.l_size_note }));
    }
    var checks = el('div', { class: 'build-checks', 'data-checks': 'list' });
    build.checks.forEach(function (row) {
      checks.appendChild(el('div', { class: 'check', 'data-check': row.key }, [
        el('span', { text: row.label }),
        el('span', { class: 'build-check-' + row.tone, text: row.value })]));
    });
    box.appendChild(checks);
    if (!build.downloads) {
      box.appendChild(el('p', { class: 'note muted', 'data-downloads': 'missing',
                                text: build.missing_text || '' }));
      return box;
    }
    box.appendChild(downloadsEl(build));
    return box;
  }

  function notesCard(p) {
    // The two notes the model owns: the corner rule the sheets keep and what is
    // estimated rather than measured.  Both used to be data with no reader.
    var box = el('div', { class: 'build-notes', 'data-portable-notes': 'true' }, []);
    if (p.corners_note) {
      box.appendChild(el('p', { class: 'note muted', 'data-corners-note': 'true',
                                text: p.corners_note }));
    }
    if (p.evidence_note) {
      box.appendChild(el('p', { class: 'note muted', 'data-evidence-note': 'true',
                                text: p.evidence_note }));
    }
    return box;
  }

  // The skeleton horn (HORN-222): the printed throat rings and the plywood tiles,
  // one row per part, with joint B's straps, cauls and end bars.  The model owns
  // every number and every word; this function only places them.
  function skeletonCard(sk, build) {
    var box = card(sk.title || 'The skeleton horn',
                   sk.sections + ' plywood sections from ' +
                   Number(sk.printed_to_m).toFixed(2) + ' m, a frame at every joint');
    box.setAttribute('data-skeleton', 'card');
    if (sk.section_note) {
      box.appendChild(el('p', { class: 'note muted', 'data-skeleton': 'section-note',
                                text: sk.section_note }));
    }
    if (sk.mouth) {
      box.appendChild(el('p', { class: 'note', 'data-skeleton': 'mouth', text:
        'Mouth ' + num(sk.mouth.width_m, 3) + ' x ' + num(sk.mouth.height_m, 3) +
        ' m, ' + num(sk.mouth.area_m2, 3) + ' m2. Mass ' +
        num((sk.mass_kg || {}).total, 1) + ' kg: ' +
        num((sk.mass_kg || {}).plywood, 1) + ' kg plywood, ' +
        num((sk.mass_kg || {}).printed, 1) + ' kg printed.' }));
    }
    // One row per section, and the parts of a section only when it is opened: 80
    // rows at once was a wall of numbers (HORN-222, round 2).  The side drawing
    // sits above them, where the mockup puts it (round 3).
    var side = skeletonSideView(sk);
    if (side) { box.appendChild(side); }
    box.appendChild(skeletonSections(sk));
    var joint = sk.joint_b;
    if (joint) {
      box.appendChild(el('h3', { class: 'k', text: 'Joint B' }));
      box.appendChild(el('p', { class: 'note', 'data-joint-b': 'note', text: joint.note }));
      box.appendChild(el('div', { class: 'build-checks', 'data-joint-b': 'counts' }, [
        el('div', { class: 'check' }, [
          el('span', { text: 'Lap, foam' }),
          el('span', { text: num(joint.lap_mm, 0) + ' mm, ' + joint.foam })]),
        el('div', { class: 'check' }, [
          el('span', { text: 'Ratchet straps, one every ' +
                              num(joint.strap_spacing_m, 2) + ' m' }),
          el('span', { text: String(joint.straps) })]),
        el('div', { class: 'check' }, [
          el('span', { text: 'Curved cauls' }), el('span', { text: String(joint.cauls) })]),
        el('div', { class: 'check' }, [
          el('span', { text: 'End bars' }), el('span', { text: String(joint.end_bars) })]),
        el('div', { class: 'check' }, [
          el('span', { text: 'Screws' }), el('span', { text: String(joint.screws) })])]));
      box.appendChild(dataTable((joint.rows || []).map(function (row) {
        return [num(row.x_m, 3), num(row.peak_pa, 0), num(row.level_db, 1),
                num(row.allowed_gap_mm, 2), row.straps, num(row.load_per_strap_n, 1)];
      }), [{ label: 'Joint at (m)', num: true }, { label: 'Peak (Pa)', num: true },
           { label: 'Level (dB)', num: true }, { label: 'Bare gap (mm)', num: true },
           { label: 'Straps', num: true }, { label: 'Load per strap (N)', num: true }]));
    }
    var checks = el('div', { class: 'build-checks', 'data-skeleton': 'checks' });
    (sk.checks || []).forEach(function (row) {
      checks.appendChild(el('div', { class: 'check', 'data-check': row.key }, [
        el('span', { text: row.label }),
        el('span', { class: 'build-check-' + row.tone, text: row.value })]));
    });
    box.appendChild(checks);
    (sk.notes || []).forEach(function (note) {
      box.appendChild(el('p', { class: 'note muted', 'data-skeleton': 'note', text: note }));
    });
    return box;
  }

  function skeletonSections(sk) {
    var box = el('div', { class: 'skeleton-sections', 'data-skeleton': 'sections' });
    (sk.section_rows || []).forEach(function (sec) {
      var details = el('details', { class: 'skeleton-section', 'data-skeleton': 'section',
                                    'data-section': String(sec.index) });
      details.appendChild(el('summary', {}, [
        el('span', { class: 'skeleton-sec-name', text: sec.label }),
        el('span', { class: 'num', text: sec.pieces + ' pieces' }),
        el('span', { class: 'num', text: num(sec.mass_kg, 2) + ' kg' }),
        el('span', { class: 'num muted', text: sec.joint_m === null ? ''
          : 'joint at ' + num(sec.joint_m, 3) + ' m' })]));
      var table = el('table', { class: 'data skeleton-parts', 'data-skeleton': 'parts' }, [
        el('tr', {}, [el('th', { class: 'num', text: 'Section' }),
                      el('th', { class: 'num', text: 'Ring' }),
                      el('th', { text: 'Part' }),
                      el('th', { class: 'num', text: 'Size (mm)' }),
                      el('th', { class: 'num', text: 'Mass' }),
                      el('th', { class: 'num', text: 'First mode' })])]);
      (sk.parts || []).filter(function (row) {
        return row.section === sec.index;
      }).forEach(function (row) {
        var size = (row.size_mm || []).map(function (v) { return String(v); }).join(' x ');
        var mode = row.first_mode_hz === null || row.first_mode_hz === undefined
          ? (row.kind === 'print' ? 'printed' : '')
          : num(row.first_mode_hz, 0) + ' Hz';
        table.appendChild(el('tr', { 'data-skeleton': 'part', 'data-part': row.name }, [
          el('td', { class: 'num', text: String(row.section) }),
          el('td', { class: 'num', text: String(row.ring) }),
          el('td', { text: row.label || row.name }),
          el('td', { class: 'num', text: size }),
          el('td', { class: 'num', text: num(row.mass_kg, 2) + ' kg' }),
          el('td', { class: 'num', text: mode })]));
      });
      details.appendChild(table);
      box.appendChild(details);
    });
    return box;
  }

  // The skeleton horn's own cut sheets: one tab per kind of part, each tab its own
  // drawings, and the open tab says which one it is (HORN-222, round 2).
  var sheetKey = null;

  function skeletonSheetsCard(sk) {
    var sheets = sk.cut_sheets || [];
    if (!sheets.length) { return null; }
    var chosen = sheets.filter(function (row) { return row.key === sheetKey; })[0]
                 || sheets[0];
    var box = card('Cut sheets', sheets.length + ' sheets, all drawn from the parts');
    box.setAttribute('data-sheets', 'card');
    var seg = el('div', { class: 'seg', role: 'group', 'aria-label': 'Cut sheets' });
    sheets.forEach(function (sheet) {
      var button = el('button', { type: 'button', 'data-sheet-tab': sheet.key,
                                  'aria-pressed': sheet.key === chosen.key ? 'true' : 'false',
                                  text: sheet.label + ', ' + sheet.parts.length + ' pieces' });
      button.addEventListener('click', function () {
        sheetKey = sheet.key;
        // The card is one child of the See group, so it is re-rendered in its own
        // parent: replacing it in the page's main column threw and did nothing.
        var fresh = skeletonSheetsCard(sk);
        box.parentNode.replaceChild(fresh, box);
      });
      seg.appendChild(button);
    });
    box.appendChild(seg);
    var grid = el('div', { class: 'build-parts-grid', 'data-sheet': chosen.key });
    chosen.parts.forEach(function (part) {
      var size = part.bbox_mm || [0, 0];
      var lines = (part.outlines || []).map(function (line) {
        var d = line.map(function (p, i) {
          return (i ? 'L' : 'M') + p[0] + ' ' + (size[1] - p[1]);
        }).join(' ') + ' Z';
        return shape('path', { d: d, class: 'build-sheet' });
      });
      var group = el('div', { class: 'build-part', 'data-part': part.name }, []);
      group.appendChild(svg('0 0 ' + (size[0] + 2) + ' ' + (size[1] + 2), lines,
                            'Cut outline of ' + part.name + ': ' + size[0] +
                            ' by ' + size[1] + ' millimetres'));
      group.appendChild(el('p', { class: 'note muted',
        text: part.name + ', ' + size[0] + ' x ' + size[1] + ' mm, ' +
              num(part.mass_kg, 2) + ' kg' }));
      grid.appendChild(group);
    });
    box.appendChild(grid);
    box.appendChild(el('p', { class: 'note muted', 'data-sheet': 'note',
      text: chosen.note + '. ' + chosen.parts.length + ' pieces on this sheet.' }));
    return box;
  }

  var CORNER_MAX_WIDTH = 900;       // the drawing's cap, so the labels stay small
  var CORNER_PX_PER_MM = 1.4;       // the mockup's scale: 1 mm = 1.4 px

  function cornerDrawing(parts) {
    var rows = [];
    (parts || []).forEach(function (part) {
      for (var i = 1; i <= part.count; i += 1) { rows.push({ part: part, index: i }); }
    });
    var gap = 30;
    var total_mm = rows.reduce(function (sum, row) {
      return sum + Math.max(1, row.part.size_mm[0]);
    }, 0);
    // One scale for every piece, and never wider than the cap: a wider window must
    // not grow the labels with it (mockup 10).
    var scale = Math.min(CORNER_PX_PER_MM,
                         (CORNER_MAX_WIDTH - gap * Math.max(0, rows.length - 1)) /
                         Math.max(1, total_mm));
    var box = el('div', { class: 'corner-parts' });
    rows.forEach(function (row) {
      var part = row.part;
      var w = Math.max(2, part.size_mm[0] * scale);
      var h = Math.max(2, part.size_mm[1] * scale);
      var name = part.name + (part.count > 1 ? ' ' + row.index : '');
      var kids = [
        shape('rect', { x: 1, y: 1, width: w, height: h, rx: 2, class: 'corner-part' }),
        shape('line', { x1: 1, y1: h + 12, x2: w + 1, y2: h + 12,
                        class: 'corner-measure' })
      ];
      kids.push(textAt(w / 2 + 1, h + 26, num(part.size_mm[0], 0) + ' mm',
                       'build-label', 'middle'));
      var node = svg('0 0 ' + (w + 2) + ' ' + (h + 34), kids,
                     name + ': ' + part.size_mm.join(' by ') + ' millimetres');
      node.setAttribute('width', String(Math.ceil(w + 2)));
      node.setAttribute('height', String(Math.ceil(h + 34)));
      var group = el('div', { class: 'corner-part-box', 'data-corner-part': part.name });
      group.appendChild(node);
      group.appendChild(el('p', { class: 'note muted',
        text: name + ', ' + part.size_mm.join(' x ') + ' mm' }));
      box.appendChild(group);
    });
    box.appendChild(el('p', { class: 'note muted', 'data-corner-scale': 'true',
      text: 'Drawn to one scale, 1 mm = ' + scale.toFixed(1) +
            ' px, so the sizes can be compared. Every piece fits the 256 mm printer ' +
            'bed.' }));
    return box;
  }

  function testCornerCard(corner) {
    var box = card(corner.title || 'Test corner: print this first',
                   'check the joint before the horn is made');
    box.setAttribute('data-test-corner', 'card');
    if (corner.purpose) {
      box.appendChild(el('p', { class: 'note', 'data-test-corner': 'purpose',
                                text: corner.purpose }));
    }
    if (corner.badge) {
      box.appendChild(el('span', { class: 'badge', 'data-test-corner': 'badge',
                                   text: corner.badge }));
    }
    var steps = el('ol', { class: 'corner-steps', 'data-test-corner': 'steps' });
    (corner.steps || []).forEach(function (step) {
      steps.appendChild(el('li', { text: step }));
    });
    box.appendChild(steps);
    box.appendChild(cornerDrawing(corner.parts));
    function line(label, value) {
      return el('div', { class: 'check' }, [el('span', { text: label }),
                                            el('span', { text: value })]);
    }
    // One latch number, and it is the one the steps print (round 3).
    box.appendChild(el('div', { class: 'build-checks', 'data-test-corner': 'numbers' }, [
      line('Cord', num(corner.cord_mm, 0) + ' mm EPDM'),
      line('Groove, depth by width', num(corner.groove_depth_mm, 2) + ' x ' +
                                      num(corner.groove_width_mm, 2) + ' mm'),
      line('Latch pull', corner.latch_text || num(corner.load_per_latch_n, 1) + ' N'),
      line('Gap the cord closes', num(corner.gap_mm, 2) + ' mm'),
      line('Cord squeeze', num(corner.squeeze_mm, 2) + ' mm'),
      line('Travel left', num(corner.spare_mm, 2) + ' mm')]));
    box.appendChild(dataTable((corner.parts || []).map(function (row) {
      return [row.name, row.count, (row.size_mm || []).join(' x ') + ' mm',
              row.fits ? 'fits the printer' : 'too big for the printer'];
    }), [{ label: 'Part' }, { label: 'How many', num: true }, { label: 'Size', num: true },
         { label: 'Printer' }]));
    (corner.notes || []).forEach(function (note) {
      box.appendChild(el('p', { class: 'note muted', 'data-test-corner': 'note',
                                text: note }));
    });
    if (corner.csv && corner.csv.href) {
      box.appendChild(el('p', { class: 'note muted', 'data-test-corner': 'csv', text:
        'The parts list, with sizes and the printer answer, is in this run.' }));
      box.appendChild(el('a', { class: 'btn-secondary', href: corner.csv.href,
                                download: corner.csv.name, text: corner.csv.label }));
    }
    if (corner.stl_note) {
      box.appendChild(el('p', { class: 'note', 'data-test-corner': 'stl',
                                text: corner.stl_note }));
    }
    return box;
  }

  function render(pane, view) {
    if (!pane) { return; }
    while (pane.firstChild) { pane.removeChild(pane.firstChild); }
    var p = ((view || {}).tables || {}).portable;
    if (!p || !p.build) {
      pane.appendChild(empty());
      return;
    }
    var main = el('div', { class: 'build-main', 'data-portable': 'section' });
    // The design the whole app shows, in the model's words (ADR-0019): these
    // parts are the straight horn's, and a folded design says so here.
    var design = (view || {}).design || {};
    if (design.build_note) {
      main.appendChild(el('p', { class: 'note muted build-design',
                                 'data-design': design.kind || '',
                                 text: design.build_note }));
    }
    if (p.build.older_run) {
      var note = el('div', { class: 'card notice', 'data-older-run': 'note' }, []);
      note.appendChild(el('p', { class: 'note', text: p.build.older_run }));
      if (p.build.missing_text) {
        note.appendChild(el('p', { class: 'note muted', text: p.build.missing_text }));
      }
      main.appendChild(note);
    }
    // The 05b content keeps its order and its words, grouped under the three
    // headings the owner named: Choose, then See, then Make (T16).
    function group(title, cards) {
      var kids = cards.filter(Boolean);
      if (!kids.length) { return null; }
      return el('section', { class: 'build-group' }, [
        el('h2', { class: 'build-heading', text: title })].concat(kids));
    }
    // The skeleton horn is the build (HORN-222): it comes first, directly under the
    // top line, and the portable L rows and L cut sheets leave the view entirely.
    var sk = ((view || {}).tables || {}).skeleton;
    if (sk) { main.appendChild(skeletonCard(sk, p.build)); }
    var choose = group('Choose', [mouthDecisionCard(view), mouthCheckCard(p)]);
    var see = group('See', [sk ? null : (p.build.side ? sideCard(p.build) : null),
                            sk ? skeletonSheetsCard(sk)
                               : (p.build.cut_sheets ? cutSheetsCard(p.build) : null)]);
    // The corner is a Make card: it sits with the parts the builder cuts, not at
    // the bottom of the page (mockup 10, round 3).
    var corner = ((view || {}).tables || {}).test_corner;
    var make = group('Make', [sk ? null : asideCard(p.build),
                              sk ? null : notesCard(p),
                              corner ? testCornerCard(corner) : null]);
    if (choose) { main.appendChild(choose); }
    if (see) { main.appendChild(see); }
    if (make) { main.appendChild(make); }
    pane.appendChild(el('div', { class: 'build-layout' }, [main]));
  }

  window.HornflowBuild = { render: render };
  if (window.HornflowTabs) {
    window.HornflowTabs.register('build', 'Build', function () {
      render(document.getElementById('pane-build'), window.HornflowView || {});
    });
  }
}());
