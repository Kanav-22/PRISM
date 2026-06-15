/* render.js - PRISM_BEST report renderer (Phase 7).
 *
 * Contract (see app/index.html header comment):
 *   window.PrismRender.renderReport(report)   -> fills operator+expert+advice, reveals #report
 *   window.PrismRender.setView('operator'|'expert')
 *
 * Report shape consumed (see app/static/mock/report.json):
 *   { verdict, severity, health_index, shaft:{rpm, fr_hz}, iso:{zone, v_rms_mm_s, method},
 *     operator:{state, action, badge, color}, matched:[{label, theoretical_hz, peak_hz,
 *     deviation_pct, amp}], findings:[...], fault_families:{FAM:{confirmed, orders,
 *     n_sidebands, max_amp}}, advice:{text, citations:[...], backend} }
 *
 * Conventions other modules depend on:
 *   - Severity is applied as a `sev-${report.severity}` class on #report (and mirrored on
 *     the verdict badge); tokens.css maps that class to the --sev / --sev-soft custom
 *     properties that the rest of the UI styles against. Always remove any previous
 *     sev-* class first so re-renders don't stack classes.
 *   - The health ring's FINAL value is written synchronously: #health-ring gets both a
 *     `--pct` inline style (0-100, the literal target percentage) and a `data-target`
 *     attribute (same numeric value, as a string). anim.js reads data-target and animates
 *     --pct from 0 up to it; renderReport must already leave the correct end-state in
 *     place even if the animation never runs.
 *
 * ASCII-only output (no Unicode arrows/degree/multiply signs) per project rules.
 * Uses textContent (never innerHTML) for any data-derived text, and createElement to
 * build DOM, to avoid injection from report content.
 */
