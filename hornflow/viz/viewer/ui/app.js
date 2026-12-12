/* hornflow app shell.
 *
 * Additive only: the viewer's own markup and script are untouched. This file
 * does two things:
 *   1. renders the Workflow pane from the embedded app_view model (read-only -
 *      it never computes or decides anything), and hands every other tab to the
 *      module that owns it (bench.js, diary.js, build.js, sound.js);
 *   2. owns the shell itself: the tablist, the run picker and the 3-D view.
 *
 * If the app_view model is absent or empty, every tab except Viewer is removed
 * and the page behaves exactly like the original viewer.
 */
(function () {
  'use strict';

  // ---------------------------------------------------------------- helpers
  function h(tag, attrs, kids) {
    var e = document.createElement(tag);
    if (attrs) {
      for (var k in attrs) {
        if (k === 'class') e.className = attrs[k];
        else if (k === 'text') e.textContent = attrs[k];
        else e.setAttribute(k, attrs[k]);
      }
    }
    (kids || []).forEach(function (c) {
      if (c === null || c === undefined) return;
      e.appendChild(typeof c === 'string' ? document.createTextNode(c) : c);
    });
    return e;
  }
  function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); }
  function fmt(v, digits) {
    if (v === null || v === undefined || v === '') return '-';
    return (typeof v === 'number') ? v.toFixed(digits === undefined ? 2 : digits) : String(v);
  }

  // A pair field (width x depth): shown as "10, 8", sent as two numbers.  An
  // input that is not two numbers goes to the model as typed, so the model's
  // field error is what the user sees - the browser never accepts it itself.
  function pairText(v) {
    if (v === null || v === undefined || v === '') return '';
    return Array.isArray(v) ? v.join(', ') : String(v);
  }

  function pairParse(raw) {
    var parts = String(raw).split(',').map(function (s) { return s.trim(); });
    if (parts.length !== 2 || parts[0] === '' || parts[1] === '') return raw;
    var nums = [Number(parts[0]), Number(parts[1])];
    if (!isFinite(nums[0]) || !isFinite(nums[1])) return raw;
    return nums;
  }
  function copyText(text, btn) {
    function done() {
      if (!btn) return;
      var old = btn.textContent;
      btn.textContent = 'Copied';
      setTimeout(function () { btn.textContent = old; }, 1200);
    }
    function fallback() {
      var ta = h('textarea', { class: 'offscreen' });
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand('copy'); } catch (e) { /* nothing else to do */ }
      document.body.removeChild(ta);
      done();
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, fallback);
      return;
    }
    fallback();
  }
  function store(key, value) {
    try {
      if (value === undefined) return window.localStorage.getItem(key);
      window.localStorage.setItem(key, value);
    } catch (e) { /* private mode: degrade silently */ }
    return null;
  }
  // The model names every decision it allows; the page only renders them.
  var DECISION_TEXT = {
    accept_unvalidated: {
      text: 'Accept as unvalidated',
      title: 'Records a decision. It does NOT validate the acoustic result.'
    },
    accept_validated: {
      text: 'Accept as validated',
      title: 'Records that the BEM-validated result is accepted.'
    },
    reject_design: {
      text: 'Reject the design',
      title: 'Records that this candidate is rejected and a new one is needed.'
    }
  };

  function band(title, chip) {
    var body = h('div', { class: 'body' });
    var head = h('header', {}, [h('h2', { text: title })]);
    if (chip) head.appendChild(h('span', { class: 'chip ' + (chip.cls || '') + ' kick',
                                           text: chip.text }));
    var wrap = h('div', { class: 'wf-band' + (chip && chip.cls === 'locked' ? ' locked' : '') },
                 [head, body]);
    return { root: wrap, body: body, head: head };
  }
  function copyBtn(label, text) {
    var b = h('button', { class: 'btn' }, [label]);
    b.addEventListener('click', function () { copyText(text, b); });
    return b;
  }
  function todoBtn(label, why) {
    var b = h('button', { class: 'btn', disabled: 'disabled' }, [label]);
    b.title = why || 'Available once the local host (M4) is running.';
    return b;
  }
  function log(msg) { if (window.console) window.console.log('[hornflow-app] ' + msg); }

  // ---------------------------------------------------------------- live host
  // With no server (a file:// snapshot) every one of these is a no-op, so the
  // page degrades to exactly the read-only view it always was.
  var live = {
    on: false,          // the local host answered GET /api/view
    dirty: {},          // field key -> value typed but not saved
    poll: null,
    lastState: null,
  };

  function post(path, body) {
    return fetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body || {}),
    }).then(function (r) {
      return r.json().then(function (j) {
        if (!r.ok) {
          var err = (j && j.error) || {};
          var extra = err.field_errors
            ? ' (' + Object.keys(err.field_errors).join(', ') + ')' : '';
          throw new Error((err.message || ('HTTP ' + r.status)) + extra);
        }
        return j;
      });
    });
  }

  function note(msg, cls) {
    var bar = document.getElementById('app-note');
    if (!bar) {
      bar = h('div', { class: 'app-note', id: 'app-note' });
      var header = document.getElementById('header');
      if (header && header.parentNode) {
        header.parentNode.insertBefore(bar, header.nextSibling);
      }
    }
    bar.className = 'app-note' + (cls ? ' ' + cls : '');
    bar.textContent = msg || '';
    bar.hidden = !msg;
  }

  function dirtyCount() { return Object.keys(live.dirty).length; }

  // The design the whole app shows, in the model's words (ADR-0019). The header
  // states it once, so no tab can print a different one.
  function paintDesign() {
    var node = document.getElementById('design');
    if (!node) { return; }
    var design = view.design || {};
    node.textContent = design.label || '';
    if (design.label) { node.setAttribute('title', design.label); }
    else { node.removeAttribute('title'); }
  }

  function refreshActions() {
    // Re-render only the summary band: cheap, and it cannot disturb a form field
    // the user is typing into elsewhere on the page.
    var pane = document.getElementById('pane-workflow');
    if (!pane || !pane.firstChild) return;
    pane.replaceChild(summaryBand(), pane.firstChild);
  }

  function setField(key, raw, isNumber) {
    if (raw === '' || raw === null || raw === undefined) {
      delete live.dirty[key];
    } else {
      live.dirty[key] = isNumber ? Number(raw) : raw;
    }
    refreshActions();
  }

  // ---------------------------------------------------------------- boot
  var tabButtons = Array.prototype.slice.call(document.querySelectorAll('#tabs .tab'));
  var node = document.getElementById('app_view');
  var raw = node ? node.textContent.trim() : '';
  if (!raw) { viewerOnly(); return; }

  var view;
  try { view = JSON.parse(raw); } catch (e) { viewerOnly(); return; }
  if (!view || !view.view_schema) { viewerOnly(); return; }

  // The layout width, in a data attribute the screenshot job and the 1280 test
  // read without a browser-automation library: a page that scrolls sideways
  // reads wider than the window.
  function recordLayout() {
    var root = document.documentElement;
    root.setAttribute('data-scroll-width', String(root.scrollWidth));
  }

  // A sub-view is a pane with no tab of its own: the joint detail opens from Build's
  // button and Build stays the selected tab while it shows (HORN-223).
  var SUBVIEWS = { joint: 'build' };

  function activate(name, focus) {
    currentTab = name;
    var shown = SUBVIEWS[name] || name;
    tabButtons.forEach(function (b) {
      var on = b.getAttribute('data-pane') === shown;
      b.classList.toggle('active', on);
      b.setAttribute('aria-selected', on ? 'true' : 'false');
      b.setAttribute('tabindex', on ? '0' : '-1');
      if (on && focus) { b.focus(); }
    });
    // The panes are the list: a tab that adds a pane is a tab that activates,
    // with no array in this file to keep in step (review of HORN-54).
    paneNames().forEach(function (p) {
      var pane = document.getElementById('pane-' + p);
      if (!pane) return;
      pane.classList.toggle('inactive', p !== name);
      pane.setAttribute('aria-hidden', p === name ? 'false' : 'true');
    });
    if (tabRenderers && tabRenderers[name]) { tabRenderers[name](); }
    // Inactive panes keep their layout (visibility, not display), so nothing
    // needs re-measuring - a nudge keeps the canvas-backed pane honest anyway.
    window.dispatchEvent(new Event('resize'));
    recordLayout();
  }

  function paneNames() {
    return Array.prototype.map.call(document.querySelectorAll('#panes .pane'),
      function (section) { return section.id.replace(/^pane-/, ''); });
  }

  function tabButton(name) {
    for (var i = 0; i < tabButtons.length; i += 1) {
      if (tabButtons[i].getAttribute('data-pane') === name) return tabButtons[i];
    }
    return null;
  }

  function wireTab(btn) {
    btn.addEventListener('click', function () {
      var name = btn.getAttribute('data-pane');
      rememberTab(name);
      activate(name);
    });
    // The standard tablist keys: Left/Right between tabs, Home/End to the ends.
    btn.addEventListener('keydown', function (ev) {
      var i = tabButtons.indexOf(btn), j = null;
      if (ev.key === 'ArrowRight') { j = (i + 1) % tabButtons.length; }
      else if (ev.key === 'ArrowLeft') { j = (i - 1 + tabButtons.length) % tabButtons.length; }
      else if (ev.key === 'Home') { j = 0; }
      else if (ev.key === 'End') { j = tabButtons.length - 1; }
      if (j === null) return;
      ev.preventDefault();
      var next = tabButtons[j].getAttribute('data-pane');
      rememberTab(next);
      activate(next, true);
    });
  }

  // The tab lives in two places: the URL (a link to ?tab=bench) and the browser's
  // own store (the tab last chosen).  The URL wins, because that is what the link
  // says; a click writes both, so the two never disagree for long (HORN-214).
  function urlTab() {
    var names = paneNames();
    var q = /[?&]tab=([a-z]+)/i.exec(window.location.search);
    return (q && names.indexOf(q[1]) >= 0) ? q[1] : null;
  }

  function storedTab() {
    var saved = store('hornflow.tab');
    return (saved && paneNames().indexOf(saved) >= 0) ? saved : null;
  }

  function chosenTab() {
    return urlTab() || storedTab() ||
      // decision: a first run opens on Workflow (the questions are the point);
      // an existing run opens on the geometry.
      (view.mode === 'first_run' ? 'workflow' : 'viewer');
  }

  function rememberTab(name) {
    store('hornflow.tab', name);
    // replaceState, not pushState: a click on a tab is not a page the Back button
    // should have to walk through.
    try {
      var url = new URL(window.location.href);
      url.searchParams.set('tab', name);
      window.history.replaceState(null, '', url.toString());
    } catch (e) { /* a page that may not rewrite its URL keeps the store */ }
  }

  // The tab registry (Task 5): a module registers the renderer *and the label*
  // of its pane, so the tab bar names itself instead of the markup deciding.
  var currentTab = 'viewer';
  var tabRenderers = {
    workflow: renderWorkflow,
    build: renderBuild,
    sound: renderSound
  };
  window.HornflowTabs = {
    activate: activate,
    names: function () { return Object.keys(tabRenderers); },
    register: function (name, label, render) {
      tabRenderers[name] = render;
      var btn = tabButton(name);
      if (!btn && label) {
        var nav = document.getElementById('tabs');
        if (nav) {
          btn = h('button', { class: 'tab', type: 'button', role: 'tab',
                              'data-pane': name, text: label,
                              'aria-selected': 'false', tabindex: '-1' });
          btn.setAttribute('aria-controls', 'pane-' + name);
          nav.appendChild(btn);
          wireTab(btn);
          tabButtons.push(btn);
        }
      } else if (btn && label) {
        btn.textContent = label;
      }
      if (currentTab === name) { render(); }
    }
  };
  window.HornflowView = view;
  // One documented entry point for a host that re-reads the model (and the tests
  // that drive the run-change path): the page never mutates the view anywhere
  // else (HORN-65).
  window.HornflowApplyView = function (next) { applyView(next); };
  // A module that starts a run (the Viewer's Run 3-D check) needs the same
  // progress poll the Start run button uses, so it is exposed once here rather
  // than reimplemented in the page.
  window.HornflowPoll = function (force) { return poll(force); };
  function viewerOnly() {
    tabButtons.forEach(function (b) {
      if (b.getAttribute('data-pane') !== 'viewer') b.parentNode.removeChild(b);
    });
    var picker = document.getElementById('run-picker');
    if (picker) { picker.disabled = true; }
    activate('viewer');
  }

  tabButtons.forEach(wireTab);

  function bemChipClass(state) {
    // The BEM state classes come from the model (HORN-67): one table for every
    // state, so a state the page did not special-case still gets a class.
    var oc = view.outcome || {};
    var map = { ok: 'validated', warn: 'optional', bad: 'rejected' };
    if ((state === oc.bem || state === 'BEM_ACCEPTED_WITH_TOLERANCE') &&
        map[oc.chip_class]) {
      return map[oc.chip_class];
    }
    if (state === 'validated') return 'validated';
    if (state === 'rejected') return 'rejected';
    // A run that stopped writing is its own state and its own colour: it used
    // to render as a blank chip beside "running" (review of HORN-54).
    if (state === 'stalled') return 'stalled';
    if (state === 'failed' || state === 'blocked' || state === 'interrupted') return 'failed';
    if (state === 'running' || state === 'GUI_REQUIRED' ||
        state === 'MANUAL_SOLVE_PENDING' || state === 'MANUAL_SOLVE_COMPLETED') {
      return 'running';
    }
    return '';
  }

  // ---------------------------------------------------------------- run picker
  // The picker is the one run switcher: the model lists the project's runs
  // oldest first (`runs_available`), so the picker shows the newest first and
  // opens on the run on screen.  A host started without `--run-dir` opens the
  // newest run, which is then the first option.
  // The runs the picker offers: the host lists them newest first with a label
  // (the day, the brief and the mouth); a static page has only the run it was
  // written for, whose label comes from the model too.  The id is never the text
  // a reader sees (T1b, HORN-190).
  function runChoices() {
    var run = view.run || {};
    var choices = [];
    if ((view.runs || []).length) {
      choices = view.runs.map(function (row) {
        return { id: row.run_id, label: row.label || row.run_id };
      });
    } else {
      var ids = (run.runs_available || []).slice();
      ids.reverse();
      choices = ids.map(function (id) {
        return { id: id, label: (id === run.run_id && run.label) ? run.label : id };
      });
    }
    // The run on screen is always in the list, also when the host was started with
    // --run-dir and the project's own runs do not include it (T16).
    if (run.run_id && !choices.some(function (c) { return c.id === run.run_id; })) {
      choices.unshift({ id: run.run_id, label: run.label || run.run_id });
    }
    return choices;
  }

  function buildRunPicker() {
    var select = document.getElementById('run-picker');
    if (!select) return;
    clear(select);
    var run = view.run || {};
    var choices = runChoices();
    choices.forEach(function (choice) {
      var option = h('option', { value: choice.id, title: choice.id }, [choice.label]);
      if (choice.id === run.run_id) {
        option.setAttribute('selected', 'selected');
        option.selected = true;
      }
      select.appendChild(option);
    });
    var canSwitch = view.host === 'local' && choices.length > 1;
    select.disabled = !canSwitch;
    select.title = !run.run_id ? 'No run yet'
      : canSwitch ? 'Another run of this project'
      : 'This page shows one run. Start the local host to open another.';
  }

  function wireRunPicker() {
    var select = document.getElementById('run-picker');
    if (!select) return;
    select.addEventListener('change', function () {
      var wanted = select.value;
      if (!wanted) return;
      post('/api/run/select', { run_id: wanted }).then(function () {
        return fetch('/api/view');
      }).then(function (r) {
        return r.ok ? r.json() : null;
      }).then(function (next) {
        if (next && next.view_schema) { window.HornflowApplyView(next); }
      }).catch(function (e) {
        note('That design could not be opened: ' + e.message, 'bad');
        buildRunPicker();
      });
    });
  }


  // ---------------------------------------------------------------- summary
  // The persistent top summary.  Everything here is read from current_state,
  // next_action, completion and brief_actions - the browser adds nothing.
  // The evidence names a person can read: the stored labels never reach the
  // screen, and the model keeps the long form in its own block (round 2).
  var EVIDENCE_WORDS = {
    ANALYTICAL_ESTIMATE: 'estimate',
    ONE_DIMENSIONAL_SIMULATION: '1-D model',
    BEM_SIMULATION: '3-D BEM',
    BEM_VALIDATED: '3-D BEM, validated',
    MEASURED: 'measured'
  };
  function evidenceWords(value) {
    return EVIDENCE_WORDS[value] || value;
  }

  function gateMark(g) {
    return g.status === 'passed' ? '\u2713'
      : g.status === 'skipped' ? '-'
      : (g.status === 'failed' || g.status === 'blocked') ? '\u2717'
      : g.status === 'running' ? '\u22ef' : '\u25cb';
  }

  function gateCls(g) {
    return g.status === 'passed' ? 'passed'
      : (g.status === 'failed' || g.status === 'blocked') ? 'failed'
      : g.status === 'skipped' ? 'optional' : '';
  }

  function gateRow(g) {
    var item = h('div', { class: 'gate' }, [
      h('span', { class: 'chip ' + gateCls(g), text: gateMark(g),
                  'aria-hidden': 'true' }),
      h('span', { class: 'nm', text: (g.label || g.stage) +
                                 (g.optional ? ' (optional)' : '') }),
      h('span', { class: 'st muted', text: g.status_label || g.status })
    ]);
    var tip = [g.detail, (g.blocked_by && g.blocked_by.length)
      ? 'blocked by: ' + g.blocked_by.join(', ') : ''].filter(Boolean).join(' | ');
    if (tip) { item.title = tip; }
    return item;
  }

  function summaryBand() {
    var cs = view.current_state || {};
    var na = view.next_action || {};
    var comp = view.completion || {};
    var act = view.brief_actions || {};
    var b = band('Current state',
                 { text: cs.bem_label || 'not started',
                   cls: bemChipClass(cs.bem_state || view.mode) });

    var kv = h('dl', { class: 'kv kv-summary' });
    function row(k, v) {
      kv.appendChild(h('dt', { text: k }));
      kv.appendChild(h('dd', {}, [String(v)]));
    }
    row('project', (view.project && view.project.name) || '(unnamed)');
    row('run', (view.run && view.run.run_id) || 'no run yet');
    row('current stage', cs.current_stage
      ? (cs.current_stage.order + 1) + ' of ' + cs.stages_total_workflow
        + ' \u00b7 ' + cs.current_stage.name
      : '- all stages complete');
    row('brief revision', fmt(cs.brief_revision, 0));
    row('input hash', cs.input_hash
      ? String(cs.input_hash).slice(0, 24) + '\u2026' : '-');
    row('required answers', (comp.required_fields_answered || 0) + ' of '
        + (comp.required_fields_total || 0)
        + '  (' + (comp.blocker_count || 0) + ' blocking)');
    row('validation warnings', String(cs.warnings || 0));
    row('3-D check', cs.bem_label || 'not started');
    b.body.appendChild(kv);

    // exactly one primary action, visually obvious
    var primary = h('div', { class: 'primary-action' });
    primary.appendChild(h('div', { class: 'pa-label', text: na.label || 'nothing to do' }));
    if (na.why) { primary.appendChild(h('div', { class: 'pa-why', text: na.why })); }
    primary.appendChild(h('div', { class: 'pa-owner muted',
                                   text: 'owner: ' + (na.owner || '-') }));
    var cta = na.cta || {};
    if (cta.kind === 'copy_command' && cta.value) {
      primary.appendChild(h('div', { class: 'pa-row' }, [copyBtn('Copy command', cta.value)]));
      primary.appendChild(h('pre', { class: 'cmd', text: cta.value }));
    } else if (cta.kind === 'open_url' && cta.value) {
      primary.appendChild(h('div', { class: 'pa-row' }, [
        h('a', { class: 'btn', href: cta.value, target: '_blank', rel: 'noopener' }, ['Open'])
      ]));
    } else {
      primary.appendChild(h('div', { class: 'pa-row' }, [todoBtn(
        na.label || 'action',
        'This action mutates state; it arrives with the local host (M4).')]));
    }
    if (na.blockers && na.blockers.length) {
      primary.appendChild(h('div', { class: 'muted',
        text: 'blocked by: ' + na.blockers.join(', ') }));
    }
    b.body.appendChild(primary);

    // the brief actions.  In the local host they really run; in the snapshot they
    // explain why they cannot.
    var dirty = dirtyCount();
    var acts = h('div', { class: 'brief-actions' });
    function actionBtn(label, enabled, why, run, primary) {
      var attrs = { class: 'btn' + (primary ? ' primary' : ''), type: 'button',
                    title: why || '', text: label };
      if (!enabled) { attrs.disabled = 'disabled'; }
      var btn = h('button', attrs);
      if (enabled) { btn.addEventListener('click', run); }
      acts.appendChild(h('div', { class: 'ba' }, [
        btn, h('div', { class: 'ba-why muted',
                        text: (enabled ? 'Enabled: ' : 'Disabled: ') + (why || '') })
      ]));
      return btn;
    }
    var canSave = live.on && dirty > 0;
    var canFreeze = live.on && (act.freeze_brief || {}).enabled && dirty === 0;
    var saveWhy = live.on ? (dirty
      ? dirty + ' edited value' + (dirty === 1 ? '' : 's') + ' not saved yet.'
      : (act.save_draft || {}).reason) : (act.save_draft || {}).reason;
    var freezeWhy = live.on ? (dirty
      ? 'Save the draft first: ' + dirty + ' edited value'
        + (dirty === 1 ? '' : 's') + '.'
      : (act.freeze_brief || {}).reason) : (act.freeze_brief || {}).reason;

    actionBtn('Save draft', canSave, saveWhy, function () {
      post('/api/brief', { values: live.dirty }).then(function (out) {
        live.dirty = {};
        applyView(out.view);
        note((out.warnings || []).join(' ') || 'Draft saved.',
             (out.warnings || []).length ? 'warn' : 'ok');
      }).catch(function (e) { note('Save failed: ' + e.message, 'bad'); });
    });
    actionBtn('Freeze brief', canFreeze, freezeWhy, function () {
      post('/api/brief/freeze', { values: currentValues(), run_id: currentRunId() })
        .then(function (out) {
        live.dirty = {};
        applyView(out.view);
        note(out.ok
          ? 'Brief frozen: revision ' + out.revision + ' \u2192 ' + out.definition
            + ((out.warnings || []).length ? '  |  ' + out.warnings.join(' ') : '')
          : 'Freeze refused: ' + JSON.stringify(out.field_errors || {}),
          out.ok ? ((out.warnings || []).length ? 'warn' : 'ok') : 'bad');
      }).catch(function (e) { note('Freeze failed: ' + e.message, 'bad'); });
    }, true);
    b.body.appendChild(acts);
    b.body.appendChild(runBox());
    return b.root;
  }

  // ------------------------------------------------------------ run + BEM loop
  function currentRunId() {
    return (view.run || {}).run_id || null;
  }

  function currentValues() {
    var out = {};
    (view.questions || []).forEach(function (q) {
      (q.fields || []).forEach(function (f) {
        if (f.accepted) { out[f.key] = f.value; }
      });
    });
    for (var k in live.dirty) { out[k] = live.dirty[k]; }
    return out;
  }

  function runBox() {
    var lv = view.live || {};
    var box = h('div', { class: 'run-box' });
    var frozen = (view.brief_draft || {}).definition;
    var state = lv.state || 'idle';
    var cls = state === 'failed' ? 'failed' : state === 'done' ? 'passed'
      : state === 'running' ? 'running' : '';

    var row = h('div', { class: 'run-row' }, [
      h('span', { class: 'chip ' + cls, text: state })
    ]);
    if (lv.stage) { row.appendChild(h('span', { class: 'muted', text: '\u00b7 ' + lv.stage })); }
    if (lv.definition) {
      row.appendChild(h('span', { class: 'muted kick', text: lv.definition }));
    }
    box.appendChild(row);

    if (live.on && lv.stages_total) {
      var bar = h('div', { class: 'pbar', role: 'progressbar',
                           'aria-valuenow': String(lv.percent || 0),
                           'aria-valuemin': '0', 'aria-valuemax': '100' });
      var fill = h('div', { class: 'pfill' });
      fill.style.width = (lv.percent || 0) + '%';
      bar.appendChild(fill);
      box.appendChild(bar);
      box.appendChild(h('div', { class: 'muted',
        text: (lv.stages_passed || 0) + ' of ' + lv.stages_total + ' stages passed'
              + '  (' + (lv.percent || 0) + '%)' }));
    }
    if (lv.error) {
      box.appendChild(h('div', { class: 'locked-why failed', text: lv.error }));
    }
    var tail = (lv.messages || []).slice(-6);
    if (live.on && tail.length) {
      box.appendChild(h('pre', { class: 'cmd', text: tail.join('\n') }));
    }

    if (!live.on) {
      box.appendChild(h('div', { class: 'placeholder',
        text: 'Read-only snapshot: there is no server to act on. Start the local '
              + 'host:  python3 -m hornflow.app --run-dir <run dir>' }));
      return box;
    }

    if ((view.read_only || {}).why) {
      box.appendChild(h('div', { class: 'placeholder', text: view.read_only.why }));
      return box;
    }

    var btns = h('div', { class: 'run-btns' });
    var canRun = !!frozen && state !== 'running';
    var why = !frozen ? 'Freeze a brief first: a run needs a definition file.'
      : state === 'running' ? 'A run is already in flight.'
      : 'Starts a new, immutable run from the frozen definition.';
    var run = h('button', { class: 'btn primary', type: 'button', title: why,
                            text: 'Start run' });
    if (!canRun) { run.setAttribute('disabled', 'disabled'); }
    run.addEventListener('click', function () {
      note('Run started\u2026', 'ok');
      post('/api/run', { run_id: currentRunId() }).then(function () {
        poll(true);
      }).catch(function (e) { note('Run failed to start: ' + e.message, 'bad'); });
    });
    btns.appendChild(run);

    if ((view.manual_bem || {}).available) {
      var imp = h('button', { class: 'btn', type: 'button',
                              text: 'Import & validate (.vips)',
                              title: 'Validates the exported .vips spectra and '
                                     + 'compares them with the 1-D reference.' });
      imp.addEventListener('click', function () {
        post('/api/import', { run_id: currentRunId() }).then(function (out) {
          applyView(out.view);
          // The sentence and its tone are the model's (HORN-67).
          var notice = out.notice || { text: 'Imported', tone: 'warn' };
          note(notice.text, notice.tone);
        }).catch(function (e) { note('Import failed: ' + e.message, 'bad'); });
      });
      btns.appendChild(imp);
    }

    // The model says which decisions this run allows, and stops saying so once a
    // decision is in force (S9, S10).  Reading a verdict field here was the bug:
    // it does not exist, so the accept button never appeared (review of #22).
    var oc = view.outcome || {};
    (oc.allowed_decisions || []).forEach(function (kind) {
      var spec = DECISION_TEXT[kind];
      if (!spec) return;
      var sel = null;
      if (kind === 'accept_unvalidated') {
        sel = h('select', { class: 'finput', id: 'acc-reason',
                            'aria-label': 'reason for accepting unvalidated' });
        (view.accept_reasons || []).forEach(function (r) {
          sel.appendChild(h('option', { value: r }, [r]));
        });
        btns.appendChild(sel);
      }
      var btn = h('button', { class: 'btn', type: 'button', text: spec.text,
                              title: spec.title });
      btn.addEventListener('click', function () {
        var body = { run_id: currentRunId(), kind: kind };
        if (sel) body.reason = sel.value;
        post('/api/decision', body).then(function (out) {
          applyView(out.view);
          note((out.view.outcome || {}).label || 'Decision recorded.',
               (out.view.outcome || {}).tone || 'warn');
        }).catch(function (e) { note('Decision failed: ' + e.message, 'bad'); });
      });
      btns.appendChild(btn);
    });
    box.appendChild(btns);
    box.appendChild(h('div', { class: 'muted topgap',
      text: 'Start run calls the pipeline in this process, with no shell and no '
            + 'command built from the page.' }));
    return box;
  }

  // Everything below is READ FROM view.completion / view.questions.  The browser
  // never decides whether a group or a wave is complete - that arithmetic lives
  // in hornflow/app/view.py (the old renderer computed it here, which is how W4
  // could say "wave A complete" while required values were blank).
  function fieldRow(f) {
    var isSet = f.accepted === true;
    var setText = (f.type === 'pair') ? pairText(f.value) : fmt(f.value, 3);
    var val = isSet ? (setText + (f.unit ? ' ' + f.unit : ''))
                    : (f.required ? 'Required' : 'Optional');
    var wrap = h('div', { class: 'field' + (f.required && !isSet ? ' needs' : '') });
    var current = live.on && (f.key in live.dirty) ? live.dirty[f.key] : f.value;

    if (live.on) {
      // one clear control per field; the unit is shown once, after the value
      var attrs = { class: 'finput', name: f.key, id: 'f-' + f.key,
                    'aria-label': f.label };
      var control;
      if (f.enum) {
        control = h('select', attrs);
        if (!f.required) { control.appendChild(h('option', { value: '' }, ['(none)'])); }
        f.enum.forEach(function (opt) {
          var o = h('option', { value: opt }, [opt]);
          if (String(current) === opt) { o.selected = true; }
          control.appendChild(o);
        });
        if (f.required && current === null) { control.selectedIndex = -1; }
      } else if (f.type === 'pair') {
        attrs.type = 'text';
        attrs.value = pairText(current);
        attrs.placeholder = '10, 8';
        if (f.required) { attrs.required = 'required'; }
        control = h('input', attrs);
      } else {
        attrs.type = (f.type === 'number') ? 'number' : 'text';
        attrs.step = 'any';
        attrs.value = (current === null || current === undefined) ? '' : current;
        if (f.required) { attrs.required = 'required'; }
        control = h('input', attrs);
      }
      control.addEventListener('change', function () {
        if (f.type === 'pair') {
          setField(f.key, pairParse(control.value), false);
          return;
        }
        setField(f.key, control.value, f.type === 'number');
      });
      wrap.appendChild(h('div', { class: 'fline' }, [
        h('label', { class: 'fl', for: 'f-' + f.key, text: f.label,
                     title: f.key + (f.help ? ': ' + f.help : '') }),
        control,
        f.unit ? h('span', { class: 'funit muted', text: f.unit }) : null
      ]));
    } else {
      wrap.appendChild(h('div', { class: 'fline' }, [
        h('span', { class: 'fl', text: f.label,
                    title: f.key + (f.help ? ': ' + f.help : '') }),
        h('span', { class: 'fv' + (isSet ? '' : ' unknown'), text: val })
      ]));
    }

    var meta = [f.required ? 'required' : 'optional'];
    if (isSet) { meta.push('answered'); }
    if (f.provenance_label) { meta.push(f.provenance_label); }
    if (f.source) { meta.push('from ' + String(f.source).replace('_', ' ')); }
    if (f.enum && !live.on) { meta.push('one of: ' + f.enum.join(' / ')); }
    wrap.appendChild(h('div', { class: 'fmeta muted', text: meta.join(' \u00b7 ') }));
    if (f.help && !isSet) {
      wrap.appendChild(h('div', { class: 'fhelp muted', text: f.help }));
    }
    return wrap;
  }

  // ---------------------------------------------------------------- questions
  // One node per question group.  Render only - completion comes from the model.
  function questionGroup(q) {
    var box = h('div', { class: 'q' });
    box.appendChild(h('div', { class: 'qhead' }, [
      h('span', { class: 'pr', text: q.prompt }),
      h('span', { class: 'chip ' + (q.complete ? 'passed' : 'attention') + ' kick',
                  text: q.required_answered + '/' + q.required_total + ' required' })
    ]));
    if (q.why) { box.appendChild(h('div', { class: 'why', text: q.why })); }
    var fields = h('div', { class: 'fields' });
    (q.fields || []).forEach(function (f) { fields.appendChild(fieldRow(f)); });
    box.appendChild(fields);
    return box;
  }

  function questionGroups(ids) {
    var want = ids || [];
    return (view.questions || []).filter(function (q) {
      return want.indexOf(q.id) >= 0;
    }).map(questionGroup);
  }

  // ---------------------------------------------------------------- accordion
  function stageChipCls(s) {
    return s === 'complete' ? 'passed'
      : s === 'closed_rejected' ? 'rejected'
      : (s === 'blocked' || s === 'failed') ? 'failed'
      : s === 'needs_input' ? 'attention'
      : s === 'locked' ? 'locked' : 'running';
  }

  function stageStatusWord(s) {
    return s === 'needs_input' ? 'needs input'
      : s === 'in_progress' ? 'in progress'
      : s === 'closed_rejected' ? 'closed'
      : (s || 'pending');
  }

  function stageBodyContent(stage) {
    var frag = document.createDocumentFragment();
    if (stage.locked) {
      frag.appendChild(h('div', { class: 'locked-why' }, [
        h('strong', { text: 'Locked: ' }),
        h('span', { text: stage.locked_reason || 'an earlier stage is unfinished.' })
      ]));
    }
    if (stage.note) {
      frag.appendChild(h('div', { class: 'locked-why' }, [
        h('strong', { text: 'Outstanding: ' }), h('span', { text: stage.note })
      ]));
    }
    if (stage.gate_failed && stage.gate_failed.length) {
      frag.appendChild(h('div', { class: 'locked-why failed' },
        ['Not passing: ' + (stage.gate_failed_labels || stage.gate_failed).join(', ')]));
    }
    questionGroups(stage.group_ids).forEach(function (n) { frag.appendChild(n); });

    if (stage.gates && stage.gates.length) {
      var gbox = h('div', { class: 'gates' });
      stage.gates.forEach(function (g) { gbox.appendChild(gateRow(g)); });
      frag.appendChild(h('div', { class: 'gates-wrap' }, [
        h('div', { class: 'sub muted', text: 'Pipeline stages in this step' }), gbox
      ]));
    }
    (stage.panels || []).forEach(function (p) {
      if (p === 'manual_bem') { frag.appendChild(bandManualBem()); }
      if (p === 'import') { frag.appendChild(bandImport()); }
      if (p === 'outcome') { frag.appendChild(bandOutcome()); }
      if (p === 'rerun') { frag.appendChild(bandRerun()); }
    });
    if (!stage.group_ids.length && !(stage.panels || []).length &&
        !(stage.gates || []).length) {
      frag.appendChild(h('div', { class: 'muted',
        text: 'Nothing to answer here. This step reports a pipeline result.' }));
    }
    return frag;
  }

  // Every section is built once and then shown or hidden, so any content inside
  // survives opening another stage.
  var openState = {};

  function stageAccordion(stage) {
    var headId = 'acc-h-' + stage.id;
    var bodyId = 'acc-b-' + stage.id;
    var open = (stage.id in openState) ? openState[stage.id]
                                       : !!stage.open_by_default;

    var btn = h('button', { type: 'button', class: 'acc-head', id: headId,
                            'aria-expanded': open ? 'true' : 'false',
                            'aria-controls': bodyId });
    btn.appendChild(h('span', { class: 'acc-icon', 'aria-hidden': 'true',
                               text: open ? '\u25be' : '\u25b8' }));
    btn.appendChild(h('span', { class: 'acc-name', text: stage.name }));
    btn.appendChild(h('span', { class: 'acc-count muted',
      text: stage.required_total
        ? (stage.required_answered + ' of ' + stage.required_total + ' required')
        : 'report only' }));
    if (stage.blocker_count) {
      btn.appendChild(h('span', { class: 'chip attention',
        text: stage.blocker_count + ' blocker'
              + (stage.blocker_count === 1 ? '' : 's') }));
    } else if (stage.locked) {
      btn.appendChild(h('span', { class: 'chip locked', text: 'locked' }));
    }
    btn.appendChild(h('span', { class: 'chip ' + stageChipCls(stage.status),
                               text: stageStatusWord(stage.status) }));

    var body = h('div', { class: 'acc-body', id: bodyId, role: 'region',
                          'aria-labelledby': headId });
    body.appendChild(stageBodyContent(stage));
    if (!open) { body.hidden = true; }

    btn.addEventListener('click', function () {
      var next = btn.getAttribute('aria-expanded') !== 'true';
      btn.setAttribute('aria-expanded', next ? 'true' : 'false');
      body.hidden = !next;
      btn.querySelector('.acc-icon').textContent = next ? '\u25be' : '\u25b8';
      openState[stage.id] = next;
    });

    var sec = h('section', { class: 'acc acc-' + stage.status });
    sec.appendChild(btn);
    sec.appendChild(body);
    return sec;
  }

  // standard accordion keyboard set: Up/Down between headers, Home/End to the ends
  function wireAccordionKeys(heads) {
    heads.forEach(function (btn, i) {
      btn.addEventListener('keydown', function (ev) {
        var j = null;
        if (ev.key === 'ArrowDown') { j = (i + 1) % heads.length; }
        else if (ev.key === 'ArrowUp') { j = (i - 1 + heads.length) % heads.length; }
        else if (ev.key === 'Home') { j = 0; }
        else if (ev.key === 'End') { j = heads.length - 1; }
        if (j !== null) { ev.preventDefault(); heads[j].focus(); }
      });
    });
  }


  // ---------------------------------------------------------------- W5
  function order(chain, s) { var i = (chain || []).indexOf(s); return i < 0 ? 99 : i; }

  function bandManualBem() {
    var mb = view.manual_bem || {};
    if (!mb.available) {
      var locked = band('W5 \u00b7 manual AKABAK checkpoint',
                        { text: 'locked', cls: 'locked' });
      locked.body.appendChild(h('div', { class: 'muted',
        text: 'Unlocks when the folded design has passed and the 3-D inputs exist.' }));
      return locked.root;
    }
    var state = mb.state || 'INPUTS_GENERATED';
    var b = band('Manual solve checkpoint',
                 { text: mb.state_label || 'inputs ready', cls: bemChipClass(state) });

    var track = h('div', { class: 'gates' });
    (mb.chain || []).forEach(function (s, index) {
      var here = (s === state);
      var cls = here ? bemChipClass(s)
                     : (order(mb.chain, s) < order(mb.chain, state) ? 'passed' : 'optional');
      var label = (mb.chain_labels || [])[index] || 'step ' + (index + 1);
      track.appendChild(h('div', { class: 'gate' }, [
        h('span', { class: 'chip ' + cls, text: here ? '\u25c9' : '\u25cb' }),
        h('span', { class: 'nm', text: label + (here ? '  \u2190 current' : '') })
      ]));
    });
    b.body.appendChild(track);
    b.body.appendChild(h('div', { class: 'muted spaced',
      text: 'The import below reaches the next step; this panel does not.' }));

    if (mb.reason) {
      b.body.appendChild(h('div', { class: 'na spaced' }, [
        h('div', { class: 'why', text: mb.reason })]));
    }
    var kv = h('dl', { class: 'kv spaced' });
    [['solver', (mb.solver_label || '-')
        + (mb.solver_version ? '  (' + mb.solver_version + ')' : '')],
     ['export dir', mb.export_dir || '-'],
     ['manifest', mb.manifest || '-'],
     ['recipe', mb.recipe || '-'],
     ['.vips found', String(mb.exported_files || 0)
        + (mb.newest_export_utc ? '  (newest ' + mb.newest_export_utc + ')' : '')]
    ].forEach(function (r) {
      kv.appendChild(h('dt', { text: r[0] }));
      kv.appendChild(h('dd', {}, [h('code', { text: String(r[1]) })]));
    });
    b.body.appendChild(kv);

    // checklist - ticks live in this browser only and never touch state
    var key = 'hornflow.ticks.' + ((view.run && view.run.run_id) || 'x');
    var ticks = {};
    try { ticks = JSON.parse(store(key) || '{}'); } catch (e) { ticks = {}; }
    var list = h('div', { class: 'spaced' });
    (mb.checklist || []).forEach(function (item) {
      var cb = h('input', { type: 'checkbox' });
      cb.checked = !!ticks[item.key];
      cb.addEventListener('change', function () {
        ticks[item.key] = cb.checked;
        store(key, JSON.stringify(ticks));
      });
      list.appendChild(h('label', { class: 'check' }, [cb, h('span', { text: item.text })]));
    });
    b.body.appendChild(list);
    b.body.appendChild(h('div', { class: 'muted',
      text: 'Ticks are a memory aid stored in this browser only; they never advance '
            + 'the run state.' }));

    b.body.appendChild(h('div', { class: 'spaced' }, [
      copyBtn('Copy AKABAK checklist',
              'Checklist file: ' + (mb.recipe || 'deliverables/bem/akabak_recipe.md')),
      ' ',
      copyBtn('Open export folder', mb.export_dir || ''),
      ' ',
      todoBtn('I exported the files',
              'A convenience flag only; the import is what advances the state (M4).')
    ]));
    b.body.appendChild(h('details', { class: 'tb spaced' }, [
      h('summary', { text: 'Troubleshooting' }),
      h('ul', {}, [
        h('li', { text: 'no window appears \u2192 run winecfg once, then retry the launcher' }),
        h('li', { text: 'Cannot locate VACS dialog \u2192 harmless, or use the Files route' }),
        h('li', { text: 'flat or empty curve \u2192 Throat not Driven, or the diaphragm is '
                        + 'not coupled to the BEM' }),
        h('li', { text: 'model tiny or huge \u2192 the mesh is in metres; scaling must be 1' }),
        h('li', { text: 'export folder stays empty \u2192 tick Text format under VACS '
                        + '\u2192 Spectrum way of output' })
      ])
    ]));
    return b.root;
  }


  // ---------------------------------------------------------------- W6
  function bandImport() {
    var mb = view.manual_bem || {};
    var ip = view.import_panel || {};
    var chain = mb.chain || [];
    var open = mb.available && order(chain, ip.state) >= order(chain, 'MANUAL_SOLVE_PENDING');
    var b = band('.vips import', open
      ? { text: ip.ready ? 'ready' : 'waiting', cls: ip.ready ? 'running' : 'optional' }
      : { text: 'locked', cls: 'locked' });
    if (!open) {
      b.body.appendChild(h('div', { class: 'muted',
        text: 'Unlocks after the manual solve.' }));
      return b.root;
    }
    var kv = h('dl', { class: 'kv' });
    [['export dir', ip.export_dir || '-'],
     ['expects', '*.vips  (required spectrum: Mic1 or H 0-90)'],
     ['enabled at', ip.enabled_when_label || 'after the manual solve'],
     ['last import', (ip.last_source || '-')
        + (ip.last_utc ? '  at ' + ip.last_utc : '')],
     ['.vips found', String(mb.exported_files || 0)]
    ].forEach(function (r) {
      kv.appendChild(h('dt', { text: r[0] }));
      kv.appendChild(h('dd', {}, [h('code', { text: String(r[1]) })]));
    });
    b.body.appendChild(kv);
    b.body.appendChild(h('div', { class: 'spaced' }, [
      todoBtn('Import & validate (.vips)',
              'The import writes the validation block into state.json, so it needs the '
              + 'local host (M4). Until then copy the command below.'),
      ' ',
      copyBtn('Copy import command', ip.command || '')
    ]));
    if (ip.command) b.body.appendChild(h('pre', { class: 'cmd', text: ip.command }));
    return b.root;
  }


  // ---------------------------------------------------------------- W7
  function bandOutcome() {
    var oc = view.outcome || {};
    var chain = (view.manual_bem && view.manual_bem.chain) || [];
    var open = order(chain, oc.bem) >= order(chain, 'VIPS_IMPORTED');
    var toneCls = { ok: 'validated', warn: 'optional', bad: 'rejected' };
    var b = band('Validation outcome', open
      ? { text: oc.label || oc.bem || '', cls: toneCls[oc.tone] || 'optional' }
      : { text: 'locked', cls: 'locked' });
    if (!open) {
      b.body.appendChild(h('div', { class: 'muted',
        text: oc.w7_locked_text || 'Unlocks after a validated import.' }));
      return b.root;
    }
    // The model owns the verdict wording and its tone (S9); the page used to
    // build the banner from the raw BEM state and show it as a running chip.
    var banner = h('div', { class: 'na' });
    banner.appendChild(h('div', { class: 'lbl', text: oc.label || 'Awaiting the import' }));
    if (oc.bem === 'BEM_REJECTED') {
      var mm0 = oc.metrics || {};
      if (mm0.mean_diff_db !== undefined) {
        banner.appendChild(h('div', { class: 'why', text:
          'mean ' + fmt(mm0.mean_diff_db, 2) + ' dB \u00b7 worst |\u0394| '
          + fmt(mm0.worst_diff_db, 2) + ' dB vs ' + fmt(oc.tolerance_db, 1)
          + ' dB tolerance' }));
      }
    }
    b.body.appendChild(banner);

    if ((oc.checks || []).length) {
      var t = h('table', { class: 'tbl spaced' });
      t.appendChild(h('tr', {}, [h('th', { text: 'check' }), h('th', { text: 'result' }),
                                 h('th', { text: 'severity' }),
                                 h('th', { text: 'detail' })]));
      oc.checks.forEach(function (c) {
        t.appendChild(h('tr', {}, [
          h('td', { text: c.name }),
          h('td', { class: c.passed ? 'ok' : 'bad', text: c.passed ? 'pass' : 'FAIL' }),
          h('td', { text: c.severity || '' }),
          h('td', { text: c.detail || '' })
        ]));
      });
      b.body.appendChild(t);
    }
    var mm = oc.metrics;
    if (mm) {
      var kv = h('dl', { class: 'kv spaced' });
      [['curve compared', mm.curve], ['points', mm.n_points],
       ['band (Hz)', mm.band_hz ? mm.band_hz[0].toFixed(0) + ' to '
                                  + mm.band_hz[1].toFixed(0) : '-'],
       ['mean difference (dB)', fmt(mm.mean_diff_db, 2)],
       ['worst |difference| (dB)', fmt(mm.worst_diff_db, 2)],
       ['evidence', evidenceWords(oc.evidence) || '-']
      ].forEach(function (r) {
        kv.appendChild(h('dt', { text: r[0] }));
        kv.appendChild(h('dd', { text: (r[1] === null || r[1] === undefined)
                                      ? '-' : String(r[1]) }));
      });
      b.body.appendChild(kv);
      b.body.appendChild(h('div', { class: 'muted',
        text: 'The AKABAK peak-rendering convention (+3.01 dB) is removed by the .vips '
              + 'parser, so these are rms-referenced and directly comparable with the '
              + '1-D model.' }));
    }
    if (oc.critic && oc.critic.length) {
      var cr = h('div', { class: 'spaced' });
      cr.appendChild(h('div', { class: 'muted', text: 'critic' }));
      oc.critic.forEach(function (c) {
        cr.appendChild(h('div', { class: 'check' }, [
          h('span', { class: 'chip ' + (c.passed ? 'passed' : 'failed'),
                      text: c.passed ? 'pass' : (c.severity || 'reject') }),
          h('span', { text: c.check + (c.detail ? ': ' + c.detail : '') })
        ]));
      });
      b.body.appendChild(cr);
    }
    b.body.appendChild(h('div', { class: 'spaced' }, [
      todoBtn('Re-export and retry',
              'Reopens the checklist; no state change is needed for this.'),
      ' ',
      todoBtn('Accept as unvalidated',
              'Reserved: fixed reasons plus an optional note will be required (M4), and '
              + 'it writes a decision_log entry.')
    ]));
    return b.root;
  }

  // ---------------------------------------------------------------- W8
  function bandRerun() {
    var rr = view.rerun || {};
    var b = band('Rerun',
                 { text: rr.from_stage ? 'revision needed' : 'available' });
    var kv = h('dl', { class: 'kv' });
    [['from stage', rr.from_stage || '-'],
     ['reason', rr.reason || '-'],
     ['keeps', (rr.keeps || []).join(', ')],
     ['regenerates', (rr.regenerates || []).join(', ')]
    ].forEach(function (r) {
      kv.appendChild(h('dt', { text: r[0] }));
      kv.appendChild(h('dd', { text: String(r[1]) }));
    });
    b.body.appendChild(kv);
    b.body.appendChild(h('div', { class: 'spaced' }, [
      todoBtn(rr.from_stage ? ('Re-run from ' + rr.from_stage) : 'Re-run from <STAGE>',
              'Reruns mint a new run id; they arrive with the local host (M4).'),
      ' ',
      todoBtn('Re-run (new revision)', 'Needs an editable brief first (M4).')
    ]));
    b.body.appendChild(h('div', { class: 'muted',
      text: 'A rerun never overwrites: HornFlow mints a new run id and the previous run '
            + 'directory stays addressable.' }));
    return b.root;
  }


  // ---------------------------------------------------------------- panes
  function renderWorkflow() {
    var pane = document.getElementById('pane-workflow');
    if (!pane) return;
    clear(pane);
    pane.appendChild(summaryBand());

    var stages = view.workflow_stages || [];
    if (!stages.length) {
      pane.appendChild(h('div', { class: 'placeholder',
        text: 'This page was generated by an older view schema and has no workflow '
              + 'stages. Re-render it with: python3 -m hornflow.cli <params> '
              + '--emit-ui <run dir>' }));
      return;
    }

    var wrap = h('div', { class: 'stages' });
    var heads = [];
    stages.forEach(function (stage) {
      var sec = stageAccordion(stage);
      wrap.appendChild(sec);
      heads.push(sec.querySelector('.acc-head'));
    });
    pane.appendChild(wrap);
    wireAccordionKeys(heads);

    var comp = view.completion || {};
    if (comp.blocker_count) {
      pane.appendChild(h('div', { class: 'muted stamp' },
        [String(comp.blocker_count) + ' required answer'
         + (comp.blocker_count === 1 ? '' : 's') + ' still missing: '
         + 'the first incomplete stage is open above.']));
    }
    if (view.host === 'static') {
      pane.appendChild(h('div', { class: 'ro-note muted',
        text: 'Read-only snapshot: HornFlow generated this page from the run '
              + 'artifacts. Actions that would change state are disabled and paired '
              + 'with a Copy command; they become live with the local host (M4).' }));
    }
  }

  function renderBuild() {
    var pane = document.getElementById('pane-build');
    if (!pane) return;
    if (window.HornflowBuild) {
      window.HornflowBuild.render(pane, view);
      return;
    }
    clear(pane);
    pane.appendChild(h('div', { class: 'placeholder',
      text: 'The Build tab needs ui/build.js next to app.js.' }));
  }

  function renderSound() {
    var pane = document.getElementById('pane-sound');
    if (!pane) return;
    if (window.HornflowSound) {
      window.HornflowSound.render(pane, view);
      return;
    }
    clear(pane);
    pane.appendChild(h('div', { class: 'placeholder',
      text: 'The Sound tab needs ui/sound.js next to app.js.' }));
  }

  // ---------------------------------------------------------------- dimensions
  // Decision: the overlay defaults to metres, with a visible mm toggle.
  function wireDimensions() {
    var btn = document.getElementById('btnDims');
    var unitBtn = document.getElementById('btnUnits');
    var viewDiv = document.getElementById('view');
    if (!btn || !viewDiv) return;

    var ann = view.annotations || {};
    var feats = (view.viewer && view.viewer.features) || {};
    var unit = feats.units === 'mm' ? 'mm' : 'm';
    var on = false, cache = null, labels = [], warned = false;

    var box = h('div', { id: 'dims' });
    box.style.display = 'none';
    viewDiv.appendChild(box);

    function fL(m) {
      if (m === null || m === undefined) return '-';
      return unit === 'mm' ? Math.round(m * 1000) + ' mm' : m.toFixed(3) + ' m';
    }
    function fMM(mm) {
      if (mm === null || mm === undefined) return '-';
      return unit === 'mm' ? Math.round(mm) + ' mm' : (mm / 1000).toFixed(3) + ' m';
    }
    function f3(v) { return fL(v.x) + ' \u00d7 ' + fL(v.y) + ' \u00d7 ' + fL(v.z); }

    function anchors() {
      if (typeof THREE === 'undefined' || typeof scene === 'undefined') return [];
      if (!scene) return [];
      var mouth = null, throat = null, n = 0;
      scene.traverse(function (o) {
        n += 1;
        if (o.name === 'mouth') mouth = o;
        if (o.name === 'throat') throat = o;
      });
      if (!n) return [];
      var bb = new THREE.Box3().setFromObject(scene);
      if (bb.isEmpty()) return [];
      var size = bb.getSize(new THREE.Vector3());
      var ctr = bb.getCenter(new THREE.Vector3());
      var out = [{ p: new THREE.Vector3(ctr.x, bb.max.y, ctr.z), label: 'bbox ' + f3(size) }];
      if (ann.path_length_m) {
        out.push({ p: new THREE.Vector3(ctr.x, bb.min.y, ctr.z),
                   label: 'path ' + fL(ann.path_length_m) });
      }
      if (mouth && ann.mouth_width_mm) {
        out.push({ p: mouth.getWorldPosition(new THREE.Vector3()),
                   label: 'mouth ' + fMM(ann.mouth_width_mm) + ' \u00d7 '
                          + fMM(ann.mouth_height_mm) });
      }
      if (throat && ann.throat_diameter_mm) {
        out.push({ p: throat.getWorldPosition(new THREE.Vector3()),
                   label: 'throat \u2300' + fMM(ann.throat_diameter_mm) });
      }
      return out;
    }

    function ensureLabels(n) {
      while (labels.length < n) {
        var d = h('div', { class: 'dim-label' });
        box.appendChild(d);
        labels.push(d);
      }
    }

    function draw() {
      if (!on) return;
      if (typeof camera === 'undefined' || !camera) return;
      if (!cache) cache = anchors();
      if (!cache.length) { cache = null; labels.forEach(function (l) { l.style.display = 'none'; }); return; }
      ensureLabels(cache.length);
      var w = viewDiv.clientWidth, hh = viewDiv.clientHeight;
      cache.forEach(function (item, i) {
        var l = labels[i];
        l.style.display = '';
        l.textContent = item.label;
        var v = item.p.clone().project(camera);
        l.style.left = ((v.x * 0.5 + 0.5) * w) + 'px';
        l.style.top = ((-v.y * 0.5 + 0.5) * hh) + 'px';
      });
      for (var k = cache.length; k < labels.length; k++) labels[k].style.display = 'none';
    }

    btn.textContent = 'Dimensions';
    btn.addEventListener('click', function () {
      on = !on;
      box.style.display = on ? '' : 'none';
      cache = null;
      btn.classList.toggle('active', on);
    });
    if (unitBtn) {
      unitBtn.textContent = unit;
      unitBtn.title = 'Dimension overlay unit (click to toggle)';
      unitBtn.addEventListener('click', function () {
        unit = (unit === 'm') ? 'mm' : 'm';
        unitBtn.textContent = unit;
        cache = null;
      });
    }
    if (!feats.dimensions) { btn.style.display = 'none'; if (unitBtn) unitBtn.style.display = 'none'; }

    (function tick() {
      window.requestAnimationFrame(tick);
      try { draw(); } catch (e) {
        if (!warned) { warned = true; log('dimension overlay disabled: ' + e.message); }
        on = false;
      }
    })();
  }

  // ------------------------------------------------------------- live wiring
  // The scene belongs to the run (HORN-65): when the run on screen changes, the
  // page reloads that run's geometry and keeps the camera where the user put it.
  var sceneRun = null;
  var sceneWanted = null;

  function staleChip(on, why) {
    var chip = document.getElementById('stale');
    if (!chip) { return; }
    chip.hidden = !on;
    chip.textContent = on ? (why || 'stale geometry') : 'stale geometry';
    chip.title = on ? 'The numbers on this page are for the run on screen; the ' +
                      '3-D scene is still the previous run.' : '';
  }

  function syncScene() {
    var id = view.run ? view.run.run_id : null;
    var scene = window.HornflowScene;
    if (!scene) { return; }
    if (sceneRun === null) { sceneRun = scene.runId || null; }
    if (!id || id === sceneRun) { return; }
    sceneWanted = id;
    staleChip(true, 'stale geometry: loading run ' + id);
    scene.reload(id).then(function () {
      if (sceneWanted !== id) { return; }          // a newer run already asked
      sceneRun = id;
      staleChip(false);
    }).catch(function (err) {
      if (sceneWanted !== id) { return; }
      staleChip(true, 'geometry for run ' + id + ' could not be loaded');
      note('Geometry for the selected run could not be loaded: ' + err.message, 'bad');
    });
  }

  function applyView(v) {
    if (!v || !v.view_schema) { return; }
    view = v;
    // Every registered tab renders from this, so it has to move with the model:
    // set once at boot, a tab clicked later drew the embedded snapshot (review
    // of HORN-54).
    window.HornflowView = view;
    // The tab is re-read here because a model refresh used to put the stored tab
    // back over the one ?tab= asked for (HORN-214).
    var tab = chosenTab();
    buildRunPicker();
    renderWorkflow();
    renderBuild();
    renderSound();
    if (window.HornflowBench) { window.HornflowBench.render(
      document.getElementById('pane-bench'), view); }
    if (window.HornflowDiary) {
      window.HornflowDiary.render(view);
      // The timeline and the comparisons come from the host, not from the view the
      // page was written with, so a live page asks for them once at boot: without
      // this the Diary lists no run at all (HORN-249).
      if (view.host === 'local' && window.HornflowDiary.load) {
        window.HornflowDiary.load();
      }
    }
    if (window.HornflowBend) { window.HornflowBend.render(view); }
    showStateError();
    paintDesign();
    syncScene();
    if (window.HornflowSkeleton) { window.HornflowSkeleton.render(view); }
    if (tab) { activate(tab); }
  }

  // An unreadable state.json is a state of its own: the shell still draws, and
  // the model's own sentence goes in the note bar (the summary strip that used
  // to carry it is gone).
  function showStateError() {
    if (view.mode === 'state_error') {
      note((view.error || {}).message || 'state.json cannot be read.', 'bad');
    }
  }

  function poll(force) {
    if (!live.on) { return; }
    fetch('/api/progress').then(function (r) {
      return r.ok ? r.json() : null;
    }).then(function (p) {
      if (!p) { return; }
      var before = (view.live || {}).state;
      view.live = p;
      if (live.poll) { window.clearTimeout(live.poll); }
      live.poll = window.setTimeout(poll, (p.state === 'running') ? 1000 : 2500);
      // a finished run changes the whole model, so re-read it once
      if (p.state !== before && (p.state === 'done' || p.state === 'failed')) {
        fetch('/api/view').then(function (r) { return r.ok ? r.json() : null; })
          .then(function (v) { if (v) { applyView(v); } });
        return;
      }
      if (force || p.state === 'running') { refreshActions(); }
    }).catch(function () { /* the host went away; stay on the snapshot */ });
  }

  function bootLive() {
    if (!window.fetch) { return; }
    fetch('/api/view').then(function (r) {
      return r.ok ? r.json() : null;
    }).then(function (v) {
      if (!v || !v.view_schema || v.host !== 'local') { return; }
      live.on = true;
      live.dirty = {};
      note('Local host connected: the actions on this page are live.', 'ok');
      applyView(v);
      poll();
    }).catch(function () {
      log('no local host: staying on the embedded read-only snapshot');
    });
  }

  // ---------------------------------------------------------------- go
  buildRunPicker();
  wireRunPicker();
  addEventListener('resize', recordLayout);
  renderWorkflow();
  renderBuild();
  renderSound();
  showStateError();
  paintDesign();
  if (window.HornflowBend) { window.HornflowBend.render(view); }
  activate(chosenTab());
  wireDimensions();
  bootLive();
})();

