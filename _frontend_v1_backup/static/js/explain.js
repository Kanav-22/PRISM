/* explain.js - PRISM_BEST Explainability panel (Phase 7b: model vs physics / XAI).
 *
 * Contract:
 *   window.PrismExplain.render(data)   -> fills #explain-content from the /api/explain shape
 *   window.PrismExplain.setLoading(on) -> shows/hides a small "running" message
 *   window.PrismExplain.clear()        -> resets #explain-content to an empty placeholder
 *
 * Wiring (owned by main.js, NOT this file): a click on #explain-btn triggers
 *   PrismExplain.setLoading(true) -> POST /api/explain -> PrismExplain.render(json)
 * (or PrismExplain.render({available:false, note:...}) / clear() on failure/reset).
 * This module only renders into #explain-content; it does not fetch or bind the button.
 *
 * Data shape consumed (see app/static/mock/explain.json):
 *   { available, predicted, confidence, probs:{class:prob}, physics_family, agree (bool),
 *     physics_energy:{outer_race, inner_race, ball_fault},
 *     overlay:[{label, theoretical_hz, peak_hz, amp}],
 *     model_top_freqs:[[hz, importance], ...],
 *     counterfactual:{success, rel_change_pct, top_changed_freqs:[[hz, mag], ...]},
 *     arch, note }
 *
 * Semantic classes for panels.css to style (this module only sets structure/text):
 *   xai-verdict (+ is-agree | is-disagree), xai-row, xai-energy, xai-energy-item,
 *   xai-overlay, xai-overlay-item, xai-freqs, freq-chip, xai-cf, xai-loading, xai-empty
 *
 * ASCII-only console/UI text per project rules. Builds DOM with createElement/textContent
 * only (never innerHTML) so nothing in the data can be interpreted as markup.
 */
