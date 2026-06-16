/* main.js - integration glue (orchestrator-owned).
   Wires upload / drag-drop / sample -> POST /api/diagnose -> PrismRender + PrismCharts
   + PrismAnim. Charts are (re)sized when the Expert view becomes visible. ASCII-only. */
(function () {
  "use strict";

  var els = {};
  var latestReport = null;
  var chartsDrawn = false;

  function byId(id) { return document.getElementById(id); }

  function setStatus(msg, kind) {
    if (!els.status) return;
    els.status.textContent = msg || "";
    els.status.className = "upload-status" + (kind ? " is-" + kind : "");
  }

  function showLoading(on) {
    if (els.loading) els.loading.hidden = !on;
  }

  function drawCharts() {
    if (!latestReport || !window.PrismCharts) return;
    var c = latestReport.charts || {};
    window.PrismCharts.spectrum("chart-spectrum", c.spectrum);
    window.PrismCharts.envelope("chart-envelope", c.envelope);
    window.PrismCharts.orbit("chart-orbit", c.orbit || null);
    chartsDrawn = true;
  }

  function resizeCharts() {
    if (!window.Plotly) return;
    ["chart-spectrum", "chart-envelope", "chart-orbit"].forEach(function (id) {
      var el = byId(id);
      if (el && el.data) { try { window.Plotly.Plots.resize(el); } catch (e) {} }
    });
  }

  function showReport(report) {
    latestReport = report;
    if (window.PrismRender) window.PrismRender.renderReport(report);
    drawCharts();
    if (window.PrismAnim) window.PrismAnim.onReport();
    // if expert view is already visible, make sure Plotly sized correctly
    setTimeout(resizeCharts, 60);
    var rep = byId("report");
    if (rep) rep.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function diagnose() {
    var file = els.fileInput && els.fileInput.files && els.fileInput.files[0];
    if (!file) { setStatus("Choose a .txt recording first.", "warn"); return; }
    var rpm = els.rpm && els.rpm.value ? els.rpm.value : "";
    var url = "/api/diagnose" + (rpm ? "?manual_rpm=" + encodeURIComponent(rpm) : "");
    var fd = new FormData();
    fd.append("file", file);
    showLoading(true);
    setStatus("Running the physics engine...", "");
    fetch(url, { method: "POST", body: fd })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(function (report) {
        showLoading(false);
        setStatus("Diagnosis complete: " + report.file, "ok");
        showReport(report);
      })
      .catch(function (err) {
        showLoading(false);
        setStatus("Error: " + err.message, "warn");
      });
  }

  function loadSample() {
    showLoading(true);
    setStatus("Loading sample diagnosis...", "");
    fetch("/static/mock/report.json")
      .then(function (r) { return r.json(); })
      .then(function (report) {
        showLoading(false);
        setStatus("Sample loaded (" + report.file + ")", "ok");
        showReport(report);
      })
      .catch(function (err) { showLoading(false); setStatus("Error: " + err.message, "warn"); });
  }

  function runExplain() {
    if (!window.PrismExplain) return;
    var file = els.fileInput && els.fileInput.files && els.fileInput.files[0];
    window.PrismExplain.setLoading(true);
    var done = function (data) { window.PrismExplain.render(data); };
    var fail = function (e) {
      window.PrismExplain.render({ available: false, note: "Model check failed: " + e.message });
    };
    if (file) {
      var rpm = els.rpm && els.rpm.value ? els.rpm.value : "";
      var url = "/api/explain" + (rpm ? "?manual_rpm=" + encodeURIComponent(rpm) : "");
      var fd = new FormData();
      fd.append("file", file);
      fetch(url, { method: "POST", body: fd })
        .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
        .then(done).catch(fail);
    } else {
      // sample/demo path: use the mock explainability fixture
      fetch("/static/mock/explain.json").then(function (r) { return r.json(); })
        .then(done).catch(fail);
    }
  }

  function onFilePicked(file) {
    if (!file) return;
    if (els.dzLabel) els.dzLabel.textContent = file.name;
    if (els.diagnoseBtn) els.diagnoseBtn.disabled = false;
    setStatus("", "");
  }

  function wireDropzone() {
    var dz = els.dropzone;
    if (!dz) return;
    dz.addEventListener("click", function () { els.fileInput && els.fileInput.click(); });
    els.fileInput && els.fileInput.addEventListener("change", function () {
      onFilePicked(els.fileInput.files[0]);
    });
    ["dragenter", "dragover"].forEach(function (ev) {
      dz.addEventListener(ev, function (e) { e.preventDefault(); dz.classList.add("dragover"); });
    });
    ["dragleave", "drop"].forEach(function (ev) {
      dz.addEventListener(ev, function (e) { e.preventDefault(); dz.classList.remove("dragover"); });
    });
    dz.addEventListener("drop", function (e) {
      var f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
      if (f && els.fileInput) {
        els.fileInput.files = e.dataTransfer.files;
        onFilePicked(f);
      }
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    els = {
      fileInput: byId("file-input"), dropzone: byId("dropzone"), dzLabel: byId("dz-label"),
      rpm: byId("rpm-input"), diagnoseBtn: byId("diagnose-btn"), demoBtn: byId("demo-btn"),
      status: byId("upload-status"), loading: byId("loading"),
    };
    wireDropzone();
    els.explainBtn = byId("explain-btn");
    if (els.diagnoseBtn) els.diagnoseBtn.addEventListener("click", diagnose);
    if (els.demoBtn) els.demoBtn.addEventListener("click", loadSample);
    if (els.explainBtn) els.explainBtn.addEventListener("click", runExplain);
    // resize Plotly when the Expert view is opened (charts may have been drawn hidden)
    var toggle = byId("view-toggle");
    if (toggle) {
      toggle.addEventListener("click", function (e) {
        var btn = e.target.closest(".vt-btn");
        if (btn && btn.dataset.view === "expert") setTimeout(resizeCharts, 80);
      });
    }
    // re-draw the report charts when the theme changes (Plotly bakes colors at
    // draw time, so a token swap needs a re-render to recolor).
    window.addEventListener("prism:theme", function () {
      if (latestReport) { drawCharts(); setTimeout(resizeCharts, 60); }
    });
  });
})();
