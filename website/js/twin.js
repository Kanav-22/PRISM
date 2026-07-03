/* ============================================================================
   twin.js -- the Digital Twin page. Two controls:
     1) TWIN GENERATOR: pick a bearing condition (normal/outer/inner/ball) and
        Start/Stop the synthetic source. Start emits an OROS reading at once then
        every interval; each runs the full pipeline (Dashboard + Workbench follow).
     2) ACTIVE SOURCE: the runtime hard-switch (NVGate rig vs twin) -- starting the
        generator switches the source to twin automatically.
   Plus a live RAW SIGNAL waveform of the twin's last emit, the active-source feed,
   and a SIMULATED badge whenever the twin is the live source. Reuses PrismAPI
   (/api/twin, /api/source) + PrismLive (/ws). ASCII-only.
   ========================================================================== */
(function () {
  "use strict";

  function $(id) { return document.getElementById(id); }

  var SOURCE_LABELS = { nvgate: "NVGate Rig", twin: "Digital Twin" };
  var COND_LABELS = { normal: "Normal", outer_race: "Outer Race",
                      inner_race: "Inner Race", ball_fault: "Ball Fault" };
  var LOAD_LABELS = { none: "None", light: "Light", heavy: "Heavy" };
  var RPM_PRESETS = [300, 900, 1500, 2002, 3000];
  // emit cadence presets, in seconds (backend floor is 5s; 5 min is the default)
  var INTERVAL_PRESETS = [30, 60, 90, 120, 300, 600];

  var srcSel = { active: null, available: [], busy: false };
  var twin = { running: false, conditions: ["normal"], picked: null,
               loads: ["none", "light", "heavy"], pickedLoad: "none",
               pickedInterval: 300, status: null, busy: false };
  var waveCtrl = null;
  var tick = null;
  var rig = null;

  /* ---- helpers ---------------------------------------------------------- */
  function fmtInterval(s) {
    s = Math.round(s || 0);
    if (s % 60 === 0) return (s / 60) + " min";
    if (s < 60) return s + " s";
    return Math.floor(s / 60) + "m " + (s % 60) + "s";
  }
  function condLabel(c) { return COND_LABELS[c] || c; }

  /* ======================================================================
     TWIN GENERATOR
     ==================================================================== */
  function renderConditions() {
    var host = $("condition-switch"); if (!host) return;
    var disabled = twin.busy || twin.running;   // lock the choice while running
    var sel = twin.running && twin.status ? twin.status.condition : twin.picked;
    var btns = twin.conditions.map(function (c) {
      var on = c === sel;
      return '<button type="button" class="source-switch__opt' + (on ? " is-on" : "") +
        '" data-cond="' + c + '"' + (disabled ? " disabled" : "") +
        ' aria-pressed="' + (on ? "true" : "false") + '">' + condLabel(c) + '</button>';
    }).join("");
    host.innerHTML = '<div class="source-switch__seg" role="group" ' +
      'aria-label="Condition to recreate">' + btns + '</div>';
  }

  function renderLoads() {
    var host = $("load-switch"); if (!host) return;
    var disabled = twin.busy || twin.running;
    var sel = twin.running && twin.status ? twin.status.load : twin.pickedLoad;
    host.innerHTML = '<div class="source-switch__seg" role="group" aria-label="Shaft load">' +
      twin.loads.map(function (l) {
        var on = l === sel;
        return '<button type="button" class="source-switch__opt' + (on ? " is-on" : "") +
          '" data-load="' + l + '"' + (disabled ? " disabled" : "") +
          ' aria-pressed="' + (on ? "true" : "false") + '">' + (LOAD_LABELS[l] || l) + '</button>';
      }).join("") + '</div>';
  }

  function pickLoad(l) {
    if (twin.busy || twin.running) return;
    twin.pickedLoad = l; renderLoads(); syncRig();
  }

  function renderIntervals() {
    var host = $("interval-switch"); if (!host) return;
    // Cadence is the one control that stays live-editable while running -- it only
    // re-schedules emission, it doesn't change the signal. (busy = mid-swap only.)
    var disabled = twin.busy;
    var sel = twin.pickedInterval;   // applyStatus keeps this == the running interval
    host.innerHTML = '<div class="source-switch__seg" role="group" aria-label="Emit interval">' +
      INTERVAL_PRESETS.map(function (s) {
        var on = s === sel;
        return '<button type="button" class="source-switch__opt' + (on ? " is-on" : "") +
          '" data-interval="' + s + '"' + (disabled ? " disabled" : "") +
          ' aria-pressed="' + (on ? "true" : "false") + '">' + fmtInterval(s) + '</button>';
      }).join("") + '</div>';
  }

  function pickInterval(s) {
    if (twin.busy) return;
    twin.pickedInterval = s; renderIntervals(); renderStatus();
    if (twin.running) applyLiveInterval(s);      // re-schedule the running twin live
  }

  // Change the emit cadence without stopping: the backend's start() restarts the
  // loop cleanly, preserving the running condition/load/rpm.
  function applyLiveInterval(s) {
    twin.busy = true; renderIntervals();
    var rpmEl = $("twin-rpm");
    var rpm = rpmEl && rpmEl.value !== "" ? parseFloat(rpmEl.value)
              : (twin.status && twin.status.rpm) || null;
    window.PrismAPI.setTwin({ action: "start", condition: twin.picked, load: twin.pickedLoad,
                              rpm: (rpm && rpm > 0 ? rpm : null), interval_s: s })
      .then(function (st) { applyStatus(st); })
      .catch(function (e) { if (window.console) console.warn("interval change failed:", e); })
      .then(function () { twin.busy = false; renderIntervals(); });
  }

  /* ---- 3D rig sync ------------------------------------------------------- */
  function currentRpm() {
    var el = $("twin-rpm");
    if (el && el.value !== "") return parseFloat(el.value);
    if (twin.status && twin.status.rpm) return twin.status.rpm;
    return 2002;
  }
  function rigState() {
    var run = twin.running, s = twin.status || {};
    return {
      condition: run ? s.condition : twin.picked,
      load: run ? s.load : twin.pickedLoad,
      rpm: run ? s.rpm : currentRpm(),
      running: run,
    };
  }
  function syncRig() { if (rig && rig.supported) rig.setState(rigState()); }

  function renderToggle() {
    var b = $("twin-toggle"); if (!b) return;
    b.disabled = twin.busy || !twin.conditions.length;
    b.textContent = twin.busy ? (twin.running ? "Stopping..." : "Starting...")
      : (twin.running ? "Stop twin" : "Start twin");
    b.classList.toggle("btn--stop", twin.running && !twin.busy);
  }

  function renderRpm() {
    var el = $("twin-rpm"); if (!el) return;
    el.disabled = twin.busy || twin.running;       // locked while running
    // reflect the running/last rpm when the user is not editing the field
    var rpm = twin.status && twin.status.rpm;
    if (rpm != null && document.activeElement !== el) el.value = Math.round(rpm);
  }

  function setRpm(v) {
    var el = $("twin-rpm");
    if (el && !el.disabled) { el.value = Math.round(v); syncRig(); }
  }

  function renderStatus() {
    var st = twin.status || {};
    var set = function (id, v) { var el = $(id); if (el) el.textContent = v; };
    set("tw-state", twin.running ? "running" : "idle");
    var stEl = $("tw-state");
    if (stEl) stEl.className = twin.running ? "twin__on" : "";
    set("tw-cond", st.condition ? condLabel(st.condition) : "--");
    set("tw-load", st.load ? (LOAD_LABELS[st.load] || st.load) : "--");
    set("tw-cadence", st.interval_seconds ? "every " + fmtInterval(st.interval_seconds) : "--");
    set("tw-emitted", st.emitted != null ? st.emitted : 0);
    set("tw-file", st.last_file || "--");
    var cad = $("twin-cadence");
    if (cad) {
      var iv = twin.running && st.interval_seconds ? st.interval_seconds : twin.pickedInterval;
      cad.textContent = fmtInterval(iv);
    }
    renderCountdown();
  }

  function renderCountdown() {
    var el = $("tw-next"); if (!el) return;
    var st = twin.status || {};
    if (!twin.running || !st.last_emit_at || !st.interval_seconds) {
      el.textContent = twin.running ? "soon" : "--"; return;
    }
    var due = st.last_emit_at + st.interval_seconds;     // epoch seconds
    var rem = Math.round(due - Date.now() / 1000);
    if (rem <= 0) { el.textContent = "any moment"; return; }
    var m = Math.floor(rem / 60), s = rem % 60;
    el.textContent = (m > 0 ? m + "m " : "") + s + "s";
  }

  function renderWave() {
    var ph = $("wave-ph"), cv = $("twin-wave");
    var w = twin.status && twin.status.waveform;
    if (!cv || !window.PrismCharts) return;
    if (!w || !w.length) { if (ph) ph.style.display = ""; return; }
    if (ph) ph.style.display = "none";
    if (!waveCtrl) waveCtrl = window.PrismCharts.waveform(cv, w, { color: "--trace" });
    else waveCtrl.setData(w);
  }

  function applyStatus(st) {
    if (!st) return;
    twin.status = st;
    twin.running = !!st.running;
    if (st.conditions && st.conditions.length) twin.conditions = st.conditions;
    if (st.loads && st.loads.length) twin.loads = st.loads;
    if (twin.picked == null) twin.picked = st.condition || twin.conditions[0];
    if (twin.pickedLoad == null) twin.pickedLoad = st.load || twin.loads[0];
    if (twin.running) { twin.picked = st.condition; twin.pickedLoad = st.load; }
    if (twin.running && st.interval_seconds) twin.pickedInterval = Math.round(st.interval_seconds);
    renderConditions(); renderLoads(); renderIntervals(); renderToggle(); renderRpm();
    renderStatus(); renderWave(); syncRig();
    updateSimBadge();
  }

  function pickCondition(c) {
    if (twin.busy || twin.running) return;          // locked while running
    twin.picked = c; renderConditions(); syncRig();
  }

  function toggleTwin() {
    if (twin.busy) return;
    twin.busy = true; renderToggle(); renderConditions();
    var rpmEl = $("twin-rpm");
    var rpm = rpmEl && rpmEl.value !== "" ? parseFloat(rpmEl.value) : null;
    var p = twin.running
      ? window.PrismAPI.setTwin({ action: "stop" })
      : window.PrismAPI.setTwin({ action: "start", condition: twin.picked,
                                 load: twin.pickedLoad,
                                 rpm: (rpm && rpm > 0 ? rpm : null),
                                 interval_s: twin.pickedInterval });
    p.then(function (st) {
      applyStatus(st);
      if (!twin.running) { /* stopped */ }
      else { srcSel.active = "twin"; renderSwitch(); }   // start switched source
    }).catch(function (e) {
      var b = $("twin-toggle");
      if (b) { b.textContent = "Error -- retry"; }
      if (window.console) console.warn("twin toggle failed:", e);
    }).then(function () {
      twin.busy = false; renderToggle(); renderConditions(); renderLoads(); renderIntervals();
    });
  }

  function bindGenerator() {
    var cs = $("condition-switch");
    if (cs) cs.addEventListener("click", function (ev) {
      var btn = ev.target.closest ? ev.target.closest("[data-cond]") : null;
      if (btn) pickCondition(btn.getAttribute("data-cond"));
    });
    var ls = $("load-switch");
    if (ls) ls.addEventListener("click", function (ev) {
      var btn = ev.target.closest ? ev.target.closest("[data-load]") : null;
      if (btn) pickLoad(btn.getAttribute("data-load"));
    });
    var is = $("interval-switch");
    if (is) is.addEventListener("click", function (ev) {
      var btn = ev.target.closest ? ev.target.closest("[data-interval]") : null;
      if (btn) pickInterval(parseInt(btn.getAttribute("data-interval"), 10));
    });
    var rp = $("twin-rpm");
    if (rp) rp.addEventListener("input", syncRig);   // live-update the 3D rig
    var b = $("twin-toggle");
    if (b) b.addEventListener("click", toggleTwin);
  }

  /* ======================================================================
     3D RIG -- click a part to configure (bearing/shaft/load); a context menu
     opens at the click. Degrades to the controls above if WebGL is absent.
     ==================================================================== */
  function initRig() {
    var canvas = $("twin-rig");
    if (!canvas || !window.PrismRig) { showRigFallback(); return; }
    rig = window.PrismRig.create(canvas, { onPick: onRigPick });
    if (!rig || !rig.supported) { showRigFallback(); rig = null; return; }
    syncRig();
    document.addEventListener("click", function (ev) {
      var m = $("rig-menu");
      if (m && !m.hidden && !m.contains(ev.target) && ev.target.id !== "twin-rig") closeMenu();
    });
    document.addEventListener("keydown", function (ev) {
      if (ev.key === "Escape") closeMenu();
    });
  }
  function showRigFallback() {
    var fb = $("rig-fallback"), cv = $("twin-rig");
    if (fb) fb.hidden = false;
    if (cv) cv.style.display = "none";
  }

  function onRigPick(part, x, y) {
    var m = $("rig-menu"); if (!m) return;
    var html, title;
    if (twin.running) {
      html = '<p class="rig-menu__note mono">Stop the twin to change ' +
        (part === "shaft" ? "rpm" : part) + '.</p>';
      title = part.toUpperCase();
    } else if (part === "bearing") {
      title = "CONDITION";
      html = twin.conditions.map(function (c) {
        return menuItem("cond", c, COND_LABELS[c] || c, c === twin.picked);
      }).join("");
    } else if (part === "load") {
      title = "SHAFT LOAD";
      html = twin.loads.map(function (l) {
        return menuItem("load", l, LOAD_LABELS[l] || l, l === twin.pickedLoad);
      }).join("");
    } else {  // shaft -> rpm presets
      title = "SHAFT RPM";
      var cur = currentRpm();
      html = RPM_PRESETS.map(function (r) {
        return menuItem("rpm", r, r + " rpm", Math.round(cur) === r);
      }).join("");
    }
    m.innerHTML = '<p class="rig-menu__title mono">' + title + '</p>' + html;
    m.hidden = false;
    positionMenu(m, x, y);
  }

  function menuItem(act, val, label, on) {
    return '<button type="button" class="rig-menu__item' + (on ? " is-on" : "") +
      '" data-act="' + act + '" data-val="' + val + '">' + label + '</button>';
  }
  function positionMenu(m, x, y) {
    // Measure while invisible so the menu never flashes at the top-left corner,
    // then open toward whatever side has room and anchor the scale-in to the click.
    m.style.visibility = "hidden";
    m.style.left = "0px"; m.style.top = "0px";
    var w = m.offsetWidth, h = m.offsetHeight, pad = 10;
    var openLeft = x + pad + w > window.innerWidth - pad;
    var openUp = y + pad + h > window.innerHeight - pad;
    var px = openLeft ? x - w - pad : x + pad;
    var py = openUp ? y - h - pad : y + pad;
    m.style.left = Math.max(pad, Math.min(px, window.innerWidth - w - pad)) + "px";
    m.style.top = Math.max(pad, Math.min(py, window.innerHeight - h - pad)) + "px";
    m.style.transformOrigin = (openUp ? "bottom " : "top ") + (openLeft ? "right" : "left");
    m.style.visibility = "";
  }
  function closeMenu() { var m = $("rig-menu"); if (m) m.hidden = true; }

  function bindMenu() {
    var m = $("rig-menu"); if (!m) return;
    m.addEventListener("click", function (ev) {
      var btn = ev.target.closest ? ev.target.closest("[data-act]") : null;
      if (!btn) return;
      var act = btn.getAttribute("data-act"), val = btn.getAttribute("data-val");
      if (act === "cond") pickCondition(val);
      else if (act === "load") pickLoad(val);
      else if (act === "rpm") setRpm(parseFloat(val));
      closeMenu();
    });
  }

  function loadTwin() {
    if (!window.PrismAPI.getTwin) return;
    window.PrismAPI.getTwin().then(function (st) {
      var b = $("twin-toggle"); if (b) b.disabled = false;
      applyStatus(st);
    }).catch(function () {
      var b = $("twin-toggle");
      if (b) { b.disabled = true; b.textContent = "Twin unavailable"; }
    });
  }

  /* ======================================================================
     ACTIVE SOURCE switch (runtime hard-switch)
     ==================================================================== */
  function renderSwitch() {
    var host = $("source-switch"); if (!host) return;
    if (!srcSel.available.length) { host.hidden = true; renderActiveLabel(); return; }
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
    renderActiveLabel(); highlightAbout(); updateSimBadge();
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
    }).catch(function () { /* keep prior active */ })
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

  function updateSimBadge() {
    var b = $("twin-simbadge"); if (!b) return;
    var sim = srcSel.active === "twin" || twin.running;
    b.hidden = !sim;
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
    bindGenerator(); bindSwitch(); bindMenu();
    renderLoads(); renderIntervals(); initRig();
    loadTwin(); loadSource();

    window.PrismLive.start();
    window.PrismLive.subscribe(function (state) {
      setLed(state.connected);
      renderFeed(state.feed);
      if (state.twin) applyStatus(state.twin);          // engine emit/start/stop
      if (state.source && !srcSel.busy && state.source !== srcSel.active) {
        srcSel.active = state.source; renderSwitch();    // a switch from another tab
      }
    });

    tick = setInterval(renderCountdown, 1000);           // live next-reading countdown

    var y = document.querySelector("[data-year]");
    if (y) y.textContent = String(new Date().getFullYear());
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