(function () {
  'use strict';

  var SEV_VALUES = ['healthy', 'watch', 'warning', 'critical'];

  // current view ('operator' | 'expert'); module-level so setView/wiring can share it
  var currentView = 'operator';
  var hasReport = false;   // a report has rendered at least once (gates #report visibility)

  // ---- small DOM helpers -------------------------------------------------

  function byId(id) {
    return document.getElementById(id);
  }

  function clear(el) {
    if (!el) return;
    while (el.firstChild) {
      el.removeChild(el.firstChild);
    }
  }

  function setText(el, text) {
    if (!el) return;
    el.textContent = (text === null || text === undefined) ? '' : String(text);
  }

  function makeChip(text, extraClass) {
    var span = document.createElement('span');
    span.className = extraClass ? ('chip ' + extraClass) : 'chip';
    span.textContent = (text === null || text === undefined) ? '' : String(text);
    return span;
  }

  // remove any sev-* class from an element (operates on the live classList)
  function clearSevClasses(el) {
    if (!el) return;
    var toRemove = [];
    for (var i = 0; i < el.classList.length; i++) {
      var c = el.classList[i];
      if (c.indexOf('sev-') === 0) {
        toRemove.push(c);
      }
    }
    for (var j = 0; j < toRemove.length; j++) {
      el.classList.remove(toRemove[j]);
    }
  }

  function applySeverityClass(el, severity) {
    if (!el || !severity) return;
    clearSevClasses(el);
    el.classList.add('sev-' + severity);
  }

  function fmtSigned(num, decimals, suffix) {
    if (num === null || num === undefined || isNaN(num)) return '--';
    var n = Number(num);
    var sign = n > 0 ? '+' : '';
    return sign + n.toFixed(decimals) + (suffix || '');
  }

  function fmtNum(num, decimals, fallback) {
    if (num === null || num === undefined || isNaN(num)) return (fallback === undefined ? '--' : fallback);
    return Number(num).toFixed(decimals);
  }

  // ---- operator view ------------------------------------------------------

  function renderOperator(report) {
    var operator = (report && report.operator) || {};
    var shaft = (report && report.shaft) || {};
    var iso = report && report.iso;

    var badge = byId('verdict-badge');
    setText(badge, operator.badge);
    applySeverityClass(badge, report && report.severity);

    setText(byId('verdict-state'), operator.state);
    setText(byId('verdict-action'), operator.action);

    var healthVal = (report && report.health_index !== undefined && report.health_index !== null
      && !isNaN(report.health_index))
      ? Math.round(report.health_index)
      : null;
    setText(byId('health-value'), healthVal === null ? '--' : healthVal);

    var ring = byId('health-ring');
    if (ring) {
      var pct = healthVal === null ? 0 : Math.max(0, Math.min(100, healthVal));
      ring.style.setProperty('--pct', String(pct));
      ring.setAttribute('data-target', String(pct));
    }

    var isoPill = byId('iso-pill');
    if (isoPill) {
      if (iso && iso.zone !== undefined && iso.zone !== null && typeof iso.v_rms_mm_s === 'number') {
        setText(isoPill, 'ISO ' + iso.zone + ' - ' + iso.v_rms_mm_s.toFixed(1) + ' mm/s');
      } else {
        setText(isoPill, 'ISO n/a');
      }
    }

    var shaftMeta = byId('shaft-meta');
    if (shaftMeta) {
      if (shaft && typeof shaft.rpm === 'number' && typeof shaft.fr_hz === 'number') {
        setText(shaftMeta, Math.round(shaft.rpm) + ' rpm  -  1X ' + shaft.fr_hz.toFixed(2) + ' Hz');
      } else {
        setText(shaftMeta, '');
      }
    }
  }

  // ---- expert view: matched table -----------------------------------------

  function renderMatched(matched) {
    var tbody = byId('matched-tbody');
    if (!tbody) return;
    clear(tbody);

    if (!Array.isArray(matched) || matched.length === 0) {
      var emptyRow = document.createElement('tr');
      var emptyCell = document.createElement('td');
      emptyCell.colSpan = 4;
      emptyCell.className = 'muted';
      emptyCell.textContent = 'No matched fault frequencies.';
      emptyRow.appendChild(emptyCell);
      tbody.appendChild(emptyRow);
      return;
    }

    matched.forEach(function (m) {
      m = m || {};
      var tr = document.createElement('tr');

      var tdLabel = document.createElement('td');
      tdLabel.textContent = (m.label === undefined || m.label === null) ? '--' : String(m.label);
      tr.appendChild(tdLabel);

      var tdTheory = document.createElement('td');
      tdTheory.textContent = fmtNum(m.theoretical_hz, 2);
      tr.appendChild(tdTheory);

      var tdPeak = document.createElement('td');
      tdPeak.textContent = fmtNum(m.peak_hz, 2);
      tr.appendChild(tdPeak);

      var tdDev = document.createElement('td');
      tdDev.textContent = fmtSigned(m.deviation_pct, 2, '%');
      tr.appendChild(tdDev);

      tbody.appendChild(tr);
    });
  }

  // ---- expert view: findings list ------------------------------------------

  function renderFindings(findings) {
    var list = byId('findings-list');
    if (!list) return;
    clear(list);

    if (!Array.isArray(findings) || findings.length === 0) {
      var li = document.createElement('li');
      li.className = 'muted';
      li.textContent = 'No findings reported.';
      list.appendChild(li);
      return;
    }

    findings.forEach(function (f) {
      var li = document.createElement('li');
      li.textContent = (f === null || f === undefined) ? '' : String(f);
      list.appendChild(li);
    });
  }

  // ---- expert view: fault family chips --------------------------------------

  function renderFamilies(families) {
    var list = byId('families-list');
    if (!list) return;
    clear(list);

    var keys = (families && typeof families === 'object') ? Object.keys(families) : [];
    if (keys.length === 0) {
      var span = document.createElement('span');
      span.className = 'muted';
      span.textContent = 'No fault families evaluated.';
      list.appendChild(span);
      return;
    }

    keys.forEach(function (fam) {
      var info = families[fam] || {};
      var confirmed = !!info.confirmed;

      var nHarmonics = Array.isArray(info.orders) ? info.orders.length : 0;
      var nSidebands = (typeof info.n_sidebands === 'number') ? info.n_sidebands : 0;

      var chipClass = 'family-chip' + (confirmed ? ' is-confirmed' : '');
      var chip = document.createElement('span');
      chip.className = chipClass;

      var nameEl = document.createElement('strong');
      nameEl.className = 'family-name';
      nameEl.textContent = fam;
      chip.appendChild(nameEl);

      var statusEl = document.createElement('span');
      statusEl.className = 'family-status';
      statusEl.textContent = confirmed ? 'confirmed' : 'not confirmed';
      chip.appendChild(statusEl);

      var countsEl = document.createElement('span');
      countsEl.className = 'family-counts';
      countsEl.textContent = nHarmonics + ' harmonic' + (nHarmonics === 1 ? '' : 's') +
        ', ' + nSidebands + ' sideband' + (nSidebands === 1 ? '' : 's');
      chip.appendChild(countsEl);

      list.appendChild(chip);
    });
  }

  // ---- advice card ----------------------------------------------------------

  function renderAdvice(advice) {
    var card = byId('advice-card');
    var textEl = byId('advice-text');
    var citationsEl = byId('advice-citations');
    var backendEl = byId('advice-backend');

    if (!advice || typeof advice !== 'object' || !advice.text) {
      if (card) card.hidden = true;
      if (textEl) clear(textEl);
      if (citationsEl) clear(citationsEl);
      setText(backendEl, '');
      return;
    }

    if (card) card.hidden = false;

    if (textEl) {
      clear(textEl);
      var lines = String(advice.text).split('\n');
      lines.forEach(function (line) {
        var p = document.createElement('p');
        p.textContent = line;
        textEl.appendChild(p);
      });
    }

    setText(backendEl, advice.backend ? ('via ' + advice.backend) : '');

    if (citationsEl) {
      clear(citationsEl);
      var citations = Array.isArray(advice.citations) ? advice.citations : [];
      citations.forEach(function (c) {
        citationsEl.appendChild(makeChip(c, 'cite-chip'));
      });
    }
  }

  // ---- top-level render ------------------------------------------------------

  function renderReport(report) {
    report = report || {};

    var reportEl = byId('report');
    if (reportEl) {
      applySeverityClass(reportEl, report.severity);
    }

    renderOperator(report);
    renderMatched(report.matched);
    renderFindings(report.findings);
    renderFamilies(report.fault_families);
    renderAdvice(report.advice);

    hasReport = true;
    if (reportEl && currentView !== 'monitor') {
      reportEl.hidden = false;
    }
  }

  // ---- view toggle ------------------------------------------------------------

  function setView(view) {
    if (view !== 'operator' && view !== 'expert' && view !== 'monitor') return;
    currentView = view;
    var monitor = (view === 'monitor');

    // Monitor is its own screen (live + history); operator/expert show the report.
    var uploadCard = byId('upload-card');
    var report = byId('report');
    var monitorView = byId('monitor-view');
    var operatorView = byId('operator-view');
    var expertView = byId('expert-view');
    if (uploadCard) uploadCard.hidden = monitor;
    if (monitorView) monitorView.hidden = !monitor;
    // only show the report container in operator/expert AND once one has rendered
    if (report) report.hidden = monitor || !hasReport;
    if (operatorView) operatorView.hidden = (view !== 'operator');
    if (expertView) expertView.hidden = (view !== 'expert');

    if (window.PrismMonitor) {
      if (monitor && window.PrismMonitor.activate) window.PrismMonitor.activate();
      else if (!monitor && window.PrismMonitor.deactivate) window.PrismMonitor.deactivate();
    }

    var toggle = byId('view-toggle');
    if (toggle) {
      var btns = toggle.querySelectorAll('.vt-btn');
      for (var i = 0; i < btns.length; i++) {
        var btn = btns[i];
        if (btn.getAttribute('data-view') === view) {
          btn.classList.add('is-active');
        } else {
          btn.classList.remove('is-active');
        }
      }
    }
  }

  function wireToggle() {
    var toggle = byId('view-toggle');
    if (!toggle) return;
    var btns = toggle.querySelectorAll('.vt-btn');
    for (var i = 0; i < btns.length; i++) {
      var btn = btns[i];
      btn.addEventListener('click', function () {
        setView(this.getAttribute('data-view'));
      });
    }
    setView(currentView);
  }

  document.addEventListener('DOMContentLoaded', wireToggle);

  // expose contract
  window.PrismRender = {
    renderReport: renderReport,
    setView: setView
  };
}());
