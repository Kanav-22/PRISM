/* theme.js - PRISM_BEST live theme switcher.
 *
 * The whole look is driven by tokens.css via a single attribute on <html>:
 *     data-theme="blueprint"  (default, engineering drafting look)
 *     data-theme="clinical"   (the original clean clinical light look)
 *
 * This module:
 *   - renders a small switcher into the footer,
 *   - persists the choice to localStorage ('prism-theme'),
 *   - dispatches a 'prism:theme' event so chart modules (which bake colors at
 *     draw time) can re-render with the new palette.
 *
 * Adding a third theme later = add a token block in tokens.css and a button
 * label in THEMES below. Nothing else changes. ASCII-only; createElement only.
 */
(function () {
  'use strict';

  var STORAGE_KEY = 'prism-theme';
  var DEFAULT = 'blueprint';
  var THEMES = [
    { id: 'blueprint', label: 'Blueprint' },
    { id: 'clinical',  label: 'Clinical' }
  ];

  function isKnown(id) {
    for (var i = 0; i < THEMES.length; i++) {
      if (THEMES[i].id === id) { return true; }
    }
    return false;
  }

  function current() {
    var t = document.documentElement.getAttribute('data-theme');
    return isKnown(t) ? t : DEFAULT;
  }

  function save(id) {
    try { localStorage.setItem(STORAGE_KEY, id); } catch (e) { /* ignore */ }
  }

  function apply(id, opts) {
    if (!isKnown(id)) { id = DEFAULT; }
    document.documentElement.setAttribute('data-theme', id);
    save(id);
    updateActive(id);
    // Notify chart modules to re-draw with the new token colors.
    var quiet = opts && opts.quiet;
    if (!quiet) {
      try {
        window.dispatchEvent(new CustomEvent('prism:theme', { detail: { theme: id } }));
      } catch (e) {
        // Older browsers: fall back to a plain Event with a property.
        try {
          var ev = document.createEvent('Event');
          ev.initEvent('prism:theme', true, true);
          ev.detail = { theme: id };
          window.dispatchEvent(ev);
        } catch (e2) { /* give up quietly */ }
      }
    }
  }

  var buttons = {};

  function updateActive(id) {
    for (var key in buttons) {
      if (Object.prototype.hasOwnProperty.call(buttons, key)) {
        var btn = buttons[key];
        if (key === id) {
          btn.classList.add('is-active');
          btn.setAttribute('aria-pressed', 'true');
        } else {
          btn.classList.remove('is-active');
          btn.setAttribute('aria-pressed', 'false');
        }
      }
    }
  }

  function build() {
    var footer = document.querySelector('.app-footer');
    if (!footer) { return; }

    var wrap = document.createElement('div');
    wrap.className = 'theme-switch';
    wrap.setAttribute('role', 'group');
    wrap.setAttribute('aria-label', 'Visual theme');

    var label = document.createElement('span');
    label.className = 'ts-label';
    label.textContent = 'Theme';
    wrap.appendChild(label);

    THEMES.forEach(function (t) {
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.textContent = t.label;
      btn.setAttribute('data-theme-id', t.id);
      btn.addEventListener('click', function () { apply(t.id); });
      buttons[t.id] = btn;
      wrap.appendChild(btn);
    });

    footer.appendChild(wrap);
    updateActive(current());
  }

  function init() {
    // The head script already applied any saved theme; just build the control
    // and sync the active button to whatever is live.
    build();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }

  window.PrismTheme = {
    set: function (id) { apply(id); },
    get: current
  };
}());
