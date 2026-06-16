/* ============================================================================
   twin.js -- the Digital Twin page. Surfaces the runtime input-source hard-switch
   (NVGate rig vs digital twin) prominently, with a live feed of readings from the
   ACTIVE source. Reuses PrismAPI (/api/source) + PrismLive (/ws); the same control
   the Dashboard header carries, given its own page. ASCII-only.
   ========================================================================== */
(function () {
  "use strict";

  function $(id) { return document.getElementById(id); }

  var SOURCE_LABELS = { nvgate: "NVGate Rig", twin: "Digital Twin" };
  var srcSel = { active: null, available: [], busy: false };

  /* ---- source switch (segmented control) -------------------------------- */
  function renderSwitch() {
    var host = $("source-switch"); if (!host) return;
    if (!srcSel.available.length) { host.hidden = true; return; }
    host.hidden = false;
    var btns = srcSel.available.map(function (s) {
      var on = s === srcSel.active;
      return '<button type="button" class="source-switch__opt' + (on ? " is-on" : "") +
        '" data-source="' + s + '"' + (srcSel.busy ? " disabled" : "") +
        ' aria-pressed="' + (on ? "true" : "false") + '">' +
        (SOURCE_LABELS[s] || s.toUpperCase()) + '</button>';
    }).join("");
    host.innerHTML = '<span class="source-switch__label mono">SOURCE</span>' +
      '<div class="source-switch__seg" role="group" aria-label="Input source">' + btns + '</div>';
    renderActiveLabel();
    highlightAbout();
  }

  function renderActiveLabel() {
    var el = $("twin-active"); if (!el) return;
    if (!srcSel.active) { el.textContent = "resolving active source..."; return; }
    var name = SOURCE_LABELS[srcSel.active] || srcSel.active;
    el.innerHTML = 'live source: <b>' + name + '</b>' + (srcSel.busy ? " (switching...)" : "");
  }

  function highlightAbout() {
    var cards = document.querySelectorAll(".twin__src");
    Array.prototype.forEach.call(cards, function (c) {
      c.classList.toggle("is-active", c.getAttribute("data-src") === srcSel.active);
    });
  }

  function switchSource(name) {
    if (srcSel.busy || name === srcSel.active) return;
    srcSel.busy = true; renderSwitch();
    window.PrismAPI.setSource(name).then(function (r) {
      srcSel.active = r.active;
      srcSel.available = r.available || srcSel.available;
    }).catch(function () { /* keep prior active on failure */ })
      .then(function () { srcSel.busy = false; renderSwitch(); });
  }

  function bindSwitch() {
    var host = $("source-switch"); if (!host) return;
    host.addEventListener("click", function (ev) {
      var btn = ev.target.closest ? ev.target.closest("[data-source]") : null;
      if (btn) switchSource(btn.getAttribute("data-source"));
    });
  }

  function loadSource() {
    window.PrismAPI.getSource().then(function (r) {
      srcSel.active = r.active; srcSel.available = r.available || [];
      renderSwitch();
    }).catch(function () {
      var el = $("twin-active");
      if (el) el.textContent = "source control unavailable";
    });
  }

  /* ---- live feed (same shape as the dashboard) -------------------------- */
  function renderFeed(feed) {
    var ph = $("feed-ph"), list = $("feed-list");
    if (!list) return;
    if (!feed || feed.length === 0) { if (ph) ph.style.display = ""; list.innerHTML = ""; return; }
    if (ph) ph.style.display = "none";
    list.innerHTML = feed.map(function (f) {
      var inner = '<span class="badge">' + (f.severity || "?") + '</span>' +
        '<span class="dash__feedverdict">' + (f.verdict || "--") + '</span>' +
        '<span class="muted"> health ' + (f.health_index != null ? Math.round(f.health_index) : "--") +
        ' - ' + (f.file || "") + ' - ' + new Date(f.at).toLocaleTimeString() + '</span>';
      var cls = "mono dash__feeditem sev-" + (f.severity || "");
      return f.diagnosis_id != null
        ? '<li class="' + cls + '"><a class="dash__feedlink" href="history.html#' + f.diagnosis_id + '">' + inner + '</a></li>'
        : '<li class="' + cls + '"><span class="dash__feedlink">' + inner + '</span></li>';
    }).join("");
  }

  function setLed(connected) {
    var led = $("twin-led"), txt = $("twin-led-txt");
    if (!led) return;
    led.className = "led led--" + (connected ? "open" : "closed");
    if (txt) txt.textContent = connected ? "live" : "reconnecting";
  }

  /* ---- boot ------------------------------------------------------------- */
  function boot() {
    if (!window.PrismAPI || !window.PrismLive) return;
    bindSwitch();
    loadSource();

    window.PrismLive.start();
    window.PrismLive.subscribe(function (state) {
      setLed(state.connected);
      renderFeed(state.feed);
      // a switch from another tab/client arrives over /ws -> keep this page in sync
      if (state.source && !srcSel.busy && state.source !== srcSel.active) {
        srcSel.active = state.source; renderSwitch();
      }
    });

    var y = document.querySelector("[data-year]");
    if (y) y.textContent = String(new Date().getFullYear());
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
