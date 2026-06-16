/* monitor.js - PRISM_BEST live Monitor screen (Phase 7c).
 *
 * Contract (see app/index.html #monitor-view + render.js setView('monitor')):
 *   window.PrismMonitor.activate()    -> open ws (or reuse), fetch GET /diagnoses,
 *                                         render history + trend, mark live status
 *   window.PrismMonitor.deactivate()  -> close the websocket (and null it) so
 *                                         leaving the Monitor tab stops live updates
 *
 * Live channel:
 *   WS  ws(s)://<host>/ws   messages: {event:'latest'|'diagnosis', report:{...}|null}
 *     report has at least {verdict, severity, health_index} (sometimes {file}).
 *     'latest' may carry report:null when there is no history yet.
 *   On each report: update #live-tile/#live-dot/#live-status/#live-badge with the
 *   matching sev-* class (tokens.css maps sev-* -> --sev/--sev-soft), and PREPEND a
 *   compact entry to #live-feed (timestamp + verdict + severity + health), capped
 *   at MAX_FEED items.
 *
 * History (GET /diagnoses, see app/static/mock/history.json):
 *   { diagnoses:[{id, created_at, verdict, severity, health_index, source,
 *                 shaft_rpm, iso_zone}, ...] }   // most recent first
 *   renderHistory() fills #history-tbody (Time/Verdict/Severity/Health/Source) and
 *   draws a Plotly line chart of health_index in #chart-trend, oldest -> newest
 *   left -> right.
 *
 * Guards: every DOM lookup is null-checked; missing/empty history shows a muted
 * "No diagnoses yet" placeholder (table row + empty trend); websocket failures
 * are caught and never throw; ASCII-only text (no Unicode arrows/degree/multiply).
 * Uses textContent/createElement only (no innerHTML) for data-derived content.
 */