(function () {
  'use strict';

  // ---- small DOM helpers (mirrors render.js conventions) -------------------

  function byId(id) {
    return document.getElementById(id);
  }

  function clearEl(el) {
    if (!el) return;
    while (el.firstChild) {
      el.removeChild(el.firstChild);
    }
  }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function fmtNum(num, decimals, fallback) {
    if (num === null || num === undefined || isNaN(num)) {
      return (fallback === undefined ? '--' : fallback);
    }
    return Number(num).toFixed(decimals);
  }

  function fmtPct(frac, decimals) {
    if (frac === null || frac === undefined || isNaN(frac)) return '--';
    return (Number(frac) * 100).toFixed(decimals === undefined ? 1 : decimals) + '%';
  }

  function fmtHz(hz) {
    if (hz === null || hz === undefined || isNaN(hz)) return '--';
    return String(Math.round(Number(hz)));
  }

  function titleCase(s) {
    if (s === null || s === undefined) return '--';
    var str = String(s).replace(/_/g, ' ');
    return str.replace(/\b\w/g, function (c) { return c.toUpperCase(); });
  }

  // ---- placeholder / loading / empty states --------------------------------

  function placeholder() {
    var content = byId('explain-content');
    if (!content) return;
    clearEl(content);
    var p = el('p', 'muted',
      "Run the model check to compare the model's verdict against " +
      'the physics, see whether they AGREE, and reveal which frequencies the model used.');
    content.appendChild(p);
  }

  function clear() {
    placeholder();
  }

  function setLoading(on) {
    var content = byId('explain-content');
    if (!content) return;
    if (!on) return; // caller follows up with render(); nothing to restore here
    clearEl(content);
    var p = el('p', 'muted xai-loading', 'Running model + physics check...');
    content.appendChild(p);
  }

  // ---- section builders -----------------------------------------------------

  function buildVerdict(data) {
    var verdict = el('p', 'xai-verdict');
    if (data.agree) {
      verdict.classList.add('is-agree');
      verdict.textContent = 'MODEL AGREES WITH PHYSICS';
    } else {
      verdict.classList.add('is-disagree');
      verdict.textContent = 'DISAGREEMENT - physics wins (surfaced)';
    }
    return verdict;
  }

  function buildModelVsPhysicsRow(data) {
    var wrap = el('div', 'xai-row');

    var predicted = (data.predicted === undefined || data.predicted === null)
      ? '--' : titleCase(data.predicted);
    var conf = fmtPct(data.confidence, 1);
    wrap.appendChild(el('p', null, 'Model: ' + predicted + ' (' + conf + ')'));

    var physicsFamily = (data.physics_family === undefined || data.physics_family === null)
      ? '--' : titleCase(data.physics_family);
    wrap.appendChild(el('p', null, 'Physics sees: ' + physicsFamily));

    if (data.note) {
      wrap.appendChild(el('p', 'muted xai-note', String(data.note)));
    }

    return wrap;
  }

  function buildEnergy(physicsEnergy) {
    var section = el('div', 'xai-energy');
    section.appendChild(el('h4', 'xai-subhead', 'Physics energy by fault family'));

    var energy = physicsEnergy || {};
    var keys = ['outer_race', 'inner_race', 'ball_fault'];
    var any = false;

    keys.forEach(function (key) {
      var val = energy[key];
      if (val === undefined || val === null) return;
      any = true;
      var item = el('div', 'xai-energy-item');
      item.appendChild(el('span', 'xai-energy-label', titleCase(key)));
      item.appendChild(el('span', 'xai-energy-value', fmtNum(val, 6)));
      section.appendChild(item);
    });

    if (!any) {
      section.appendChild(el('p', 'muted', 'No physics energy data.'));
    }

    return section;
  }

  function buildOverlay(overlay) {
    if (!Array.isArray(overlay) || overlay.length === 0) return null;

    var section = el('div', 'xai-overlay');
    section.appendChild(el('h4', 'xai-subhead', 'Matched fault lines'));

    var list = el('ul', 'xai-overlay-list');
    overlay.forEach(function (o) {
      o = o || {};
      var li = el('li', 'xai-overlay-item');
      var label = (o.label === undefined || o.label === null) ? '--' : String(o.label);
      li.appendChild(el('span', 'xai-overlay-label', label));
      li.appendChild(el('span', 'xai-overlay-vals',
        'theory ' + fmtNum(o.theoretical_hz, 2) + ' Hz vs peak ' + fmtNum(o.peak_hz, 2) + ' Hz'));
      list.appendChild(li);
    });
    section.appendChild(list);

    return section;
  }

  function buildModelFreqs(modelTopFreqs) {
    var section = el('div', 'xai-freqs');
    section.appendChild(el('h4', 'xai-subhead', 'Frequencies the model weighed most'));

    if (!Array.isArray(modelTopFreqs) || modelTopFreqs.length === 0) {
      section.appendChild(el('p', 'muted', 'No model frequency data.'));
      return section;
    }

    var row = el('div', 'xai-freq-row');
    modelTopFreqs.forEach(function (pair) {
      if (!Array.isArray(pair) || pair.length < 1) return;
      var hz = pair[0];
      var chip = el('span', 'freq-chip', fmtHz(hz) + ' Hz');
      row.appendChild(chip);
    });
    section.appendChild(row);

    return section;
  }

  function buildCounterfactual(cf) {
    var section = el('div', 'xai-cf');
    section.appendChild(el('h4', 'xai-subhead', 'Counterfactual'));

    if (!cf) {
      section.appendChild(el('p', 'muted', 'No counterfactual data.'));
      return section;
    }

    var success = cf.success === true ? 'yes' : (cf.success === false ? 'no' : '--');
    var pct = (cf.rel_change_pct === undefined || cf.rel_change_pct === null || isNaN(cf.rel_change_pct))
      ? '--'
      : fmtNum(Math.round(cf.rel_change_pct * 10) / 10, 1);

    var freqList = '--';
    if (Array.isArray(cf.top_changed_freqs) && cf.top_changed_freqs.length > 0) {
      freqList = cf.top_changed_freqs
        .filter(function (pair) { return Array.isArray(pair) && pair.length > 0; })
        .map(function (pair) { return fmtHz(pair[0]); })
        .join(', ');
    }

    var summary = el('p', null,
      'Minimal change to read healthy: ' + success + ', ~' + pct + '% at ' + freqList + ' Hz');
    section.appendChild(summary);
    section.appendChild(el('p', 'muted',
      'Frame: this is what the model would need to change in the spectrum to call this reading healthy.'));

    return section;
  }

  // ---- public render ---------------------------------------------------------

  function render(data) {
    var content = byId('explain-content');
    if (!content) return;
    clearEl(content);

    data = data || {};

    if (data.available === false) {
      var msg = el('p', 'muted xai-empty',
        data.note ? String(data.note) : 'Model check is not available.');
      content.appendChild(msg);
      return;
    }

    content.appendChild(buildVerdict(data));
    content.appendChild(buildModelVsPhysicsRow(data));
    content.appendChild(buildEnergy(data.physics_energy));

    var overlaySection = buildOverlay(data.overlay);
    if (overlaySection) content.appendChild(overlaySection);

    content.appendChild(buildModelFreqs(data.model_top_freqs));
    content.appendChild(buildCounterfactual(data.counterfactual));
  }

  // ---- expose ----------------------------------------------------------------

  window.PrismExplain = {
    render: render,
    setLoading: setLoading,
    clear: clear
  };
}());
