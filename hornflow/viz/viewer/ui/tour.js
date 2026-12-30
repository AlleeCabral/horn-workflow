/* The tutorial run: a numbered pass from an empty brief to the comparison.
 *
 * One speaker off a data sheet (not a library file), two designs of one horn,
 * the comparison between them, then the 3-D check and where its result lands.
 * Every step points at a real control - a form field, a button, a tab - and
 * "Next" does what the step says: it fills the field through the same change
 * event a keystroke fires, or clicks the real button, so a presenter only reads
 * and presses Next.
 *
 * The card lives on <body>, outside every pane, so a re-render of the workflow
 * never removes it; the target is looked up again on a timer while the tour is
 * open, because applying a view rebuilds the panes.
 */
(function () {
  'use strict';

  var el = (window.HornflowDom || {}).el;
  if (!el) { return; }

  // The answers the tour types: a speaker that has no file in params/drivers/,
  // and one room it has to fit.  Strings, the way the form holds them.
  var ANSWERS = {
    deployment: 'club subwoofer in a corner',
    boundary: 'corner',
    operating_orientation: 'upright',
    transport_orientation: 'upright',
    manufacturer: 'B&C',
    model: '18TBW100',
    data_source: 'datasheet',
    ts_set: 'datasheet',
    // the B&C 18TBW100 sheet: Fs 35, Qes 0.41, Qms 8, Vas 175 L, Sd 1210 cm2,
    // Re 5.3 ohm; Xmax 12 mm one-way.  The freeze writes throat 395 mm,
    // cut-off 50.7 Hz, length 1600 mm, mouth 2.39 m2 (the 1600 mm depth budget).
    ts_fs_hz: '35', ts_qes: '0.41', ts_qms: '8',
    ts_vas_l: '175', ts_sd_cm2: '1210', ts_re_ohm: '5.3',
    Xmax: '12', xmax_convention: 'one-way',
    thermal_power_w: '1000', min_safe_impedance_ohm: '4',
    f_min_hz: '35', f_max_hz: '160',
    spl_continuous_db: '105', measurement_distance_m: '1',
    max_width_mm: '1200', max_height_mm: '2000', max_depth_mm: '1600',
    max_mass_kg: '80', method: 'plywood'
  };
  // The shipped definition the 3-D check can solve: CI builds what is in the
  // repository, and a brief-frozen horn lives in .hornflow/, which is not.
  var EXAMPLE_DEFINITION = 'horn_jbl_1200b.yaml';
  // The second design: the same horn cut lower.  The flare then reaches a
  // smaller mouth (1.28 m2) - the compare says what that costs.
  var SECOND_CUTOFF_HZ = 40;

  function view() { return window.HornflowView || {}; }
  function byId(id) { return document.getElementById(id); }
  function noteText() { return ((byId('app-note') || {}).textContent || ''); }

  function waitFor(check, timeoutMs) {
    var until = Date.now() + (timeoutMs || 120000);
    return new Promise(function (resolve, reject) {
      (function step() {
        var value = null;
        try { value = check(); } catch (e) { value = null; }
        if (value) { resolve(value); return; }
        if (Date.now() > until) { reject(new Error('timed out')); return; }
        window.setTimeout(step, 250);
      }());
    });
  }

  // The pipeline ran (or the variant, or the example): wait for it, then for the
  // page to have the new run's view.
  function waitRun(previousId) {
    var until = Date.now() + 240000;
    return new Promise(function (resolve, reject) {
      (function step() {
        fetch('/api/progress').then(function (r) { return r.json(); })
          .then(function (p) {
            var done = p.state === 'done' || p.state === 'failed';
            if (done && p.run_id && p.run_id !== previousId) {
              if (window.HornflowPoll) { window.HornflowPoll(true); }
              waitFor(function () {
                var v = window.HornflowView || {};
                return (v.live || {}).state !== 'running'
                  && (v.run || {}).run_id === p.run_id;
              }, 30000).then(function () { resolve(p.run_id); }, reject);
              return;
            }
            if (Date.now() > until) {
              reject(new Error('the run did not finish')); return;
            }
            window.setTimeout(step, 700);
          }).catch(reject);
      }());
    });
  }

  function openStage(stageId) {
    var head = byId('acc-h-' + stageId);
    if (head && head.getAttribute('aria-expanded') !== 'true') { head.click(); }
  }

  function fill(values) {
    Object.keys(values).forEach(function (key) {
      var input = byId('f-' + key);
      if (!input) { return; }
      input.value = values[key];
      input.dispatchEvent(new Event('change', { bubbles: true }));
    });
  }

  function pick(keys) {
    var out = {};
    keys.forEach(function (key) { out[key] = ANSWERS[key]; });
    return out;
  }

  function buttonIn(scope, text) {
    var root = document.querySelector(scope) || document;
    var buttons = Array.prototype.slice.call(root.querySelectorAll('button'));
    return buttons.filter(function (b) {
      return !b.disabled && b.textContent.indexOf(text) !== -1;
    })[0] || null;
  }

  function clickButton(scope, text) {
    var found = buttonIn(scope, text);
    if (!found) { throw new Error('no enabled "' + text + '" button'); }
    found.click();
  }

  // Click the tab itself rather than calling the switcher: a click also remembers
  // it in the URL and the store, and without that the next applied view put the
  // tab the address named back over the one the step had chosen.
  function tab(name) {
    var btn = byId('tab-' + name);
    if (btn) { btn.click(); return; }
    if (window.HornflowTabs) { window.HornflowTabs.activate(name); }
  }

  // What the two runs of the tour are called, once they exist: the Diary rows
  // are picked by run id, never by their order on the page.
  var runs = { first: null, second: null };
  var STEPS = [];

  STEPS.push(
    {
      target: '#tabs',
      title: 'A horn in one pass',
      text: 'HornFlow turns a speaker\u2019s data and a size limit into a horn: a 1-D '
            + 'model in seconds with its checks and build plans, and a 3-D check in '
            + 'GitHub when you ask for one. The tour types one speaker\u2019s answers, '
            + 'runs two designs of that horn and opens the comparison. Press Next: '
            + 'each step says what it does before it does it.',
      act: function () { tab('workflow'); }
    },
    {
      target: '#f-deployment',
      title: 'What it is for, and where it stands',
      text: 'A corner loads a horn\u2019s mouth more than free air does, and that '
            + 'changes the whole design. The tour answers: a club subwoofer in a '
            + 'corner, standing upright.',
      act: function () {
        openStage('project_deployment');
        fill(pick(['deployment', 'boundary', 'operating_orientation',
                   'transport_orientation']));
      }
    },
    {
      target: '#f-model',
      title: 'The speaker',
      text: 'Manufacturer, model and where the numbers come from. A model with a '
            + 'file in params/drivers/ uses that measured file; this one, a B&C '
            + '18TBW100, has none, so the next step takes the six numbers off its '
            + 'data sheet.',
      act: function () {
        openStage('driver_provenance');
        fill(pick(['manufacturer', 'model', 'data_source', 'ts_set']));
      }
    },
    {
      target: '#f-ts_fs_hz',
      title: 'The six numbers a data sheet gives',
      text: 'Fs 35 Hz, Qes 0.41, Qms 8, Vas 175 L, Sd 1210 cm\u00b2, Re 5.3 \u03a9: '
            + 'together they are the speaker model (moving mass, compliance, loss '
            + 'and motor force follow from them). All six, or none: without them a '
            + 'model that has no driver file is refused, and the note names what '
            + 'is missing.',
      act: function () {
        fill(pick(['ts_fs_hz', 'ts_qes', 'ts_qms', 'ts_vas_l', 'ts_sd_cm2',
                   'ts_re_ohm']));
      }
    },
    {
      target: '#f-Xmax',
      title: 'The limits that protect the speaker',
      text: 'Xmax is how far the cone may travel one way, 12 mm here; the '
            + 'convention says whether the sheet quotes one-way or peak-to-peak. '
            + 'The thermal rating and the amplifier\u2019s minimum impedance feed '
            + 'the other two safety checks.',
      act: function () {
        openStage('safety_limits');
        fill(pick(['Xmax', 'xmax_convention', 'thermal_power_w',
                   'min_safe_impedance_ohm']));
      }
    },
    {
      target: '#f-f_min_hz',
      title: 'The band you need',
      text: '35 to 160 Hz, 105 dB at 1 m. The 1-D model reports its mean level and '
            + 'its variation inside this band, and the gates compare it with the '
            + 'limits above.',
      act: function () {
        openStage('acoustic_target');
        fill(pick(['f_min_hz', 'f_max_hz', 'spl_continuous_db',
                   'measurement_distance_m']));
      }
    },
    {
      target: '#f-max_depth_mm',
      title: 'The box it has to fit',
      text: '1200 x 2000 x 1600 mm, 80 kg, cut from plywood. The depth is the '
            + 'outside of the finished horn: the freeze sizes the horn to it (the '
            + 'cut-off is the lowest that reaches the mouth rule inside this depth, '
            + 'then throat, length and mouth follow), and the fold check refuses '
            + 'any bend that would stick out further.',
      act: function () {
        openStage('envelope_manufacturing');
        fill(pick(['max_width_mm', 'max_height_mm', 'max_depth_mm',
                   'max_mass_kg', 'method']));
      }
    }
  );
  STEPS.push(
    {
      target: '.brief-actions',
      title: 'Save the draft',
      text: 'Save draft keeps what you typed. Nothing has been calculated yet: '
            + 'the answers are checked as they are saved, and a value that does '
            + 'not fit its range comes back named.',
      act: function () {
        clickButton('.brief-actions', 'Save draft');
        return waitFor(function () {
          return noteText().indexOf('Draft saved') !== -1
            || noteText().indexOf('failed') !== -1;
        }, 20000);
      }
    },
    {
      target: '.brief-actions',
      title: 'Freeze the brief',
      text: 'Freeze writes the definition file the pipeline loads: the throat from '
            + 'this speaker\u2019s cone (1.00 x Sd, 395 mm), the cut-off, length and '
            + 'mouth from the depth budget (k*rm = 0.81: 50.7 Hz, 1600 mm, 2.39 m\u00b2), '
            + 'and the rear chamber the base driver carried (with a warning that '
            + 'says so). It refuses while a required answer is '
            + 'missing, or when a model without a driver file has fewer than six '
            + 'T/S numbers.',
      act: function () {
        var base = byId('f-base');
        if (base) {
          base.value = EXAMPLE_DEFINITION;
          base.dispatchEvent(new Event('change', { bubbles: true }));
        }
        return waitFor(function () {
          return !!buttonIn('.brief-actions', 'Freeze brief');
        }, 10000).then(function () {
          clickButton('.brief-actions', 'Freeze brief');
          return waitFor(function () {
            return noteText().indexOf('Brief frozen') !== -1
              || noteText().indexOf('refused') !== -1;
          }, 20000);
        });
      }
    },
    {
      target: '.run-btns',
      title: 'Start the run',
      text: 'The pipeline runs here, in a few seconds: the gate checks, the folded '
            + 'layouts, the portable build, the report and this page. The 395 mm '
            + 'throat is wider than the 256 mm print bed, so the printed-ring build '
            + 'is skipped with a warning ("make this part from plywood") and the run '
            + 'still finishes. Next presses Start run and waits for it to end.',
      act: function () {
        clickButton('.run-btns', 'Start run');
        return waitRun(((view().run || {}).run_id) || null)
          .then(function (runId) { runs.first = runId; });
      }
    },
    {
      target: '[data-key="target.fc"]',
      title: 'Design 2: the same horn, cut lower',
      text: 'The Bench tunes a finished run. Moving the cut-off from 50.7 Hz to '
            + '40 Hz changes the flare, and with the same throat and length the '
            + 'mouth it reaches gets smaller (about 1.28 m\u00b2). Next switches to '
            + 'the Bench and sets 40 Hz; the curve previews live.',
      act: function () {
        tab('bench');
        return waitFor(function () {
          var slider = document.querySelector('[data-key="target.fc"] input');
          if (!slider) { return false; }
          slider.value = String(SECOND_CUTOFF_HZ);
          slider.dispatchEvent(new Event('input', { bubbles: true }));
          return true;
        }, 20000);
      }
    },
    {
      target: '.bench-actions',
      title: 'Save design 2 as its own run',
      text: 'Every design is its own run: nothing is overwritten and both stay in '
            + 'the Diary. Next presses Save as new run and waits for the new run.',
      act: function () {
        clickButton('.bench-actions', 'Save as new run');
        return waitRun(runs.first).then(function (runId) { runs.second = runId; });
      }
    },
    {
      target: '#tab-diary',
      title: 'Compare the two designs',
      text: 'The Diary keeps every run. Next opens it and picks the two: A the '
            + 'horn at 50.7 Hz (2.39 m\u00b2 mouth), B the same horn at 40 Hz (1.28 m\u00b2).',
      act: function () {
        tab('diary');
        return waitFor(function () {
          return document.querySelector('[data-run="' + runs.first + '"] [data-pick="a"]')
            && document.querySelector('[data-run="' + runs.second + '"] [data-pick="b"]');
        }, 30000).then(function () {
          document.querySelector('[data-run="' + runs.first + '"] [data-pick="a"]').click();
          document.querySelector('[data-run="' + runs.second + '"] [data-pick="b"]').click();
          return waitFor(function () {
            return !!document.querySelector('[data-compare="card"]');
          }, 30000);
        });
      }
    }
  );

  STEPS.push(
    {
      target: '[data-compare="card"]',
      title: 'What the comparison says',
      text: 'Mean level and variation are each run\u2019s own 1-D model, at one drive '
            + 'and one distance. The build differences: mass 74.8 kg against 63.2 kg, '
            + 'outside 1993 mm against 1636 mm, mouth 2.39 m\u00b2 against 1.28 m\u00b2 '
            + '(4 panels each, the same 1.60 m path). The two mouths differ (1.28 and 2.39 m\u00b2), '
            + 'so the 1-D model shows both levels and names no winner on them: a '
            + 'bigger mouth radiates differently, and only a 3-D solve can judge '
            + 'that. The rows under "What differs" are the comparison to act on.',
      act: null
    },
    {
      target: '#tab-sound',
      title: 'The 3-D check runs in GitHub',
      text: 'The 3-D solve runs in GitHub Actions with your gh login: 32 points, a '
            + 'few minutes. It can only build a design that is in the repository, '
            + 'and the horn this brief froze lives in .hornflow/, which is not in '
            + 'it. So for the 3-D demonstration the tour starts the shipped JBL '
            + 'example horn, which is in params/.',
      act: function () {
        var before = ((view().run || {}).run_id) || null;
        return window.HornflowDom.post('/api/run', { definition: EXAMPLE_DEFINITION })
          .then(function () {
            if (window.HornflowPoll) { window.HornflowPoll(true); }
            return waitRun(before);
          });
      }
    },
    {
      target: '[data-sound-check]',
      title: 'Press "Run the 3-D check"',
      text: 'In the Sound tab, "Run the 3-D check" solves this run\u2019s design in '
            + 'CI; "Run the JBL mouth example" solves the fixed three-mouth '
            + 'example. The page asks you to confirm, then shows the GitHub run. '
            + 'The tour does not press it for you: it spends CI minutes.',
      act: function () {
        tab('sound');
        return waitFor(function () {
          return !!document.querySelector('[data-sound-check]');
        }, 20000);
      }
    },
    {
      target: '[data-check3d="state"]',
      title: 'When the result lands',
      text: 'The host downloads the artifact and merges it into this run: the '
            + 'Sound tab then carries the 3-D ground comparison, the field from '
            + 'above and the event figures, all with their conditions. The Viewer '
            + 'stays geometry: it shows the horn the run is, not its sound.',
      act: null
    },
    {
      target: '#header',
      title: 'That is the tour',
      text: 'Workflow: the answers, their checks and the verdict. Bench: tune and '
            + 'compare curves. Diary: runs and their comparison. Build: cut lists '
            + 'and parts. Sound: the 3-D results. Press Close or Esc to leave the '
            + 'tour.',
      act: null
    }
  );


  // ---------------------------------------------------------------- the card
  var state = { open: false, index: 0, busy: false, failed: false,
                target: null, timer: null };
  var card = null;
  var parts = null;

  function buildCard() {
    parts = {};
    parts.step = el('p', { class: 'tour-step', 'data-tour': 'step' });
    parts.title = el('h2', { class: 'tour-title', id: 'tour-title', 'data-tour': 'title' });
    parts.text = el('p', { class: 'tour-text', 'data-tour': 'text' });
    parts.back = el('button', { type: 'button', class: 'btn', 'data-tour': 'back',
                                text: 'Back' });
    parts.next = el('button', { type: 'button', class: 'btn primary', 'data-tour': 'next',
                                text: 'Next' });
    parts.close = el('button', { type: 'button', class: 'btn', 'data-tour': 'close',
                                 text: 'Close' });
    parts.back.addEventListener('click', function () {
      if (!state.busy) { enter(state.index - 1); }
    });
    parts.next.addEventListener('click', function () {
      if (state.busy) { return; }
      if (state.failed) { state.failed = false; enter(state.index); return; }
      enter(state.index + 1);
    });
    parts.close.addEventListener('click', close);
    card = el('section', { class: 'tour-card', role: 'dialog', 'aria-modal': 'false',
                           'aria-labelledby': 'tour-title', 'data-tour': 'card' },
              [parts.step, parts.title, parts.text,
               el('div', { class: 'tour-actions' },
                  [parts.back, parts.next, parts.close])]);
  }

  function clearTarget() {
    if (state.target && state.target.classList) {
      state.target.classList.remove('tour-target');
    }
    state.target = null;
  }

  // The control a step is about; a form field is outlined with its label, and a
  // field in a closed stage has that stage opened first.
  function resolve(selector) {
    var node = document.querySelector(selector);
    if (!node) { return null; }
    var body = node.closest ? node.closest('.acc-body') : null;
    if (body && body.hidden) {
      var head = byId(String(body.id || '').replace(/^acc-b-/, 'acc-h-'));
      if (head) { head.click(); }
    }
    if (node.classList && node.classList.contains('finput') && node.closest('.field')) {
      node = node.closest('.field');
    }
    return node;
  }

  function mark(scroll) {
    if (!state.open || !parts) { return; }
    var node = resolve(STEPS[state.index].target);
    if (node === state.target) { return; }
    clearTarget();
    if (!node) { return; }
    state.target = node;
    node.classList.add('tour-target');
    if (scroll && node.scrollIntoView) {
      node.scrollIntoView({ block: 'center', behavior: 'smooth' });
    }
  }

  function paint() {
    var step = STEPS[state.index];
    parts.step.textContent = 'Step ' + (state.index + 1) + ' of ' + STEPS.length;
    parts.title.textContent = step.title;
    parts.text.textContent = step.text;
    parts.back.disabled = state.busy || state.index === 0;
    parts.next.disabled = state.busy;
    parts.next.textContent = state.busy ? 'Working\u2026'
      : (state.index === STEPS.length - 1 ? 'Done' : 'Next');
  }

  function enter(index) {
    if (!state.open || !parts || state.busy) { return; }
    if (index >= STEPS.length) { close(); return; }
    if (index < 0) { return; }
    state.index = index;
    state.busy = true;
    clearTarget();
    paint();
    var step = STEPS[index];
    var done = null;
    try { done = step.act ? step.act() : null; } catch (err) { done = Promise.reject(err); }
    Promise.resolve(done).then(function () {
      state.busy = false;
      if (!parts) { return; }
      paint();
      mark(true);
      parts.next.focus();
    }, function (err) {
      state.busy = false;
      state.failed = true;
      if (!parts) { return; }
      paint();
      parts.text.textContent = 'That step did not finish: '
        + (err && err.message ? err.message : String(err))
        + '. Fix it on the page, then press Retry.';
      parts.next.textContent = 'Retry';
      parts.next.disabled = false;
    });
  }

  function close() {
    state.open = false;
    if (state.timer) { window.clearInterval(state.timer); state.timer = null; }
    clearTarget();
    if (card && card.parentNode) { card.parentNode.removeChild(card); }
    card = null;
    parts = null;
    var btn = byId('tour-start');
    if (btn) { btn.focus(); }
  }

  function start() {
    if (state.open) { return; }
    buildCard();
    document.body.appendChild(card);
    state.open = true;
    if ((window.HornflowView || {}).host !== 'local') {
      parts.step.textContent = 'Tutorial';
      parts.title.textContent = 'The tutorial needs the local host';
      parts.text.textContent = 'This page is a saved snapshot: the tutorial fills '
        + 'the form and runs the pipeline, which only the local host does. Start '
        + 'it with python3 -m hornflow.app and open the tutorial again.';
      parts.back.hidden = true;
      parts.next.hidden = true;
      parts.close.focus();
      return;
    }
    state.index = 0;
    state.failed = false;
    state.timer = window.setInterval(function () { mark(false); }, 300);
    enter(0);
  }

  function boot() {
    var btn = byId('tour-start');
    if (btn) { btn.addEventListener('click', start); }
    if (/(^|[?&])tour=1(&|$)/.test(window.location.search || '')) {
      window.setTimeout(start, 600);
    }
  }

  window.HornflowTour = { start: start, close: close, steps: STEPS.length };
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
}());