/* The Viewer's skeleton panel: the selected section's own numbers (mockup 06b).
 *
 * Every number is `view.viewer.skeleton`, built by `views/viewer.py` from the run's
 * skeleton block; this file places it.  The panel is the aside the mockup draws: one
 * heading for the selected section, its rows, then the toggles the scene has.
 */
(function () {
  'use strict';

  var el = window.HornflowDom.el;
  var picked = null;

  function num(value, digits) {
    if (value === null || value === undefined || value !== value) { return 'n/a'; }
    return Number(value).toFixed(digits === undefined ? 1 : digits);
  }

  function row(label, value, cls) {
    return el('div', { class: 'row', 'data-viewer-row': label }, [
      el('span', { text: label }),
      el('span', { class: 'v ' + (cls || ''), text: value })]);
  }

  function jointText(joint) {
    if (!joint || !joint.label) { return 'none'; }
    if (joint.lap_mm === null || joint.lap_mm === undefined) {
      return joint.label + ': ' + joint.strap + ' strap, no lap and no seal';
    }
    return joint.label + ': ' + num(joint.lap_mm, 0) + ' mm lap, ' + joint.strap +
           ' strap';
  }

  function sectionOf(block) {
    var found = (block.sections || []).filter(function (section) {
      return section.id === picked;
    })[0];
    return found || block.sections[block.sections.length - 1];
  }

  function paint(box, block) {
    while (box.firstChild) { box.removeChild(box.firstChild); }
    var section = sectionOf(block);
    box.appendChild(el('h2', { class: 'aside-title', 'data-selected': section.id,
                               text: 'Selected: ' + section.label }));
    var rows = el('div', { class: 'aside-rows', 'data-viewer': 'selected' }, [
      row('Along the horn', num(section.x0_m, 2) + ' to ' + num(section.x1_m, 2) + ' m'),
      row('Opening in / out',
          num(section.opening_in_mm[0] / 1000, 2) + ' x ' +
          num(section.opening_in_mm[1] / 1000, 2) + ' / ' +
          num(section.opening_out_mm[0] / 1000, 2) + ' x ' +
          num(section.opening_out_mm[1] / 1000, 2) + ' m'),
      row('Walls', section.walls),
      row('Joint', jointText(section.joint)),
      row('Mass', num(section.mass_kg, 1) + ' kg'),
      row('Lowest tile resonance',
          section.lowest_mode_hz === null || section.lowest_mode_hz === undefined
            ? 'printed' : num(section.lowest_mode_hz, 0) + ' Hz',
          section.lowest_mode_hz === null || section.lowest_mode_hz === undefined ? '' : 'ok'),
      row('Largest sag onto the braces',
          section.sag_mm === null || section.sag_mm === undefined
            ? 'n/a' : num(section.sag_mm, 1) + ' mm')]);
    box.appendChild(rows);
    // The sections, so a reader can pick one without finding it in the picture.
    var picker = el('div', { class: 'seg section-pick', role: 'group',
                             'aria-label': 'Section' });
    (block.sections || []).forEach(function (item) {
      var button = el('button', { type: 'button', 'data-section-pick': item.id,
                                  'aria-pressed': item.id === section.id ? 'true' : 'false',
                                  text: item.id === 'throat' ? 'Throat' : item.id });
      button.addEventListener('click', function () {
        picked = item.id;
        paint(box, block);
      });
      picker.appendChild(button);
    });
    box.appendChild(picker);
    box.appendChild(el('h3', { class: 'k', text: 'Show' }));
    [['colours', 'Section colours'], ['straps', 'Straps and cauls']].forEach(function (pair) {
      var input = el('input', { type: 'checkbox', 'data-viewer-toggle': pair[0] });
      input.checked = true;
      input.addEventListener('change', function () {
        if (window.HornflowColours) { window.HornflowColours.apply(pair[0], input.checked); }
      });
      box.appendChild(el('label', { class: 'colours-toggle', 'data-toggle': pair[0] },
                              [input, el('span', { text: pair[1] })]));
    });
    var summary = block.summary || {};
    var mouth = summary.mouth_m || [0, 0];
    box.appendChild(el('p', { class: 'note muted', 'data-viewer': 'summary', text:
      'The whole horn: ' + num(summary.mass_kg, 1) + ' kg, ' +
      num(summary.length_m, 2) + ' m long, ' + num(mouth[0], 2) + ' x ' +
      num(mouth[1], 2) + ' m at the mouth, ' + (summary.tiles || 0) + ' tiles. ' +
      'The same numbers Build shows.' }));
    // The right column ends with the joint the selected section closes at and the
    // scene a builder can take away (mockup 06b).
    var joint = (sectionOf(block) || {}).joint || {};
    var actions = el('div', { class: 'aside-actions' }, [
      (function () {
        var b = el('button', { class: 'btn-secondary', type: 'button',
                               'data-open': 'joint',
                               text: 'Open joint ' + (joint.label || '') +
                                     (joint.pair ? ' (' + joint.pair + ')' : '') });
        b.addEventListener('click', function () {
          window.HORNFLOW_JOINT_PICK = joint.label || null;
          var names = window.HornflowTabs ? window.HornflowTabs.names() : [];
          window.HornflowTabs.activate(names.indexOf('joint') >= 0 ? 'joint' : 'build');
        });
        return b;
      }()),
      (function () {
        var scene = ((window.HornflowView || {}).viewer || {}).scene || 'viewer/scene.glb';
        return el('a', { class: 'btn-primary', 'data-export': 'glb', href: '/' + scene,
                         download: 'scene.glb', text: 'Export scene (GLB)' });
      }())]);
    box.appendChild(actions);
  }

  // A click in the 3-D picture selects the section under the pointer, the same way
  // the S1 to S5 buttons do: the scene names its parts `skeleton-part-<index>` and
  // the aside paints the section the index names (HORN-248).
  function selectMesh(name) {
    var found = /^skeleton-part-(\d+)$/.exec(name || '');
    var block = ((window.HornflowView || {}).viewer || {}).skeleton;
    var box = document.getElementById('skeleton-panel');
    if (!found || !block || !box) { return; }
    var index = Number(found[1]);
    picked = index === 0 ? 'throat' : 'S' + index;
    paint(box, block);
  }
  window.HornflowViewer = { select: selectMesh };

  function render(view) {
    var box = document.getElementById('skeleton-panel');
    if (!box) { return; }
    // A straight design carries no fold caption: the tab's numbers are the block's,
    // the same ones Build prints (HORN-244).
    var design = (((view || {}).design) || {});
    if (design.kind !== 'fold') {
      var caption = document.getElementById('info');
      if (caption) { caption.textContent = ''; }
    }
    while (box.firstChild) { box.removeChild(box.firstChild); }
    var block = (((view || {}).viewer || {}).skeleton) || null;
    if (!block || !block.sections || !block.sections.length) {
      box.appendChild(el('p', { class: 'note muted', 'data-viewer': 'no-skeleton', text:
        'This run has no skeleton horn block, so there is no section to select: the ' +
        'picture is the duct the run itself drew.' }));
      box.appendChild(el('h3', { class: 'k', text: 'Show' }));
      [['colours', 'Section colours'], ['straps', 'Straps and cauls']].forEach(
        function (pair) {
          var input = el('input', { type: 'checkbox', 'data-viewer-toggle': pair[0] });
          input.checked = true;
          input.addEventListener('change', function () {
            if (window.HornflowColours) {
              window.HornflowColours.apply(pair[0], input.checked);
            }
          });
          box.appendChild(el('label', { class: 'colours-toggle', 'data-toggle': pair[0] },
                              [input, el('span', { text: pair[1] })]));
        });
      return;
    }
    picked = picked || block.selected;
    paint(box, block);
  }
  window.HornflowSkeleton = { render: render };

  // ---------------------------------------------------------------- the toolbar
  // One view button pressed at a time: Assembled is the scene as it is drawn, and
  // the camera buttons move the camera this page already has (HORN-221).  Exploded
  // and Cutaway are drawn disabled: they are not built, and a dead button that
  // looks alive is worse than one that says so.
  function press(button) {
    var toolbar = document.querySelector('.viewer-toolbar');
    if (!toolbar) { return; }
    Array.prototype.forEach.call(toolbar.querySelectorAll('[data-view], [data-camera]'),
      function (node) { node.setAttribute('aria-pressed', node === button ? 'true' : 'false'); });
  }

  function frame(name) {
    var camera = window.HORNFLOW_CAMERA;
    var controls = window.HORNFLOW_CONTROLS;
    if (!camera) { return; }
    var distance = camera.position.length() || 3;
    if (name === 'top') { camera.position.set(0, distance, 0.001); }
    else if (name === 'side') { camera.position.set(0, 0, distance); }
    else { camera.position.set(distance * 0.8, distance * 0.6, distance * 0.8); }
    if (controls) { controls.target.set(0, 0, 0); controls.update(); }
    else { camera.lookAt(0, 0, 0); }
  }

  function wireToolbar() {
    var toolbar = document.querySelector('.viewer-toolbar');
    if (!toolbar) { return; }
    Array.prototype.forEach.call(toolbar.querySelectorAll('[data-camera]'), function (button) {
      // Cutaway is a view, not a camera move: its own handler owns its state.
      if (button.disabled || button.getAttribute('data-camera') === 'cutaway') { return; }
      button.addEventListener('click', function () {
        press(button);
        frame(button.getAttribute('data-camera'));
      });
    });
  }

  // ---------------------------------------------------------------- exploded view
  // Exploded spreads the sections along the axis by the gap the slider names, and
  // Cutaway takes the near side wall away with a clipping plane, so both buttons
  // the mockup draws do what they say (HORN-221).
  function root() { return window.HORNFLOW_ROOT || null; }

  function meshesOf(node) {
    var found = [];
    node.traverse(function (child) { if (child.isMesh) { found.push(child); } });
    return found;
  }

  function explode(gap_mm) {
    var node = root();
    if (!node) { return; }
    var gap = Number(gap_mm || 0) / 1000;
    meshesOf(node).forEach(function (mesh) {
      var name = mesh.name || '';
      var part = /^skeleton-part-(\d+)$/.exec(name);
      var joint = /^skeleton-(?:strap|caul)-(\d+)/.exec(name);
      if (part) { mesh.position.x = -Number(part[1]) * gap; }
      else if (joint) { mesh.position.x = -(Number(joint[1]) - 1) * gap; }
      else if (name === 'skeleton-mouth-strap') { mesh.position.x = -5 * gap; }
    });
  }

  var clipPlane = null;

  function cutaway(on) {
    var node = root();
    var three = window.HORNFLOW_THREE;
    if (!node || !three) { return; }
    if (!clipPlane) { clipPlane = new three.Plane(new three.Vector3(0, 0, -1), 0); }
    meshesOf(node).forEach(function (mesh) {
      var material = mesh.material;
      if (!material) { return; }
      material.clippingPlanes = on ? [clipPlane] : null;
      material.side = on ? three.DoubleSide : three.FrontSide;
      material.needsUpdate = true;
    });
  }

  function wireView() {
    var toolbar = document.querySelector('.viewer-toolbar');
    if (!toolbar) { return; }
    var slider = toolbar.querySelector('[data-spread="gap"]');
    var wrap = toolbar.querySelector('[data-spread="wrap"]');
    function showSpread(on) { if (wrap) { wrap.hidden = !on; } }
    Array.prototype.forEach.call(toolbar.querySelectorAll('[data-view]'), function (button) {
      button.addEventListener('click', function () {
        var name = button.getAttribute('data-view');
        press(button);
        var on = name === 'exploded';
        showSpread(on);
        explode(on && slider ? slider.value : 0);
      });
    });
    if (slider) {
      slider.addEventListener('input', function () { explode(slider.value); });
    }
    Array.prototype.forEach.call(toolbar.querySelectorAll('[data-camera="cutaway"]'),
      function (button) {
        button.addEventListener('click', function () {
          var on = button.getAttribute('aria-pressed') !== 'true';
          button.setAttribute('aria-pressed', on ? 'true' : 'false');
          button.classList.toggle('active', on);
          cutaway(on);
        });
      });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function () {
      wireToolbar();
      wireView();
      render(window.HornflowView || {});
    });
  } else {
    wireToolbar();
    render(window.HornflowView || {});
  }
}());
