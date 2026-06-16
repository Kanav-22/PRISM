/* anim.js - PRISM_BEST tasteful motion layer.
 *
 * Exposes window.PrismAnim with:
 *   - onReport(): staggered card reveal + health-value count-up + ring fill, run
 *     after render.js populates a report.
 *   - an init on DOMContentLoaded that gently reveals the header and upload card.
 *
 * Rules:
 *   - Respect prefers-reduced-motion: reduce -> skip animation, set final values.
 *   - Animate only transform/opacity/--pct/text content. No layout-thrashing.
 *   - Durations ~300-700ms; CSS owns easing via var(--ease) on .will-reveal /
 *     .health-ring transitions; this file just toggles classes and rAF-drives
 *     numeric/property values that CSS cannot tween on its own (older browsers
 *     without @property still get a smooth result because the value is set in
 *     small steps).
 */
(function () {
  'use strict';

  function prefersReducedMotion() {
    return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  }

  /* ---------------------------------------------------------------------
   * Generic reveal: adds .will-reveal (opacity:0, translateY) then flips
   * .is-revealed on the next frame(s), staggered by index. CSS handles the
   * actual transition (opacity + transform), so this just orchestrates timing.
   * ------------------------------------------------------------------- */
  function reveal(elements, opts) {
    var settings = opts || {};
    var stagger = typeof settings.stagger === 'number' ? settings.stagger : 70;
    var startDelay = typeof settings.delay === 'number' ? settings.delay : 0;

    var els = [];
    for (var i = 0; i < elements.length; i++) {
      if (elements[i]) els.push(elements[i]);
    }
    if (!els.length) return;

    if (prefersReducedMotion()) {
      els.forEach(function (el) {
        el.classList.remove('will-reveal');
        el.classList.add('is-revealed');
      });
      return;
    }

    els.forEach(function (el) {
      el.classList.add('will-reveal');
      el.classList.remove('is-revealed');
    });

    // Force a layout flush so the initial (hidden) state is committed before
    // we flip to revealed -- otherwise the browser may coalesce both states
    // and skip the transition entirely.
    // eslint-disable-next-line no-unused-expressions
    els[0].offsetHeight;

    els.forEach(function (el, idx) {
      var delay = startDelay + idx * stagger;
      window.setTimeout(function () {
        window.requestAnimationFrame(function () {
          el.classList.add('is-revealed');
        });
      }, delay);
    });
  }

  /* ---------------------------------------------------------------------
   * Count-up for #health-value. Reads the numeric target from the element's
   * own text (rendered by render.js) or from #health-ring[data-target], and
   * animates 0 -> target over ~700ms with requestAnimationFrame, easing with
   * the same curve PRISM uses elsewhere (a cubic ease-out approximation).
   * ------------------------------------------------------------------- */
  function easeOutCubic(t) {
    return 1 - Math.pow(1 - t, 3);
  }

  function readTarget(ring, valueEl) {
    var raw = null;
    if (ring && ring.hasAttribute('data-target')) {
      raw = ring.getAttribute('data-target');
    } else if (valueEl) {
      raw = valueEl.textContent;
    }
    if (raw == null) return null;
    var n = parseFloat(String(raw).replace(/[^0-9.\-]/g, ''));
    return isNaN(n) ? null : n;
  }

  function countUpHealth(ring, valueEl, duration) {
    if (!valueEl) return;
    var target = readTarget(ring, valueEl);
    if (target == null) return;

    // Preserve the original suffix/format (e.g. "84" vs "84%") so the count-up
    // lands on exactly the same string render.js produced.
    var original = valueEl.textContent || '';
    var match = original.match(/-?[0-9]*\.?[0-9]+/);
    var prefix = match ? original.slice(0, match.index) : '';
    var suffix = match ? original.slice(match.index + match[0].length) : original;
    var decimals = (match && match[0].indexOf('.') !== -1) ? match[0].split('.')[1].length : 0;

    if (prefersReducedMotion()) {
      valueEl.textContent = prefix + target.toFixed(decimals) + suffix;
      return;
    }

    var dur = typeof duration === 'number' ? duration : 700;
    var start = null;

    function frame(ts) {
      if (start === null) start = ts;
      var elapsed = ts - start;
      var t = Math.min(1, elapsed / dur);
      var eased = easeOutCubic(t);
      var current = target * eased;
      valueEl.textContent = prefix + current.toFixed(decimals) + suffix;
      if (t < 1) {
        window.requestAnimationFrame(frame);
      } else {
        valueEl.textContent = prefix + target.toFixed(decimals) + suffix;
      }
    }

    window.requestAnimationFrame(frame);
  }

  /* ---------------------------------------------------------------------
   * Health ring fill: the ring's conic-gradient is driven by the --pct custom
   * property (0-100). We set it to 0, force a flush, then set it to the
   * target so the CSS `transition: --pct ...` (with @property where supported)
   * animates the arc. As a fallback for browsers without @property support,
   * we also step the value via rAF so the arc still sweeps smoothly.
   * ------------------------------------------------------------------- */
  function supportsAnimatablePct() {
    try {
      return !!(window.CSS && CSS.supports && CSS.supports('(--pct: 0)') &&
        CSS.supports('@property --pct { syntax: "<number>"; inherits: true; initial-value: 0; }'));
    } catch (e) {
      return false;
    }
  }

  function animateRing(ring, duration) {
    if (!ring) return;
    var target = readTarget(ring, ring.querySelector('.health-value'));
    if (target == null) target = 0;
    target = Math.max(0, Math.min(100, target));

    if (prefersReducedMotion()) {
      ring.style.setProperty('--pct', String(target));
      return;
    }

    var dur = typeof duration === 'number' ? duration : 700;

    if (supportsAnimatablePct()) {
      // Let the CSS transition do the work: 0 -> target.
      ring.style.setProperty('--pct', '0');
      // eslint-disable-next-line no-unused-expressions
      ring.offsetHeight;
      window.requestAnimationFrame(function () {
        ring.style.setProperty('--pct', String(target));
      });
      return;
    }

    // Fallback: step the custom property manually with rAF so the arc still
    // sweeps in browsers that cannot transition custom properties natively.
    ring.style.setProperty('--pct', '0');
    var start = null;

    function frame(ts) {
      if (start === null) start = ts;
      var elapsed = ts - start;
      var t = Math.min(1, elapsed / dur);
      var eased = easeOutCubic(t);
      ring.style.setProperty('--pct', String(target * eased));
      if (t < 1) {
        window.requestAnimationFrame(frame);
      } else {
        ring.style.setProperty('--pct', String(target));
      }
    }

    window.requestAnimationFrame(frame);
  }

  /* ---------------------------------------------------------------------
   * Public: onReport() -- called by render.js (or main.js) right after the
   * report DOM has been populated with live numbers.
   * ------------------------------------------------------------------- */
  function onReport() {
    var report = document.getElementById('report');
    if (!report) return;

    var cards = report.querySelectorAll('.card');
    reveal(cards, { stagger: 60, delay: 0 });

    var ring = document.getElementById('health-ring');
    var valueEl = document.getElementById('health-value');
    countUpHealth(ring, valueEl, 700);
    animateRing(ring, 700);
  }

  /* ---------------------------------------------------------------------
   * First-load init: gentle reveal of the header and the upload card so the
   * page does not feel static the instant it loads.
   * ------------------------------------------------------------------- */
  function initialReveal() {
    var header = document.getElementById('app-header');
    var uploadCard = document.getElementById('upload-card');
    reveal([header, uploadCard], { stagger: 90, delay: 30 });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initialReveal);
  } else {
    initialReveal();
  }

  window.PrismAnim = {
    onReport: onReport
  };
})();
