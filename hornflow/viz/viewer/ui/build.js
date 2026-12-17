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
  // label the model gave it, sparse 1-D ground samples, and one button.
  // The page ranks nothing; the owner reads and picks.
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
    if (d.three_d_record && d.three_d_record.text) {
      // The separately dispatched JBL example, with its commit and date.
      notes.appendChild(el('p', { class: 'note muted', 'data-mouth-3d': 'record',
                                  text: d.three_d_record.text }));
    }
    box.appendChild(notes);

    if (window.HornflowCharts && d.chart) {
      var chart = el('div', { class: 'chart-box', 'role': 'group',
                              'aria-label': 'Mouth curves' });
      box.appendChild(chart);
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
    var box = card('Historical 3-D mouth example');
    box.appendChild(el('p', { class: 'note muted', text:
      'A past JBL example, not a result for the current design. Run ' +
      m.run + ', commit ' + m.commit + '.' }));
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

  // The test lap: two tile ends, a stiff bar, a foam strip, a caul and a strap, with
  // the pull one strap should reach and the foam it should close (HORN-245).
  function testLapCard(lap) {
    var box = card(lap.title || 'Test lap: build this first',
                   'check the lap before the horn is made');
    box.setAttribute('data-test-lap', 'card');
    if (lap.purpose) {
      box.appendChild(el('p', { class: 'note', 'data-test-lap': 'purpose',
                                text: lap.purpose }));
    }
    if (lap.badge) {
      box.appendChild(el('span', { class: 'badge', 'data-test-lap': 'badge',
                                   text: lap.badge }));
    }
    var steps = el('ol', { class: 'corner-steps', 'data-test-lap': 'steps' });
    (lap.steps || []).forEach(function (step) {
      steps.appendChild(el('li', { text: step }));
    });
    box.appendChild(steps);
    box.appendChild(cornerDrawing(lap.parts));
    function line(label, value) {
      return el('div', { class: 'check' }, [el('span', { text: label }),
                                            el('span', { text: value })]);
    }
    // One strap pull, and it is the one the steps print.
    box.appendChild(el('div', { class: 'build-checks', 'data-test-lap': 'numbers' }, [
      line('Lap', num(lap.lap_mm, 0) + ' mm, over foam'),
      line('Bore step', num(lap.step_mm, 1) + ' mm'),
      line('Strap pull', lap.strap_text || num(lap.strap_n, 0) + ' N'),
      line('Foam, from', num(lap.foam_mm, 2) + ' mm'),
      line('Foam closes to', num(lap.squeezed_min_mm, 2) + ' to ' +
                                num(lap.squeezed_max_mm, 2) + ' mm')]));
    box.appendChild(dataTable((lap.parts || []).map(function (row) {
      return [row.name, row.count, (row.size_mm || []).join(' x ') + ' mm',
              row.made, row.material];
    }), [{ label: 'Part' }, { label: 'How many', num: true }, { label: 'Size', num: true },
         { label: 'Made' }, { label: 'Material' }]));
    (lap.notes || []).forEach(function (note) {
      box.appendChild(el('p', { class: 'note muted', 'data-test-lap': 'note', text: note }));
    });
    if (lap.csv && lap.csv.href) {
      box.appendChild(el('p', { class: 'note muted', 'data-test-lap': 'csv', text:
        'The parts list, with sizes and how each part is made, is in this run.' }));
      box.appendChild(el('a', { class: 'btn-secondary', href: lap.csv.href,
                                download: lap.csv.name, text: lap.csv.label }));
    }
    if (lap.stl_note) {
      box.appendChild(el('p', { class: 'note', 'data-test-lap': 'stl',
                                text: lap.stl_note }));
    }
    return box;
  }

  // Drawing 13: the whole horn from the side, to scale, with the laps drawn larger
  // than they are so a reader can see them (owner's rulings of 2026-12-11 and
  // 2026-12-12).  One scale for both axes, so the drawing is the horn's own shape: a
  // joint carries one strap across the duct and its two cauls outside the walls, the
  // mouth carries the one strap that only holds the corners, and every section prints
  // its own label with the weight of its heaviest tile.
  var SIDE_SCALE = 500;         // px per metre, the same on both axes
  var SIDE_LEFT = 60;           // px where the duct starts, after the driver
  var SIDE_TOP = 46;            // px above the duct's highest point, for its label
  var LAP_PX = 34;              // a 40 mm lap, drawn larger than it is
  var STRAP_PX = 12;            // a strap, one line across the duct
  var CAUL_PX = 34;             // a caul, a bar outside a wall, as long as the lap
  var CAUL_H = 7;
  var CAUL_GAP = 3;

  // One scale for both axes: `at` maps a station and a half height to the drawing,
  // `mid` is the centre line and `bottom` the lowest wall.
  function sideScale(side) {
    var half = Math.max(1, Math.max.apply(null, (side.outline || []).map(function (point) {
      return Math.abs(point[1]);
    })));
    var s = SIDE_SCALE / 1000;
    var mid = SIDE_TOP + half * s;
    return {
      s: s,
      mid: mid,
      bottom: mid + half * s,
      at: function (x_mm, half_mm) { return [SIDE_LEFT + x_mm * s, mid - half_mm * s]; }
    };
  }

  // A strap and its two cauls at one joint, the mouth's own having no caul.
  function jointMarks(lap, scale, wallAt, label) {
    var kids = [];
    var at = scale.at;
    var x = at(lap.joint_mm, 0)[0];
    var half = wallAt(lap.joint_mm);
    var top = at(lap.joint_mm, half)[1];
    var low = at(lap.joint_mm, -half)[1];
    // The strap is one line across the horn, not a bar on each wall.
    kids.push(shape('rect', { x: (x - STRAP_PX / 2).toFixed(1), y: top.toFixed(1),
                              width: String(STRAP_PX), height: (low - top).toFixed(1),
                              rx: '2', class: 'build-strap', 'data-strap': label,
                              'data-joint': label,
                              'data-joint-m': (lap.joint_mm / 1000).toFixed(3) }));
    if (lap.seal) {
      // Each caul is a bar outside a wall, one per wall, beside the strap.
      kids.push(shape('rect', { x: (x - STRAP_PX / 2 - CAUL_PX).toFixed(1),
                                y: (top - CAUL_GAP - CAUL_H).toFixed(1),
                                width: String(CAUL_PX), height: String(CAUL_H),
                                rx: '2', class: 'build-caul', 'data-caul': label }));
      kids.push(shape('rect', { x: (x + STRAP_PX / 2).toFixed(1),
                                y: (low + CAUL_GAP).toFixed(1),
                                width: String(CAUL_PX), height: String(CAUL_H),
                                rx: '2', class: 'build-caul', 'data-caul': label }));
    }
    var text = textAt(x, (top - 27).toFixed(1), label, 'build-draw-label', 'middle');
    text.setAttribute('data-joint-label', label);
    kids.push(text);
    return kids;
  }

  // The duct's half height at a station: the outline samples every 37 mm and a joint
  // lands between two of them, so interpolate rather than snap to a sample.
  function sideWall(side) {
    var top = (side.outline || []).filter(function (point) { return point[1] >= 0; })
      .map(function (point) { return [point[0], Math.abs(point[1])]; });
    if (!top.length) { return function () { return 1; }; }
    return function (x_mm) {
      var before = top[0];
      var after = top[top.length - 1];
      top.forEach(function (point) {
        if (point[0] <= x_mm && point[0] >= before[0]) { before = point; }
        if (point[0] >= x_mm && point[0] <= after[0]) { after = point; }
      });
      if (after[0] === before[0]) { return before[1]; }
      var t = (x_mm - before[0]) / (after[0] - before[0]);
      return before[1] + t * (after[1] - before[1]);
    };
  }

  // The labels the drawing prints inside one section: its name and the weight of
  // its heaviest tile.  The ribs are named once for the sections that carry them
  // (ribNotes), not once per section (drawing 13).
  function sectionLabels(row, x, mid) {
    var kids = [];
    var name = row.index === 0 ? 'printed' : (row.label === 'Printed throat' ? 'print'
      : 'S' + row.index);
    var one = textAt(x, mid - 10, name, 'build-draw-label', 'middle');
    one.setAttribute('data-section-label', String(row.index === null ? 'bars' : row.index));
    kids.push(one);
    if (row.heaviest_tile_kg !== null && row.heaviest_tile_kg !== undefined) {
      kids.push(textAt(x, mid + 12, num(row.heaviest_tile_kg, 1) + ' kg max',
                       'build-draw-label muted', 'middle'));
    } else if (row.index === 0) {
      kids.push(textAt(x, mid + 12, 'PETG', 'build-draw-label muted', 'middle'));
    }
    return kids;
  }

  // The ribs named once over the sections that carry them, never once per
  // section: the same words under both S4 and S5 ran into each other where the
  // two sections are narrower than the note, so neighbours share one note drawn
  // over their span (drawing 13).
  function ribNotes(side, rows, at, y) {
    var groups = [];
    (side.sections || []).forEach(function (section) {
      if (!(rows[section.index] || {}).ribs) { return; }
      var last = groups[groups.length - 1];
      if (last && last.to === section.index - 1) {
        last.to = section.index;
        last.to_mm = section.to_mm;
      } else {
        groups.push({ from: section.index, to: section.index,
                      from_mm: section.from_mm, to_mm: section.to_mm });
      }
    });
    return groups.map(function (group) {
      var note = textAt(at((group.from_mm + group.to_mm) / 2, 0)[0], y,
                        'ribs, each side', 'build-draw-label muted', 'middle');
      note.setAttribute('data-rib-note', group.from === group.to
                        ? String(group.from) : group.from + '-' + group.to);
      return note;
    });
  }

  // The legend under the drawing: the six counts the model gives, each with its
  // colour swatch, so a reader can find them on the drawing (drawing 13).
  function drawingLegend(sk) {
    var counts = sk.counts || {};
    var rows = [
      { key: 'strap', cls: 'build-swatch-strap',
        text: 'strap, one per joint and one at the mouth: ' + (counts.straps || 0) },
      { key: 'caul', cls: 'build-swatch-caul',
        text: 'caul, one per wall at each joint: ' + sk.joints_m.length + ' x 4 = ' +
              (counts.cauls || 0) },
      { key: 'foam', cls: 'build-swatch-foam',
        text: 'foam strip in every overlap, plus along the 4 corners of every section' },
      { key: 'stiff', cls: 'build-swatch-stiff',
        text: 'stiff bar glued on the mouth-side end of each tile: ' +
              (counts.stiff_bars || 0) },
      { key: 'tiles', cls: 'build-swatch-tile',
        text: 'tiles: ' + (counts.tiles || 0) + ', 9 mm birch plywood' +
              ((sk.heaviest || {}).mass_kg
                ? ', heaviest ' + num(sk.heaviest.mass_kg, 1) + ' kg' : '') },
      { key: 'ribs', cls: 'build-swatch-rib',
        text: 'ribs: ' + (counts.ribs || 0) + ', only on the S4 and S5 side walls' }];
    var box = el('ul', { class: 'build-legend', 'data-legend': 'counts' });
    rows.forEach(function (row) {
      box.appendChild(el('li', { 'data-legend-row': row.key }, [
        el('span', { class: 'build-swatch ' + row.cls }),
        el('span', { text: row.text })]));
    });
    return box;
  }

  function playingCard(sk) {
    var side = sk.side;
    if (!side) { return null; }
    var box = card('Playing: on the ground, ' + (side.length_mm / 1000).toFixed(2) + ' m',
                   'side view, to scale; printed throat to ' +
                   (side.printed_to_mm / 1000).toFixed(2) + ' m, then ' + sk.sections +
                   ' plywood sections that lap 40 mm over one another');
    box.setAttribute('data-playing', 'card');
    var scale = sideScale(side);
    var px = scale.at;
    var wallAt = sideWall(side);
    var kids = [];
    var labels = [];   // the sections' own labels, drawn over the laps
    // The driver, a plain box on the throat's axis, as drawing 13 puts it.
    var throat = (side.sections || [])[0] || { outline: [] };
    var throatHalf = throat.outline.length
      ? Math.max.apply(null, throat.outline.map(function (p) { return Math.abs(p[1]); }))
      : 100;
    var driverTop = px(0, throatHalf)[1];
    var driverLow = px(0, -throatHalf)[1];
    kids.push(shape('rect', { x: '6', y: (driverTop - 18).toFixed(1), width: '34',
                              height: (driverLow - driverTop + 36).toFixed(1), rx: '3',
                              class: 'build-driver', 'data-driver': 'true' }));
    kids.push(textAt(23, (driverTop - 24).toFixed(1), 'driver', 'build-draw-label', 'middle'));
    var rows = {};
    (sk.section_rows || []).forEach(function (row) { rows[row.index] = row; });
    (side.sections || []).forEach(function (section) {
      var points = (section.outline || []).map(function (point) {
        return px(point[0], point[1]);
      });
      var d = points.map(function (point, index) {
        return (index ? 'L' : 'M') + point[0].toFixed(1) + ' ' + point[1].toFixed(1);
      }).join(' ') + ' Z';
      var group = shape('g', { class: 'build-sec ' + (section.index === 0
                                    ? 'build-sec-throat' : 'build-sec-' + section.index),
                               'data-section': String(section.index) });
      group.appendChild(shape('path', { d: d }));
      kids.push(group);
      var mid = px((section.from_mm + section.to_mm) / 2, 0)[0];
      sectionLabels(rows[section.index] || { index: section.index },
                    mid, scale.mid).forEach(function (kid) { labels.push(kid); });
    });
    ribNotes(side, rows, px, scale.mid + 32).forEach(function (kid) { labels.push(kid); });
    // Every joint: the bigger section's tile lapping over the one before, the foam
    // strip in the overlap, its strap above and below, its two cauls and its label;
    // the mouth's strap holds the corners and has no caul (drawing 13).
    (side.laps || []).forEach(function (lap) {
      if (lap.seal) {
        var x = px(lap.joint_mm, 0)[0];
        var half = wallAt(lap.joint_mm);
        var top = px(lap.joint_mm, half)[1];
        var low = px(lap.joint_mm, -half)[1];
        var next = 'build-sec-' + (Number(String(lap.label).replace('J', '')) || 1);
        kids.push(shape('rect', { x: (x - LAP_PX).toFixed(1), y: (top - 2).toFixed(1),
                                  width: String(LAP_PX + 1),
                                  height: (low - top + 4).toFixed(1), rx: '2',
                                  class: 'build-lap ' + next, 'data-lap': lap.label }));
        kids.push(shape('rect', { x: (x - 5).toFixed(1), y: (top - 2).toFixed(1),
                                  width: '3', height: (low - top + 4).toFixed(1),
                                  class: 'build-foam', 'data-foam': lap.label }));
      }
      jointMarks(lap, scale, wallAt, lap.label).forEach(function (kid) { kids.push(kid); });
    });
    labels.forEach(function (kid) { kids.push(kid); });
    var axis = scale.bottom + 24;
    kids.push(shape('line', { x1: String(SIDE_LEFT), y1: axis.toFixed(1),
                              x2: (SIDE_LEFT + side.length_mm * scale.s).toFixed(1),
                              y2: axis.toFixed(1), class: 'build-axis' }));
    [[0, '0.0 m'], [0.5, '0.5 m'], [1.0, '1.0 m'], [1.5, '1.5 m']].forEach(function (tick) {
      if (tick[0] * 1000 > side.length_mm) { return; }
      var x = SIDE_LEFT + tick[0] * 1000 * scale.s;
      kids.push(shape('line', { x1: x.toFixed(1), y1: (axis - 6).toFixed(1),
                                x2: x.toFixed(1), y2: (axis + 6).toFixed(1),
                                class: 'build-axis' }));
      kids.push(textAt(x, axis + 20, tick[1], 'build-draw-label muted', 'middle'));
    });
    var mouthX = SIDE_LEFT + side.length_mm * scale.s;
    var mouth = textAt(mouthX + 8, scale.mid - 8, 'mouth', 'build-draw-label', 'start');
    mouth.setAttribute('data-mouth-label', 'true');
    kids.push(mouth);
    kids.push(textAt(mouthX + 8, scale.mid + 10,
                     (side.mouth.width_mm / 1000).toFixed(2) + ' x ' +
                     (side.mouth.height_mm / 1000).toFixed(2) + ' m',
                     'build-draw-label muted', 'start'));
    var draw = el('div', { class: 'build-playing' });
    draw.appendChild(svg('0 0 ' + Math.round(mouthX + 140) + ' ' + Math.round(axis + 26),
      kids, 'Side view of the skeleton horn, drawn to one scale on both axes: the driver, ' +
      'the printed throat to ' + (side.printed_to_mm / 1000).toFixed(2) + ' m, then ' +
      sk.sections + ' plywood sections that lap 40 mm over one another to the ' +
      (side.mouth.width_mm / 1000).toFixed(2) + ' x ' +
      (side.mouth.height_mm / 1000).toFixed(2) + ' m mouth, a strap across the horn and ' +
      'two cauls outside the walls at every joint, and one strap at the mouth'));
    box.appendChild(draw);
    box.appendChild(el('p', { class: 'note muted', 'data-playing': 'note', text:
      'Laps and the ' + num((side.step_mm || 0), 1) + ' mm steps are drawn larger than ' +
      'real so you can see them. J1 laps S1 over a printed collar on the throat. At ' +
      'the mouth the strap only holds the corners: no seal is needed there.' }));
    box.appendChild(drawingLegend(sk));
    return box;
  }
  // The cut list's own nest, one board per group, every piece at its place (05c).
  function boardsCard(sk) {
    var boards = sk.boards || [];
    if (!boards.length) { return null; }
    var pieces = boards.reduce(function (sum, board) { return sum + board.parts.length; }, 0);
    var box = card('Cut boards', pieces + ' pieces on ' + boards.length + ' board' +
                   (boards.length === 1 ? '' : 's') + ', birch plywood');
    box.setAttribute('data-boards', 'card');
    var kids = [];
    boards.forEach(function (board, index) {
      var width = board.board_mm[0];
      var height = board.board_mm[1];
      var scale = Math.min(215 / width, 107 / Math.max(1, height));
      var x0 = 6 + index * 228;
      kids.push(shape('rect', { x: String(x0), y: '10', width: (width * scale).toFixed(1),
                                height: (height * scale).toFixed(1), class: 'build-board' }));
      (board.parts || []).forEach(function (part) {
        var tone = part.section === null || part.section === undefined
          ? 'build-board-' + part.kind
          : (part.section === 0 ? 'build-board-throat' : 'build-board-sec-' + part.section);
        kids.push(shape('rect', {
          x: (x0 + part.x_mm * scale).toFixed(1),
          y: (10 + part.y_mm * scale).toFixed(1),
          width: Math.max(2, part.w_mm * scale).toFixed(1),
          height: Math.max(2, part.h_mm * scale).toFixed(1),
          class: 'build-board-part ' + tone,
          'data-board-part': part.name }));
      });
      var note = shape('text', { x: String(x0), y: String(10 + height * scale + 16),
                                 class: 'build-tick' });
      note.appendChild(document.createTextNode(board.note));
      kids.push(note);
    });
    box.appendChild(svg('0 0 690 140', kids,
      'The boards the parts are nested on, each piece at its place on its board'));
    box.appendChild(el('p', { class: 'note muted', 'data-boards': 'note', text:
      'Every piece at its place on its board, from the run\'s own nest; one DXF layer ' +
      'per board.' }));
    return box;
  }

  // The section's row label in the width the mockup gives the table: S1, not
  // "Section 1", and "Throat"/"Mouth" for the two ends.
  function shortLabel(row) {
    if (row.group) { return row.label; }
    if (row.index === 0) { return 'Throat'; }
    return 'S' + row.index;
  }

  // The key a row's cells carry, so a test can hold each row to the block.
  function rowKey(row) { return row.group ? 'bars' : String(row.index); }

  // One row per section: what it holds, what it weighs, the mode of its worst tile.
  function sectionsCard(sk) {
    var rows = sk.section_rows || [];
    if (!rows.length) { return null; }
    var box = card('Sections', "the run's own count");
    box.setAttribute('data-sections', 'card');
    var table = el('table', { class: 'data', 'data-sections': 'table' }, [
      el('tr', {}, [el('th', { text: 'Part' }), el('th', { class: 'num', text: 'Tiles' }),
                    el('th', { class: 'num', text: 'Mass' }),
                    el('th', { class: 'num', text: 'Mode', title: 'lowest tile mode' })])]);
    // One row per section, then the stiff bars as one group row: no frames, and
    // every cell is short enough for its column at 1280 (HORN-245).
    rows.forEach(function (row) {
      var key = rowKey(row);
      var mode = row.group ? { text: '15 mm', tone: 'muted' }
        : (row.lowest_mode_hz === null || row.lowest_mode_hz === undefined
            ? { text: row.index === 0 ? 'printed' : 'n/a', tone: 'muted' }
            : { text: num(row.lowest_mode_hz, 0) + ' Hz', tone: 'ok' });
      var count = row.group ? String(row.pieces)
        : (row.index === 0 ? String(row.pieces) : String(row.tiles || row.pieces));
      table.appendChild(el('tr', { 'data-section-row': key,
                                  'data-group': row.group ? 'true' : 'false' }, [
        el('td', { class: 'section-name section-name-' + key, text: shortLabel(row) }),
        el('td', { class: 'num', 'data-section-tiles': key, text: count }),
        el('td', { class: 'num', 'data-section-mass': key,
                   text: num(row.mass_kg, 1) + ' kg' }),
        el('td', { class: 'num ' + mode.tone, 'data-section-mode': key,
                   text: mode.text })]));
    });
    box.appendChild(table);
    box.appendChild(el('div', { class: 'section-stepper', 'data-stepper': 'sections' }, [
      el('span', { text: 'Sections' }),
      el('span', { class: 'stepper-buttons' }, [
        (function () {
          var b = el('button', { class: 'btn stepper', type: 'button', text: '\u2212',
                                 'data-step': 'down',
                                 title: 'The count is the run\'s own cut list' });
          b.disabled = true;
          return b;
        }()),
        el('b', { class: 'warn stepper-value', 'data-sections-count': 'true',
                  text: String(sk.sections) }),
        (function () {
          var b = el('button', { class: 'btn stepper', type: 'button', text: '+',
                                 'data-step': 'up',
                                 title: 'The count is the run\'s own cut list' });
          b.disabled = true;
          return b;
        }())])]));
    return box;
  }

  function asideRow(label, value) {
    return el('div', { class: 'row' }, [el('span', { text: label }),
                                        el('span', { class: 'v', text: value })]);
  }
  // The right column, the mockup's own aside: masses, the two extremes, the printer,
  // the checks, then the four buttons.
  function partsAndChecks(sk, downloads) {
    var box = el('aside', { class: 'build-aside', 'data-aside': 'parts and checks' }, []);
    var mass = sk.mass_kg || {};
    box.appendChild(el('h2', { class: 'aside-title', text: 'Parts and checks' }));
    var rows = el('div', { class: 'aside-rows', 'data-parts': 'summary' }, [
      asideRow('Plywood, tiles and bars', num(mass.plywood, 1) + ' kg'),
      asideRow('Printed parts, PETG', num(mass.printed, 1) + ' kg')]);
    if (sk.heaviest && sk.heaviest.name) {
      rows.appendChild(asideRow('Heaviest piece',
                                num(sk.heaviest.mass_kg, 1) + ' kg (' +
                                (sk.heaviest.label || sk.heaviest.name) + ')'));
    }
    if (sk.longest && sk.longest.name) {
      rows.appendChild(asideRow('Longest piece',
                                (Number(sk.longest.size_mm) / 1000).toFixed(2) + ' m (' +
                                (sk.longest.label || sk.longest.name) + ')'));
    }
    if (sk.printer) {
      var select = el('select', { 'data-printer': 'select', 'aria-label': 'Printer' },
                      [el('option', { text: sk.printer.label })]);
      rows.appendChild(el('div', { class: 'row' },
                          [el('span', { text: 'Printer' }), el('span', {}, [select])]));
    }
    box.appendChild(rows);
    box.appendChild(el('h3', { class: 'k', text: 'Checks' }));
    var checks = el('div', { class: 'build-checks', 'data-checks': 'list' });
    (sk.checks || []).forEach(function (row) {
      checks.appendChild(el('div', { class: 'check', 'data-check': row.key }, [
        el('span', { text: row.label }),
        el('span', { class: 'build-check-' + row.tone, text: row.value })]));
    });
    box.appendChild(checks);
    var actions = el('div', { class: 'aside-actions', 'data-actions': 'build' });
    actions.appendChild(el('div', { class: 'aside-pair' }, [
      (function () {
        var b = el('button', { class: 'btn', type: 'button', text: 'Open in 3-D',
                               'data-open': 'viewer' });
        b.addEventListener('click', function () {
          if (window.HornflowTabs) { window.HornflowTabs.activate('viewer'); }
        });
        return b;
      }()),
      (function () {
        var b = el('button', { class: 'btn', type: 'button', text: 'Joint detail',
                               'data-open': 'joint' });
        b.addEventListener('click', function () {
          if (window.HornflowTabs && window.HornflowTabs.names &&
              window.HornflowTabs.names().indexOf('joint') >= 0) {
            window.HornflowTabs.activate('joint');
          }
        });
        return b;
      }())]));
    // The run's own files, the ones the block names: one DXF per board, the CSV of
    // every part, and one STL per printed piece (HORN-243).
    var files = (downloads || {}).skeleton;
    if (files) {
      actions.appendChild(el('a', { class: 'btn-primary', 'data-download': 'cut',
        href: files.csv.href, download: files.csv.name,
        text: 'Download cut files (' + files.boards + ' DXF + CSV)' }));
      actions.appendChild(el('a', { class: 'btn-secondary', 'data-download': 'prints',
        href: files.stl[0] ? files.stl[0].href : files.csv.href,
        download: 'printed-stl.txt',
        text: 'Throat prints (' + files.printed + ' STL)' }));
      // The file names sit behind a toggle: the counts and the two downloads are
      // what a reader needs first (HORN-248).
      var list = el('details', { class: 'aside-files', 'data-download': 'files' },
                    [el('summary', { text: 'Show files (' +
                      (files.dxf.length + files.stl.length + 1) + ')' })]);
      list.appendChild(el('p', { class: 'note muted', text:
        files.dxf.length + ' DXF, ' + files.stl.length + ' STL and the CSV, ' +
        'written by this run.' }));
      var names = el('div', { class: 'aside-file-list' });
      files.dxf.concat(files.stl).forEach(function (file) {
        names.appendChild(el('a', { class: 'aside-file', href: file.href,
                                    download: file.name, text: file.name }));
      });
      list.appendChild(names);
      actions.appendChild(list);
    }
    box.appendChild(actions);
    return box;
  }

  // The parts list by section and ring: one row per part, a section opened at a time
  // (HORN-222).  05c does not draw it, so it sits last, after the cards 05c does draw.
  function partsCard(sk) {
    var box = card('Parts, by section and ring',
                   'a builder places a part by its section and its ring');
    box.setAttribute('data-skeleton', 'card');
    box.appendChild(skeletonSections(sk));
    return box;
  }

  function render(pane, view) {
    if (!pane) { return; }
    while (pane.firstChild) { pane.removeChild(pane.firstChild); }
    var tables = (view || {}).tables || {};
    var p = tables.portable;
    var sk = tables.skeleton;
    if (!p || !p.build) {
      pane.appendChild(empty());
      return;
    }
    if (!sk) {
      // A run with no skeleton block: one plain sentence, and the portable build the
      // run does carry, so nothing is blank (HORN-242).
      var notice = el('section', { class: 'card', 'data-no-skeleton': 'sentence' }, [
        el('p', { class: 'note', text:
          'This run has no skeleton horn block: it was made before the skeleton build ' +
          'existed. The portable build below is what it carries.' })]);
      if (p.manufacturing_geometry_note) {
        notice.appendChild(el('p', { class: 'app-note warn', role: 'alert',
                                     text: p.manufacturing_geometry_note }));
      }
      pane.appendChild(el('div', { class: 'build-layout' }, [
        el('div', { class: 'build-main' }, [notice, legacyBuild(view)])]));
      return;
    }
    var design = (view || {}).design || {};
    var main = el('div', { class: 'build-main', 'data-portable': 'section' }, []);
    if (p.manufacturing_geometry_note) {
      main.appendChild(el('p', { class: 'app-note warn', role: 'alert',
                                 text: p.manufacturing_geometry_note }));
    }
    if (design.build_note) {
      main.appendChild(el('p', { class: 'note muted build-design',
                                 'data-design': design.kind || '',
                                 text: design.build_note }));
    }
    var playing = playingCard(sk);
    if (playing) { main.appendChild(playing); }
    var boards = boardsCard(sk);
    var sections = sectionsCard(sk);
    if (boards || sections) {
      main.appendChild(el('div', { class: 'build-row', 'data-row': 'boards and sections' },
                          [boards, sections].filter(Boolean)));
    }
    var lap = tables.test_lap;
    if (lap) { main.appendChild(testLapCard(lap)); }
    var mouth = mouthDecisionCard(view);
    if (mouth) { main.appendChild(mouth); }
    var mouth3d = mouthCheckCard(p);
    if (mouth3d) { main.appendChild(mouth3d); }
    var jointB = jointBCard(sk);
    if (jointB) { main.appendChild(jointB); }
    var sheets = skeletonSheetsCard(sk);
    if (sheets) { main.appendChild(sheets); }
    main.appendChild(partsCard(sk));
    (sk.notes || []).forEach(function (note) {
      main.appendChild(el('p', { class: 'note muted', 'data-skeleton': 'note', text: note }));
    });
    pane.appendChild(el('div', { class: 'build-layout' },
                        [main, partsAndChecks(sk, (view || {}).downloads || {})]));
  }

  // Joint B, in its own card under the left column (mockup 05c): the lap, the
  // strap round every joint, the cauls, and the mouth's strap that holds only the
  // corners (HORN-245).
  function jointBCard(sk) {
    var joint = sk.joint_b;
    if (!joint) { return null; }
    var box = card('Joint B', 'a ' + num(joint.lap_mm, 0) + ' mm lap, one strap round ' +
                   'each joint over the cauls');
    box.setAttribute('data-joint-b', 'card');
    box.appendChild(el('p', { class: 'note', 'data-joint-b': 'note', text: joint.note }));
    box.appendChild(el('div', { class: 'build-checks', 'data-joint-b': 'counts' }, [
      el('div', { class: 'check' }, [
        el('span', { text: 'Lap, foam, bore step' }),
        el('span', { text: num(joint.lap_mm, 0) + ' mm, ' + joint.foam + ', ' +
                    num(joint.step_mm, 1) + ' mm' })]),
      el('div', { class: 'check' }, [
        el('span', { text: 'Straps, one per joint and one at the mouth' }),
        el('span', { text: String(joint.straps) })]),
      el('div', { class: 'check' }, [
        el('span', { text: 'Cauls, one per wall at each joint' }),
        el('span', { text: String(joint.cauls) })]),
      el('div', { class: 'check' }, [
        el('span', { text: 'Screws' }), el('span', { text: String(joint.screws) })])]));
    box.appendChild(dataTable((joint.rows || []).map(function (row) {
      return [row.label, num(row.x_m, 3), num(row.peak_pa, 0), num(row.level_db, 1),
              num(row.allowed_gap_mm, 2), row.straps, num(row.load_per_strap_n, 1)];
    }), [{ label: 'Joint' }, { label: 'At (m)', num: true },
         { label: 'Peak (Pa)', num: true },
         { label: 'Level (dB)', num: true }, { label: 'Bare gap (mm)', num: true },
         { label: 'Straps', num: true }, { label: 'Load per strap (N)', num: true }]));
    return box;
  }

  // The portable build a run made before the skeleton block still carries: its own
  // cards, under the sentence that says what this screen is showing.
  function legacyBuild(view) {
    var p = ((view || {}).tables || {}).portable;
    var main = el('div', { class: 'build-legacy', 'data-portable': 'section', }, []);
    if (p && p.build && p.build.older_run) {
      var note = el('div', { class: 'card notice', 'data-older-run': 'note' }, [
        el('p', { class: 'note', text: p.build.older_run })]);
      if (p.build.missing_text) {
        note.appendChild(el('p', { class: 'note muted', text: p.build.missing_text }));
      }
      main.appendChild(note);
    }
    var mouth = mouthDecisionCard(view);
    if (mouth) { main.appendChild(mouth); }
    if (p && p.build && p.build.side) { main.appendChild(sideCard(p.build)); }
    if (p && p.build && p.build.cut_sheets) { main.appendChild(cutSheetsCard(p.build)); }
    if (p && p.build) { main.appendChild(asideCard(p.build)); }
    var lap = ((view || {}).tables || {}).test_lap;
    if (lap) { main.appendChild(testLapCard(lap)); }
    return main;
  }

  window.HornflowBuild = { render: render };
  if (window.HornflowTabs) {
    window.HornflowTabs.register('build', 'Build', function () {
      render(document.getElementById('pane-build'), window.HornflowView || {});
    });
  }
}());