(function () {
  'use strict';

  var MAX_FEED = 20;
  var MAX_HISTORY = 50;   // cap on live-appended history rows (table + trend)
  var SEV_VALUES = ['healthy', 'watch', 'warning', 'critical'];

  var ws = null;
  var active = false;
  var lastDiagnoses = [];   // cached so a theme switch can re-color the trend

  // ---- small DOM helpers --------------------------------------------------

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
    if (!el) return;
    clearSevClasses(el);
    if (severity && SEV_VALUES.indexOf(severity) !== -1) {
      el.classList.add('sev-' + severity);
    }
  }

  function fmtHealth(v) {
    if (v === null || v === undefined || isNaN(v)) return '--';
    return String(Math.round(Number(v)));
  }

  // Shorten an ISO-ish timestamp to "HH:MM" if it parses as today-ish, else a
  // short date. Falls back to the raw string if it can't be parsed.
  function fmtTime(iso) {
    if (!iso) return '--';
    var d = new Date(iso);
    if (isNaN(d.getTime())) return String(iso);
    var hh = String(d.getHours()).padStart(2, '0');
    var mm = String(d.getMinutes()).padStart(2, '0');
    var now = new Date();
    var sameDay = d.getFullYear() === now.getFullYear() &&
      d.getMonth() === now.getMonth() &&
      d.getDate() === now.getDate();
    if (sameDay) {
      return hh + ':' + mm;
    }
    var yyyy = d.getFullYear();
    var mo = String(d.getMonth() + 1).padStart(2, '0');
    var da = String(d.getDate()).padStart(2, '0');
    return yyyy + '-' + mo + '-' + da + ' ' + hh + ':' + mm;
  }

  function fmtClock(iso) {
    var d = iso ? new Date(iso) : new Date();
    if (isNaN(d.getTime())) d = new Date();
    var hh = String(d.getHours()).padStart(2, '0');
    var mm = String(d.getMinutes()).padStart(2, '0');
    var ss = String(d.getSeconds()).padStart(2, '0');
    return hh + ':' + mm + ':' + ss;
  }

  // ---- theme helpers (mirrors charts.js conventions) ----------------------

  function cssVar(name, fallback) {
    try {
      var css = getComputedStyle(document.documentElement);
      var v = css.getPropertyValue(name);
      if (v && v.trim()) { return v.trim(); }
    } catch (e) { /* ignore, use fallback */ }
    return fallback;
  }

  function theme() {
    return {
      accent: cssVar('--accent', '#0e7c86'),
      ink: cssVar('--ink', '#0f1b2d'),
      muted: cssVar('--muted', '#5b6b80'),
      line: cssVar('--line', '#dde6f1'),
      font: cssVar('--font', 'Inter, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif'),
      mono: cssVar('--mono', 'JetBrains Mono, ui-monospace, "Cascadia Code", Consolas, monospace')
    };
  }

  var PLOT_CONFIG = { displayModeBar: false, responsive: true };

  function baseLayout(t, extra) {
    var layout = {
      paper_bgcolor: 'rgba(0,0,0,0)',
      plot_bgcolor: 'rgba(0,0,0,0)',
      font: { family: t.font, color: t.ink, size: 12 },
      margin: { l: 44, r: 16, t: 16, b: 36 },
      showlegend: false,
      hovermode: 'closest',
      xaxis: {
        gridcolor: t.line,
        zerolinecolor: t.line,
        linecolor: t.muted,
        tickcolor: t.muted,
        color: t.muted,
        tickfont: { family: t.mono, size: 11, color: t.muted },
        showgrid: true
      },
      yaxis: {
        gridcolor: t.line,
        zerolinecolor: t.line,
        linecolor: t.muted,
        tickcolor: t.muted,
        color: t.muted,
        tickfont: { family: t.mono, size: 11, color: t.muted },
        showgrid: true,
        range: [0, 100],
        title: { text: 'Health index', font: { color: t.muted, size: 12 } }
      }
    };
    if (extra) {
      for (var k in extra) {
        if (Object.prototype.hasOwnProperty.call(extra, k)) {
          layout[k] = extra[k];
        }
      }
    }
    return layout;
  }

  function clearTrend(el) {
    try { window.Plotly.react(el, [], baseLayout(theme()), PLOT_CONFIG); } catch (e) { /* ignore */ }
  }

  // ---- live tile + feed ----------------------------------------------------

  function setConnectionState(state) {
    // state: 'connecting' | 'connected' | 'disconnected'
    var dot = byId('live-dot');
    var status = byId('live-status');
    if (dot) {
      dot.classList.remove('is-connected', 'is-disconnected', 'is-connecting');
      dot.classList.add('is-' + state);
    }
    if (status && !lastReport) {
      // Only own the status text until the first real report arrives; after
      // that the report's verdict/severity is the more useful headline.
      if (state === 'connecting') setText(status, 'Connecting...');
      else if (state === 'connected') setText(status, 'Live');
      else setText(status, 'Disconnected');
    }
  }

  var lastReport = null;

  function applyLiveTile(report) {
    var tile = byId('live-tile');
    var dot = byId('live-dot');
    var status = byId('live-status');
    var badge = byId('live-badge');

    if (!report || typeof report !== 'object') {
      return;
    }
    lastReport = report;

    var verdict = (report.verdict === null || report.verdict === undefined) ? 'unknown' : String(report.verdict);
    var severity = (report.severity === null || report.severity === undefined) ? '' : String(report.severity);

    if (status) {
      setText(status, verdict + (severity ? (' - ' + severity) : ''));
    }
    if (badge) {
      setText(badge, severity ? severity.toUpperCase() : '--');
    }
    applySeverityClass(tile, severity);
    applySeverityClass(dot, severity);
  }

  function prependFeedEntry(report) {
    var feed = byId('live-feed');
    if (!feed || !report || typeof report !== 'object') return;

    var verdict = (report.verdict === null || report.verdict === undefined) ? 'unknown' : String(report.verdict);
    var severity = (report.severity === null || report.severity === undefined) ? '' : String(report.severity);
    var health = fmtHealth(report.health_index);

    var li = document.createElement('li');
    li.className = 'live-feed-item' + (severity ? (' sev-' + severity) : '');

    var timeEl = document.createElement('span');
    timeEl.className = 'lf-time';
    timeEl.textContent = fmtClock(report.created_at);
    li.appendChild(timeEl);

    var verdictEl = document.createElement('span');
    verdictEl.className = 'lf-verdict';
    verdictEl.textContent = verdict;
    li.appendChild(verdictEl);

    var sevEl = document.createElement('span');
    sevEl.className = 'lf-severity';
    sevEl.textContent = severity || '--';
    li.appendChild(sevEl);

    var healthEl = document.createElement('span');
    healthEl.className = 'lf-health';
    healthEl.textContent = 'health ' + health;
    li.appendChild(healthEl);

    feed.insertBefore(li, feed.firstChild);

    while (feed.children.length > MAX_FEED) {
      feed.removeChild(feed.lastChild);
    }
  }

  function handleMessage(evt) {
    var msg;
    try {
      msg = JSON.parse(evt.data);
    } catch (e) {
      return;
    }
    if (!msg || typeof msg !== 'object') return;

    var report = msg.report;
    if (!report || typeof report !== 'object') {
      // 'latest' with no history yet -- nothing to show, but connection is alive.
      return;
    }

    applyLiveTile(report);
    prependFeedEntry(report);

    // Bug 4.10 fix: a NEW live diagnosis also belongs in the history table and
    // the trend chart -- fold it in and re-render in place (no page reload).
    // Only 'diagnosis' events: the on-connect 'latest' snapshot is already in
    // the fetched history and would duplicate a row.
    if (msg.event === 'diagnosis') {
      appendHistoryEntry(report);
    }
  }

  // ---- websocket lifecycle --------------------------------------------------

  function wsUrl() {
    var proto = (location.protocol === 'https:') ? 'wss' : 'ws';
    return proto + '://' + location.host + '/ws';
  }

  function connect() {
    if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
      return; // reuse existing connection
    }
    try {
      setConnectionState('connecting');
      ws = new WebSocket(wsUrl());
    } catch (e) {
      ws = null;
      setConnectionState('disconnected');
      return;
    }

    ws.addEventListener('open', function () {
      setConnectionState('connected');
    });
    ws.addEventListener('message', function (evt) {
      try { handleMessage(evt); } catch (e) { /* never let a bad message throw */ }
    });
    ws.addEventListener('close', function () {
      setConnectionState('disconnected');
    });
    ws.addEventListener('error', function () {
      setConnectionState('disconnected');
    });
  }

  function disconnect() {
    if (ws) {
      try { ws.close(); } catch (e) { /* ignore */ }
      ws = null;
    }
  }

  // ---- history table + trend chart ------------------------------------------

  function renderHistoryTable(diagnoses) {
    var tbody = byId('history-tbody');
    if (!tbody) return;
    clear(tbody);

    if (!Array.isArray(diagnoses) || diagnoses.length === 0) {
      var row = document.createElement('tr');
      var cell = document.createElement('td');
      cell.colSpan = 5;
      cell.className = 'muted';
      cell.textContent = 'No diagnoses yet.';
      row.appendChild(cell);
      tbody.appendChild(row);
      return;
    }

    diagnoses.forEach(function (d) {
      d = d || {};
      var tr = document.createElement('tr');

      var tdTime = document.createElement('td');
      tdTime.textContent = fmtTime(d.created_at);
      tr.appendChild(tdTime);

      var tdVerdict = document.createElement('td');
      tdVerdict.textContent = (d.verdict === null || d.verdict === undefined) ? '--' : String(d.verdict);
      tr.appendChild(tdVerdict);

      var tdSeverity = document.createElement('td');
      var sevSpan = document.createElement('span');
      var severity = (d.severity === null || d.severity === undefined) ? '' : String(d.severity);
      sevSpan.textContent = severity || '--';
      if (severity && SEV_VALUES.indexOf(severity) !== -1) {
        sevSpan.classList.add('sev-' + severity);
      }
      sevSpan.style.color = 'var(--sev, var(--ink))';
      tdSeverity.appendChild(sevSpan);
      tr.appendChild(tdSeverity);

      var tdHealth = document.createElement('td');
      tdHealth.textContent = fmtHealth(d.health_index);
      tr.appendChild(tdHealth);

      var tdSource = document.createElement('td');
      tdSource.textContent = (d.source === null || d.source === undefined) ? '--' : String(d.source);
      tr.appendChild(tdSource);

      tbody.appendChild(tr);
    });
  }

  function renderTrendChart(diagnoses) {
    var el = byId('chart-trend');
    if (!el) return;
    if (!window.Plotly) return;

    if (!Array.isArray(diagnoses) || diagnoses.length === 0) {
      clearTrend(el);
      return;
    }

    // history.json is most-recent-first; chart oldest -> newest, left -> right.
    var ordered = diagnoses.slice().reverse();

    var x = [];
    var y = [];
    var text = [];
    ordered.forEach(function (d, i) {
      d = d || {};
      x.push(i);
      var hi = (typeof d.health_index === 'number' && isFinite(d.health_index)) ? d.health_index : null;
      y.push(hi);
      text.push(fmtTime(d.created_at) + ' - ' + (d.verdict || 'unknown') +
        (hi === null ? '' : (' (' + Math.round(hi) + ')')));
    });

    var t = theme();
    var trace = {
      type: 'scatter',
      mode: 'lines+markers',
      x: x,
      y: y,
      line: { color: t.accent, width: 1.5 },
      marker: { color: t.accent, size: 5 },
      text: text,
      hovertemplate: '%{text}<extra></extra>'
    };

    var layout = baseLayout(t, {
      xaxis: Object.assign({}, baseLayout(t).xaxis, {
        title: { text: 'Diagnosis (oldest -> newest)', font: { color: t.muted, size: 12 } },
        tickmode: 'linear',
        dtick: Math.max(1, Math.ceil(ordered.length / 10))
      })
    });

    window.Plotly.react(el, [trace], layout, PLOT_CONFIG);
  }

  function renderHistory(diagnoses) {
    lastDiagnoses = Array.isArray(diagnoses) ? diagnoses : [];
    renderHistoryTable(diagnoses);
    renderTrendChart(diagnoses);
  }

  // Bug 4.10 fix: fold one live ws report into the cached history list
  // (most-recent-first, same order as GET /diagnoses) and re-render the table
  // + trend chart in place. The broadcast report is the flat diagnosis dict
  // {verdict, severity, health_index, ...}; created_at is stamped client-side
  // when absent, and rows arriving live are marked source 'live' until the
  // next full fetch replaces them with the stored rows.
  function appendHistoryEntry(report) {
    if (!report || typeof report !== 'object') return;
    var row = {
      created_at: report.created_at || new Date().toISOString(),
      verdict: (report.verdict === undefined) ? null : report.verdict,
      severity: (report.severity === undefined) ? null : report.severity,
      health_index: (typeof report.health_index === 'number' && isFinite(report.health_index))
        ? report.health_index : null,
      source: report.source || 'live'
    };
    renderHistory([row].concat(lastDiagnoses).slice(0, MAX_HISTORY));
  }

  // Re-color the trend chart on a live theme switch (Plotly bakes colors at
  // draw time). The table + tiles are CSS-token-driven and update on their own.
  window.addEventListener('prism:theme', function () {
    if (active && lastDiagnoses.length) {
      try { renderTrendChart(lastDiagnoses); } catch (e) { /* ignore */ }
    }
  });

  function fetchHistory() {
    fetch('/diagnoses')
      .then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
      })
      .then(function (data) {
        var diagnoses = (data && Array.isArray(data.diagnoses)) ? data.diagnoses : [];
        renderHistory(diagnoses);
      })
      .catch(function () {
        // Network/parse failure: show the empty-state rather than throwing.
        renderHistory([]);
      });
  }

  // ---- public contract -------------------------------------------------------

  function activate() {
    active = true;
    connect();
    fetchHistory();
  }

  function deactivate() {
    active = false;
    disconnect();
  }

  window.PrismMonitor = {
    activate: activate,
    deactivate: deactivate,
    renderHistory: renderHistory
  };
}());
