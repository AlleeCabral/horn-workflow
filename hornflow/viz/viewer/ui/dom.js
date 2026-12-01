/* The three helpers every page script needs, in one place (plan task 0.6).
 *
 * `el` builds an element with text/attributes and children; `fmt` prints a
 * number for reading, with "n/a" for a value that does not exist; `post` sends
 * JSON and turns a refused answer into an Error that carries the model's code
 * and field.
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

  window.HornflowDom = { el: el, fmt: fmt, post: post };
}());
