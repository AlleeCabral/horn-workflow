/* The skeleton horn's colours in the Viewer (HORN-221, mockup 11).
 *
 * The 3-D scene draws one part per section (`skeleton-part-0` to
 * `-5`) and a strap round every joint, the mouth's included.  This file names
 * them where a person reads them: the eight colours with the span each covers,
 * and the two toggles the mockup asks for.  Every word and every span is the view
 * model's (`viewer.colours`); this file only prints them, flips a part's colour
 * and hides the straps.  A run written before the skeleton block has no
 * `colours`, and the panel stays exactly as it was.
 *
 * The camera is not touched: the Orbit controls, the drag and the zoom are the
 * page's own, and the parts are only meshes in the scene it already draws.
 */
(function () {
  'use strict';

  var el = window.HornflowDom.el;

  var PART_PREFIX = 'skeleton-part-';
  var STRAP_PREFIXES = ['skeleton-strap-', 'skeleton-mouth-strap'];

  // The colour each part was drawn with, so the toggle can put it back.
  var original = {};

  function embeddedView() {
    var node = document.getElementById('app_view');
    try {
      return JSON.parse((node && node.textContent ? node.textContent.trim() : '') || '{}');
    } catch (e) {
      return {};
    }
  }

  function sceneOf() {
    var s3d = window.HornflowScene3D;
    return (s3d && s3d.scene) ? s3d : null;
  }

  function meshes(wanted) {
    var s3d = sceneOf();
    var found = [];
    if (!s3d) { return found; }
    s3d.scene.traverse(function (node) {
      if (node.name && wanted(node.name)) { found.push(node); }
    });
    return found;
  }

  function parts() {
    return meshes(function (name) { return name.indexOf(PART_PREFIX) === 0; });
  }

  function straps() {
    return meshes(function (name) {
      return STRAP_PREFIXES.some(function (prefix) {
        return name.indexOf(prefix) === 0;
      });
    });
  }

  // The plain shape is the page's own text colour token, never a literal here:
  // a colour belongs in the token block of app.css.
  function plainColourHex() {
    var s3d = sceneOf();
    var css = getComputedStyle(document.documentElement)
      .getPropertyValue('--text').trim();
    return new s3d.THREE.Color(css).getHex();
  }

  function paintParts(on) {
    var plain = on ? null : plainColourHex();
    parts().forEach(function (mesh) {
      if (!mesh.material || !mesh.material.color) { return; }
      if (original[mesh.name] === undefined) {
        original[mesh.name] = mesh.material.color.getHex();
      }
      mesh.material.color.setHex(on ? original[mesh.name] : plain);
      mesh.material.needsUpdate = true;
    });
  }

  function showStraps(on) {
    straps().forEach(function (mesh) { mesh.visible = on; });
  }

  function apply(key, on) {
    if (key === 'colours') { paintParts(on); }
    if (key === 'straps') { showStraps(on); }
  }

  function render(colours) {
    var panel = document.getElementById('panel');
    if (!panel || !colours || !colours.rows || !colours.rows.length) { return; }
    var old = document.getElementById('colours');
    if (old && old.parentNode) { old.parentNode.removeChild(old); }
    var box = el('section', { id: 'colours', class: 'colours',
                              'data-colours': 'card' }, []);
    box.appendChild(el('h2', { text: colours.title || 'Colours' }));
    if (colours.note) {
      box.appendChild(el('p', { class: 'note muted', text: colours.note }));
    }
    colours.rows.forEach(function (row) {
      box.appendChild(el('div', { class: 'colours-row', 'data-colour': row.key }, [
        el('span', { class: 'swatch swatch-' + (row.swatch || row.key) }),
        el('span', { class: 'label', text: row.label || '' }),
        el('span', { class: 'detail muted', text: row.detail || '' })
      ]));
    });
    // The Viewer's own panel shows the two toggles under its Show heading (mockup
    // 06b); the legend keeps the rows and the spans, and the toggles are not drawn
    // twice for one switch (HORN-221).
    var owned = document.getElementById('skeleton-panel');
    if (owned) { box.appendChild(el('hr')); }
    (owned ? [] : (colours.toggles || [])).forEach(function (toggle) {
      var input = el('input', { type: 'checkbox' });
      input.checked = toggle.on !== false;
      input.addEventListener('change', function () {
        apply(toggle.key, input.checked);
      });
      box.appendChild(el('label', { class: 'colours-toggle',
                                    'data-toggle': toggle.key }, [
        input, el('span', { text: toggle.label || '' })]));
    });
    // The per-mesh Layers list said what the legend now says better: one line per
    // part, in its colour, with the span.  The scene's own part count goes with it.
    // They stay in the markup for a run with no colours (mockup 11).
    var layers = document.getElementById('layers');
    if (layers) { layers.hidden = true; }
    var meta = document.getElementById('meta');
    if (meta) { meta.hidden = true; }
    // The legend sits after the selected section's panel, so the panel's own cards
    // are the first thing a reader meets (mockup 06b).
    if (layers && layers.parentNode === panel) {
      panel.insertBefore(box, layers);
    } else {
      var heading = panel.querySelector('h1');
      if (heading && heading.parentNode === panel) {
        panel.insertBefore(box, heading.nextSibling);
      } else {
        panel.insertBefore(box, panel.firstChild);
      }
    }
    finish(box);
  }

  function finish(box) {
    var panel = document.getElementById('panel');
    // A run change re-mounts the scene with the colours already in the GLB, so
    // the page's own default (both toggles on) is what it starts from again.
    paintParts(true);
    showStraps(true);
  }

  function boot() {
    render(((embeddedView() || {}).viewer || {}).colours);
  }

  // The toggles are the scene's one switch: the Viewer's own panel and the legend
  // both flip the same part colours and the same frames (HORN-221).
  window.HornflowColours = { apply: apply };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
}());
