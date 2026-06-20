/* ============================================================================
   history.js -- PRISM diagnosis history. A table of every processed recording
   (PrismAPI.diagnoses) + a hash-routed drill-down that replays the STORED
   physics report (PrismAPI.report -> PrismAdapt -> PrismCharts). Stored reports
   carry the physics diagnosis + severity (no model card -- /api/explain is not
   persisted). ASCII-only.
   ========================================================================== */
(function () {
  "use strict";

  function $(id) { return document.getElementById(id); }
  function esc(s) {
    return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }
  var C = window.PrismCharts;
  var BOUNDARIES = null;
  var charts = [];

  function teardown() {
    charts.forEach(function (c) { try { if (c && c.stop) c.stop(); } catch (e) {} });
    charts = [];
  }

  function sevBadge(sev) {
    var s = sev || "unknown";
    return '<span class="badge sev-' + s + '">' + esc(s) + '</span>';
  }

  /* ---- table ----------------------------------------------------------- */
  function loadTable() {
    var msg = $("hist-msg"), tb = $("hist-tbody");
    window.PrismAPI.diagnoses(50).then(function (r) {
      var rows = (r && r.diagnoses) || [];
      if (!rows.length) {
        // True empty state (nothing recorded yet): explain what would appear
        // here and offer the primary action that creates the first entry.
        tb.innerHTML = "";
        msg.innerHTML =
          '<span class="hist-empty">' +
          '<svg class="hist-empty__ico" viewBox="0 0 24 24" width="28" height="28" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.5">' +
          '<path d="M4 5h16M4 12h16M4 19h10" stroke-linecap="round"/></svg>' +
          '<span class="hist-empty__title">No diagnoses recorded yet</span>' +
          '<span class="hist-empty__sub">Each processed recording lands here with its verdict, health index and ISO zone. ' +
          'Run one in the Workbench or drop a file in the watched folder to begin.</span>' +
          '<a class="btn btn--solid" href="workbench.html">Open the Workbench <span class="arrow">-&gt;</span></a>' +
          '</span>';
        msg.style.display = "";
        return;
      }
      msg.style.display = "none";
      $("hist-count").textContent = "History";
      tb.innerHTML = rows.map(function (row) {
        return '<tr tabindex="0" role="link" data-id="' + row.id + '">' +
          '<td class="num mono">' + row.id + '</td>' +
          '<td>' + esc(new Date(row.created_at).toLocaleString()) + '</td>' +
          '<td class="mono">' + esc(row.source || "--") + '</td>' +
          '<td><span class="hist-verdict">' + sevBadge(row.severity) +
          '<span>' + esc(row.verdict || "--") + '</span></span></td>' +
          '<td class="num mono">' + (row.health_index == null ? "--" : Math.round(row.health_index)) + '</td>' +
          '<td class="num mono">' + (row.shaft_rpm == null ? "--" : Math.round(row.shaft_rpm)) + '</td>' +
          '<td class="mono">' + esc(row.iso_zone || "--") + '</td></tr>';
      }).join("");
      Array.prototype.forEach.call(tb.querySelectorAll("tr"), function (tr) {
        function go() { location.hash = "#" + tr.dataset.id; }
        tr.addEventListener("click", go);
        tr.addEventListener("keydown", function (e) { if (e.key === "Enter") go(); });
      });
    }).catch(function () { msg.textContent = "Failed to load history."; });
  }

  /* ---- drill-down render ----------------------------------------------- */
  function panel(id, title, canvasId) {
    return '<section class="panel wb-panel" data-panel="' + id + '">' +
      '<header class="panel__head"><span class="panel__title"><span class="panel__dot"></span>' + title + '</span></header>' +
      '<div class="panel__body"><canvas class="wb-chart" id="' + canvasId + '"></canvas></div></section>';
  }

  function renderReport(a, report) {
    var host = $("hist-detail");
    var iso = a.iso || {};
    var sd = a.severity_detail;
    var showSev = sd && a.verdict !== "healthy";

    var header =
      '<div class="hist-detail-head sev-' + (a.severity || "") + '">' +
      '<div><p class="eyebrow">STORED DIAGNOSIS &middot; #' + esc(report.id != null ? report.id : "") + '</p>' +
      '<h1 class="h2 hist-call">' + esc(a.verdict || "--") + '</h1>' +
      '<p class="mono muted">' + esc((a.meta && a.meta.file) || "") + '</p></div>' +
      '<dl class="readout hist-stats">' +
      '<dt>severity</dt><dd>' + sevBadge(a.severity) + '</dd>' +
      '<dt>health</dt><dd class="mono">' + (a.health_index != null ? Math.round(a.health_index) : "--") + '</dd>' +
      '<dt>ISO zone</dt><dd class="mono">' + esc(iso.zone || "--") +
      (iso.v_rms_mm_s != null ? " - " + iso.v_rms_mm_s.toFixed(1) + " mm/s" : "") + '</dd>' +
      '<dt>shaft</dt><dd class="mono">' + (a.meta && a.meta.rpm != null ? Math.round(a.meta.rpm) + " rpm" : "--") + '</dd>' +
      '</dl></div>';

    var sevCard = showSev ? (
      '<div class="panel hist-sev sev-' + (sd.level || "") + '"><div class="panel__head"><span class="panel__title">' +
      '<span class="panel__dot"></span>SEVERITY</span><span class="badge sev-' + (sd.level || "") + '">' + esc(sd.level || "") + '</span></div>' +
      '<dl class="readout hist-sevgrid">' +
      '<dt>ISO zone</dt><dd class="mono">' + esc(sd.iso_zone || "--") + (sd.v_rms_mm_s != null ? " / " + sd.v_rms_mm_s.toFixed(1) + " mm/s" : "") + '</dd>' +
      '<dt>health index</dt><dd class="mono">' + (sd.health_index != null ? Math.round(sd.health_index) : "--") + '</dd>' +
      (sd.confirmed_family ? '<dt>mod depth (' + esc(sd.confirmed_family) + ')</dt><dd class="mono">' + (sd.modulation_depth_pct != null ? sd.modulation_depth_pct + "%" : "--") + '</dd>' : "") +
      '<dt>crest factor</dt><dd class="mono">' + (sd.crest_factor != null ? sd.crest_factor : "--") + '</dd>' +
      '<dt>kurtosis</dt><dd class="mono">' + (sd.kurtosis != null ? sd.kurtosis : "--") + '</dd>' +
      '<dt>SK peak</dt><dd class="mono">' + (sd.sk_peak != null ? sd.sk_peak : "--") + '</dd>' +
      '</dl><p class="hist-sevnote mono">ISO zone, health index and modulation depth are the primary severity measures; crest factor, kurtosis and SK peak are supporting impulsiveness metrics.</p></div>'
    ) : "";

    var grid = '<div class="wb-stage hist-grid">' +
      panel("spectrum", "FFT SPECTRUM", "det-spec") +
      panel("envelope", "HILBERT ENVELOPE", "det-env") +
      panel("orbit", "SHAFT ORBIT", "det-orbit") +
      panel("spectrogram", "SPECTROGRAM", "det-sgram") +
      panel("sk", "SPECTRAL KURTOSIS", "det-sk") +
      panel("cepstrum", "CEPSTRUM", "det-cep") +
      panel("attribution", "ATTRIBUTION", "det-attr") +
      panel("iso", "ISO 20816", "det-iso") +
      '</div>';

    var advice = a.advice && a.advice.text ? (
      '<div class="panel hist-advice"><div class="panel__head"><span class="panel__title"><span class="panel__dot"></span>ADVISOR</span>' +
      '<span class="mono muted">' + esc(a.advice.backend || "") + '</span></div>' +
      '<p class="hist-advicetext">' + esc(a.advice.text) + '</p>' +
      (a.advice.citations && a.advice.citations.length ? '<p class="mono muted hist-cite">sources: ' + esc(a.advice.citations.join(", ")) + '</p>' : "") + '</div>'
    ) : "";

    host.innerHTML = header + sevCard + grid + advice;

    // now draw charts into the canvases
    function el(id) { return document.getElementById(id); }
    function ph(host2, text) { if (host2) host2.parentNode.innerHTML = '<p class="wb-live-ph">' + text + '</p>'; }
    if (a.spectrum) charts.push(C.spectrum(el("det-spec"), a.spectrum, { harmonics: 3 })); else ph(el("det-spec"), "no spectrum");
    if (a.envelope) charts.push(C.spectrum(el("det-env"), a.envelope, { harmonics: 3, color: "--signal" })); else ph(el("det-env"), "no envelope");
    if (a.orbit && a.orbit.x && a.orbit.x.length) charts.push(C.orbit(el("det-orbit"), { x: a.orbit.x, y: a.orbit.y }, {})); else ph(el("det-orbit"), "no orbit channels");
    if (a.spectrogram) charts.push(C.spectrogram(el("det-sgram"), a.spectrogram, {})); else ph(el("det-sgram"), "no spectrogram");
    if (a.sk) charts.push(C.curve(el("det-sk"), { x: a.sk.f, y: a.sk.a }, { color: "--ion", threshold: 1, xunit: " Hz" })); else ph(el("det-sk"), "no spectral kurtosis");
    if (a.cepstrum) charts.push(C.curve(el("det-cep"), { x: a.cepstrum.q, y: a.cepstrum.a }, { color: "--signal", xunit: " ms", xdp: 0 })); else ph(el("det-cep"), "no cepstrum");
    if (a.attribution) {
      var at = a.attribution;
      charts.push(C.bars(el("det-attr"), [
        { label: "1X", value: at.shaft || 0, color: "--shaft" },
        { label: "FTF", value: at.FTF || 0, color: "--ftf" },
        { label: "BPFO", value: at.BPFO || 0, color: "--bpfo" },
        { label: "BPFI", value: at.BPFI || 0, color: "--bpfi" },
        { label: "BSF", value: at.BSF || 0, color: "--bsf" },
      ], { dp: 0 }));
    } else ph(el("det-attr"), "no attribution");
    if (iso && iso.v_rms_mm_s != null) {
      charts.push(C.isoGauge(el("det-iso"), { rms_mms: iso.v_rms_mm_s, zone: iso.zone || "C", boundaries: BOUNDARIES || { A_B: 2.3, B_C: 7.1, C_D: 11.2 } }, {}));
    } else ph(el("det-iso"), "no ISO velocity");
  }

  function showDetail(id) {
    teardown();
    $("hist-table-view").hidden = true;
    $("hist-detail-view").hidden = false;
    $("hist-detail").innerHTML = '<p class="hist-msg mono">Loading diagnosis #' + esc(id) + '...</p>';
    window.PrismAPI.report(id).then(function (resp) {
      if (resp && resp.available && resp.report) {
        var rep = resp.report; rep.id = resp.id;
        renderReport(window.PrismAdapt.report(rep), rep);
      } else {
        var s = (resp && resp.summary) || {};
        $("hist-detail").innerHTML = '<div class="panel"><div class="panel__head"><span class="panel__title">' +
          '<span class="panel__dot"></span>DIAGNOSIS #' + esc(id) + '</span></div>' +
          '<dl class="readout"><dt>verdict</dt><dd>' + esc(s.verdict || "--") + '</dd>' +
          '<dt>severity</dt><dd>' + esc(s.severity || "--") + '</dd>' +
          '<dt>health</dt><dd>' + (s.health_index != null ? Math.round(s.health_index) : "--") + '</dd>' +
          '<dt>ISO</dt><dd>' + esc(s.iso_zone || "--") + '</dd></dl>' +
          '<p class="hist-msg mono">Full report not stored for this diagnosis.</p></div>';
      }
    }).catch(function () {
      $("hist-detail").innerHTML = '<p class="hist-msg mono">Failed to load diagnosis #' + esc(id) + '.</p>';
    });
  }

  function showTable() {
    teardown();
    $("hist-detail-view").hidden = true;
    $("hist-table-view").hidden = false;
  }

  function route() {
    var h = location.hash.replace(/^#/, "").trim();
    if (/^\d+$/.test(h)) showDetail(h);
    else showTable();
  }

  function boot() {
    if (!C || !window.PrismAPI || !window.PrismAdapt) return;
    window.PrismAPI.bench().then(function (b) { if (b && b.iso_zones) BOUNDARIES = b.iso_zones; }).catch(function () {});
    loadTable();
    route();
    window.addEventListener("hashchange", route);
    var back = $("hist-back");
    if (back) back.addEventListener("click", function (e) { e.preventDefault(); location.hash = ""; });
    var y = document.querySelector("[data-year]");
    if (y) y.textContent = String(new Date().getFullYear());
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
