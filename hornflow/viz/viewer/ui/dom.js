/* The helpers every page script needs, in one place (plan task 0.6).
 *
 * `el` builds an element with text/attributes and children; `fmt` prints a
 * number for reading, with "n/a" for a value that does not exist; `post` sends
 * JSON and turns a refused answer into an Error that carries the model's code
 * and field; `tiles` is the headline-tile renderer Bench and Diary share.
 */
(function () {
  'use strict';

  function el(tag, attrs, kids) {
    var node = document.createElement(tag), key, i;
    for (key in (attrs || {})) {
      if (Object.prototype.hasOwnProperty.call(attrs, key)) {
        if (key === 'text') { node.textContent = attrs[key]; }
        else { node.setAttribute(key, attrs[key]); }
      }
    }
    for (i = 0; i < (kids || []).length; i += 1) {
      if (kids[i]) { node.appendChild(kids[i]); }
    }
    return node;
  }

  function fmt(v, digits) {
    if (v === null || v === undefined || v !== v) { return 'n/a'; }
    return Number(v).toFixed(digits === undefined ? 1 : digits);
  }

  function post(path, body) {
    return fetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body || {})
    }).then(function (r) {
      return r.json().then(function (j) {
        if (!r.ok) {
          var err = (j && j.error) || {};
          var e = new Error(err.message || ('HTTP ' + r.status));
          e.code = err.code || null;
          e.field = err.field || null;
          throw e;
        }
        return j;
      });
    });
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

  // One headline tile per model fact.  A value that does not exist says what
  // the model says ("Not run yet") and carries no evidence badge: an unperformed
  // check is not evidence (item 5).
  function tiles(view) {
    var wrap = el('div', { class: 'tiles' });
    ((view || {}).headline || []).forEach(function (item) {
      var missing = item.value === null || item.value === undefined;
      wrap.appendChild(el('div', { class: 'tile' }, [
        el('div', { class: 'tile-label', text: item.label || '' }),
        el('div', { class: 'tile-value', text: missing ? (item.text || 'n/a')
                                                       : fmt(item.value, 1) }),
        missing ? null : el('div', { class: 'tile-unit', text: item.unit || '' }),
        item.badge ? el('span', { class: 'chip ' + evidenceClass(item.evidence),
                                  text: item.badge }) : null,
        el('div', { class: 'muted', text: item.detail || '' })
      ]));
    });
    return wrap;
  }

  window.HornflowDom = { el: el, fmt: fmt, post: post, tiles: tiles,
                         evidenceClass: evidenceClass };
}());
