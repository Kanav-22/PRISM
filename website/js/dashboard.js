/* ============================================================================
   dashboard.js -- PRISM live monitor. Ports the React Dashboard + BenchSchematic
   to vanilla: a config-driven SVG mimic of the ZHT1 rig, the current machine
   state (health ring), a health trend, and a live diagnosis feed -- all on the
   existing data layer (PrismAPI / PrismLive / PrismCharts). ASCII-only.
   ========================================================================== */
(function () {
  "use strict";

  function $(id) { return document.getElementById(id); }
  var C = window.PrismCharts;
  var BENCH = null;          // /api/bench metadata
  var trendCtrl = null;

  /* ---- health-index ring (port of HealthRing) -------------------------- */
  function healthRing(value, size) {
    size = size || 120;
    var v = (value == null) ? 0 : Math.max(0, Math.min(100, value));
    var cx = size / 2, r = size / 2 - 9;
    var circ = 2 * Math.PI * r, off = circ * (1 - v / 100);
    var col = v >= 70 ? "--ok" : v >= 45 ? "--watch" : v >= 20 ? "--warn" : "--crit";
    return '<svg class="ring" width="' + size + '" height="' + size + '" viewBox="0 0 ' + size + ' ' + size + '" aria-hidden="true">' +
      '<circle cx="' + cx + '" cy="' + cx + '" r="' + r + '" class="ring__bg"/>' +
      '<circle cx="' + cx + '" cy="' + cx + '" r="' + r + '" class="ring__fg" ' +
      'style="stroke:var(' + col + ');stroke-dasharray:' + circ.toFixed(1) +
      ';stroke-dashoffset:' + off.toFixed(1) + '" transform="rotate(-90 ' + cx + ' ' + cx + ')"/>' +
      '<text x="' + cx + '" y="' + cx + '" class="ring__val" text-anchor="middle" dominant-baseline="central">' +
      (value == null ? "--" : Math.round(v)) + '</text></svg>';
  }

  /* ---- bench schematic (port of BenchSchematic.tsx) -------------------- */
  var ISO_CLASS = { A: "iso-ok", B: "iso-ok", C: "iso-warn", D: "iso-crit" };

  function pedestal(cx, fault) {
    return '<g class="bench__ped' + (fault ? " is-fault" : "") + '">' +
      '<rect x="' + (cx - 34) + '" y="246" width="68" height="26" rx="2" class="bench__metal"/>' +
      '<path d="M ' + (cx - 26) + ' 246 L ' + (cx - 26) + ' 214 Q ' + cx + ' 130 ' +
      (cx + 26) + ' 214 L ' + (cx + 26) + ' 246 Z" class="bench__metal"/>' +
      '<circle cx="' + cx + '" cy="200" r="15" class="bench__bore"/>' +
      '<circle cx="' + cx + '" cy="200" r="7" class="bench__shaftend"/></g>';
  }

  function benchSVG(bench, st) {
    var chans = (bench && bench.channels) || [];
    function role(r) { return chans.filter(function (c) { return c.role === r; }); }
    var acc = role("model")[0], vel = role("iso")[0], probes = role("orbit");
    var rpm = st.rpm, fault = st.faultFamily;
    // Stop the disc when the link is down OR the reading stream has paused, so
    // the schematic animation stays in sync with live readings.
    var spinSec = (rpm && rpm > 0 && !st.linkDown && !st.paused) ? Math.max(1200 / rpm, 0.4) : null;
    var isoCls = st.isoZone ? (ISO_CLASS[String(st.isoZone).trim().toUpperCase().charAt(0)] || "iso-na") : "iso-na";
    var fins = "", slots = "", holes = "";
    for (var i = 0; i < 24; i++) slots += '<rect x="' + (56 + i * 36) + '" y="277" width="18" height="6" rx="2" class="bench__slot"/>';
    for (i = 0; i < 7; i++) fins += '<line x1="' + (84 + i * 16) + '" y1="160" x2="' + (84 + i * 16) + '" y2="210" class="bench__fin"/>';
    [0, 60, 120, 180, 240, 300].forEach(function (a) {
      var rad = a * Math.PI / 180;
      holes += '<circle cx="' + (500 + 42 * Math.cos(rad)).toFixed(1) + '" cy="' + (200 + 42 * Math.sin(rad)).toFixed(1) + '" r="5" class="bench__hole"/>';
    });
    function lbl(el, fb) { return el ? (el.name.toUpperCase() + " (" + el.unit + ")") : fb; }

    var svg = '<svg class="bench__svg" viewBox="0 0 960 340" role="img" aria-label="ZHT1 bench schematic">' +
      '<rect x="40" y="272" width="880" height="16" rx="2" class="bench__rail"/>' + slots +
      '<g class="bench__motor"><rect x="70" y="150" width="130" height="122" rx="8" class="bench__metal"/>' + fins +
      '<rect x="118" y="130" width="34" height="18" rx="3" class="bench__vel ' + isoCls + '"/></g>' +
      '<rect x="200" y="196" width="680" height="8" class="bench__shaft"/>' +
      '<rect x="208" y="182" width="12" height="36" rx="2" class="bench__metal"/>' +
      '<rect x="224" y="182" width="12" height="36" rx="2" class="bench__metal"/>' +
      pedestal(290, !!fault) +
      '<rect x="281" y="158" width="18" height="22" rx="2" class="bench__sensor"/>' +
      '<rect x="288" y="150" width="4" height="8" class="bench__sensor"/>' +
      '<g class="bench__discrot' + (spinSec ? " is-spinning" : "") + '"' +
      (spinSec ? ' style="animation-duration:' + spinSec.toFixed(2) + 's"' : "") + '>' +
      '<circle cx="500" cy="200" r="62" class="bench__disc"/>' + holes +
      '<circle cx="500" cy="200" r="10" class="bench__hub"/>' +
      '<line x1="500" y1="200" x2="500" y2="144" class="bench__key"/></g>' +
      pedestal(660, !!fault) +
      '<g class="bench__probes"><rect x="800" y="150" width="10" height="122" rx="2" class="bench__metal"/>' +
      '<rect x="760" y="150" width="50" height="8" rx="2" class="bench__metal"/>' +
      '<rect x="772" y="158" width="6" height="28" class="bench__probe"/>' +
      '<line x1="775" y1="186" x2="775" y2="194" class="bench__gapline"/>' +
      '<line x1="808" y1="238" x2="788" y2="212" class="bench__probe-x"/>' +
      '<text x="762" y="176" text-anchor="end" class="bench__axis">Y</text>' +
      '<text x="818" y="234" class="bench__axis">X</text></g>' +
      '<line x1="135" y1="112" x2="135" y2="128" class="bench__leader"/>' +
      '<text x="135" y="104" text-anchor="middle" class="bench__label">' + lbl(vel, "VEL") + '</text>' +
      '<line x1="290" y1="112" x2="290" y2="148" class="bench__leader"/>' +
      '<text x="290" y="104" text-anchor="middle" class="bench__label">' + lbl(acc, "ACC") + '</text>' +
      '<line x1="805" y1="112" x2="805" y2="148" class="bench__leader"/>' +
      '<text x="805" y="104" text-anchor="middle" class="bench__label">' +
      (probes.length ? probes.map(function (p) { return p.name.toUpperCase(); }).join(" / ") : "DIS1 / DIS2") + '</text>' +
      '<text x="135" y="316" text-anchor="middle" class="bench__caption">MOTOR</text>' +
      '<text x="290" y="316" text-anchor="middle" class="bench__caption">BEARING DE</text>' +
      '<text x="500" y="316" text-anchor="middle" class="bench__caption">ROTOR DISC</text>' +
      '<text x="660" y="316" text-anchor="middle" class="bench__caption">BEARING NDE</text>' +
      '<text x="805" y="316" text-anchor="middle" class="bench__caption">PROBE RAIL</text>' +
      '<text x="500" y="80" text-anchor="middle" class="bench__rpm">' + (rpm && rpm > 0 ? Math.round(rpm) + " RPM" : "-- RPM") + '</text>' +
      '<text x="500" y="98" text-anchor="middle" class="bench__caption">SHAFT SPEED</text>' +
      (fault ? '<text x="500" y="116" text-anchor="middle" class="bench__faulttag">' + fault + ' SIGNATURE</text>' : "") +
      '</svg>';

    var meta = bench ? ("bearing " + (bench.bearing.part_number || "n/a") +
      (bench.bearing.estimated ? " - geometry ESTIMATED" : (bench.bearing.serial && bench.bearing.serial !== "unknown" ? " - sn " + bench.bearing.serial : ""))) : "bearing metadata loading...";
    var rootCls = ["bench", st.severity ? "sev-" + st.severity : "", st.linkDown ? "is-down" : ""].filter(Boolean).join(" ");
    return '<div class="' + rootCls + '">' + svg +
      '<p class="bench__meta mono">' + meta + '</p>' +
      '<p class="bench__note">Single accelerometer on the drive-end pedestal - a confirmed fault family ' +
      'lights both bearings; location is not resolved per-pedestal. Disc spin slowed ~20x.</p></div>';
  }

  /* ---- derive current state from the live store ------------------------ */
  function dominantFamily(report) {
    if (!report || !report.fault_families) return null;
    var best = null, bestAmp = -Infinity;
    Object.keys(report.fault_families).forEach(function (fam) {
      var info = report.fault_families[fam];
      if (info && info.confirmed && info.max_amp > bestAmp) { best = fam; bestAmp = info.max_amp; }
    });
    return best;
  }

  /* fallback when only a summary row is known (WS 'latest' has no fault_families):
     map the verdict class to its bearing fault family so the schematic still lights. */
  var VERDICT_FAMILY = { outer_race: "BPFO", inner_race: "BPFI", ball_fault: "BSF" };
  function faultFamilyOf(state, cur) {
    return dominantFamily(state.latest) || (cur ? (VERDICT_FAMILY[cur.verdict] || null) : null);
  }

  function currentFrom(state) {
    var r = state.latest;
    if (!r) return null;
    // a full web report has nested shaft/iso; a WS 'latest' summary row is flat
    var rpm = (r.shaft && r.shaft.rpm != null) ? r.shaft.rpm : (r.shaft_rpm != null ? r.shaft_rpm : null);
    var zone = (r.iso && r.iso.zone) ? r.iso.zone : (r.iso_zone || null);
    var v = (r.iso && r.iso.v_rms_mm_s != null) ? r.iso.v_rms_mm_s : null;
    return {
      severity: r.severity || "", verdict: r.verdict || "--",
      health: r.health_index, rpm: rpm, isoZone: zone, isoV: v,
      file: r.file || r.source_file || r.source || null, report: r,
    };
  }

  /* ---- renderers ------------------------------------------------------- */
  // Skip the (heavy) SVG rebuild when none of its inputs changed. The live
  // subscribe fires on every WS emit -- including idle-heartbeat flips and
  // source switches -- but the schematic only depends on the fields below, so
  // a signature compare avoids re-stringifying ~100 SVG nodes for nothing.
  var lastBenchSig = null;
  function renderSchematic(state) {
    var cur = currentFrom(state);
    var host = $("bench-host"); if (!host) return;
    var args = {
      severity: cur ? cur.severity : null,
      rpm: cur ? cur.rpm : null,
      isoZone: cur ? cur.isoZone : null,
      faultFamily: faultFamilyOf(state, cur),
      linkDown: state.connected === false,
      paused: state.idle === true,
    };
    // include BENCH identity: a one-time null->loaded transition must repaint
    var sig = (BENCH ? "b" : "-") + "|" + args.severity + "|" + args.rpm + "|" +
      args.isoZone + "|" + args.faultFamily + "|" + args.linkDown + "|" + args.paused;
    if (sig === lastBenchSig) return;
    lastBenchSig = sig;
    host.innerHTML = benchSVG(BENCH, args);
  }

  var lastStateSig = null;
  function renderState(state) {
    var host = $("state-host"); if (!host) return;
    var cur = currentFrom(state);
    var sSig = cur ? [cur.severity, cur.verdict, cur.health, cur.rpm, cur.isoZone, cur.isoV, cur.file].join("|")
                   : (state.connected ? "conn" : (state.nextRetryAt == null ? "init" : "down"));
    if (sSig === lastStateSig) return;
    lastStateSig = sSig;
    if (!cur) {
      // While the socket is still connecting and no reading has arrived, show a
      // skeleton that mirrors the loaded state card's shape so the panel reads
      // as "loading" rather than empty; swap to a message once we know status.
      if (state.connected === false && state.nextRetryAt == null) {
        host.innerHTML =
          '<div class="dash__state" aria-busy="true">' +
          '<div class="skeleton skeleton--line is-short"></div>' +
          '<div class="skeleton skeleton--line" style="height:1.6rem"></div>' +
          '<div class="skeleton skeleton--line"></div>' +
          '<div class="skeleton skeleton--line is-short"></div></div>';
        return;
      }
      var msg = state.connected ? "Connected - no diagnoses yet. Drop a recording in the watched folder or run one in the Workbench."
        : "Live link down - reconnecting...";
      host.innerHTML = '<p class="dash__placeholder mono">' + msg + '</p>';
      return;
    }
    var isoText = cur.isoZone ? ("ISO " + cur.isoZone + (cur.isoV != null ? " - " + cur.isoV.toFixed(1) + " mm/s" : "")) : "ISO n/a";
    var rpmText = (cur.rpm != null && cur.rpm > 0) ? " - " + Math.round(cur.rpm) + " rpm" : "";
    host.innerHTML =
      '<div class="dash__state sev-' + (cur.severity || "unknown") + '">' +
      '<span class="badge">' + (cur.severity || "unknown").toUpperCase() + '</span>' +
      '<h2 class="mono dash__verdict">' + cur.verdict + '</h2>' +
      '<div class="dash__ring">' + healthRing(cur.health, 124) + '<span class="dash__ringlabel mono">health index</span></div>' +
      '<p class="mono dash__meta">' + isoText + rpmText + '</p>' +
      (cur.file ? '<p class="muted mono dash__meta">' + cur.file + '</p>' : "") +
      '</div>';
  }

  function renderTrend(rows) {
    var ph = $("trend-ph"), canvas = $("trend-chart"), sub = $("trend-sub");
    if (!canvas) return;
    if (!rows || rows.length === 0) { if (ph) ph.style.display = ""; canvas.style.display = "none"; if (sub) sub.textContent = ""; return; }
    if (ph) ph.style.display = "none"; canvas.style.display = "";
    var ordered = rows.slice().reverse();   // oldest -> newest
    var ys = ordered.map(function (r) { return r.health_index == null ? 0 : r.health_index; });
    var xs = ordered.map(function (_, i) { return i; });
    if (sub) sub.textContent = rows.length + " diagnoses";
    if (trendCtrl && trendCtrl.setData) trendCtrl.setData({ x: xs, y: ys });
    else trendCtrl = C.curve(canvas, { x: xs, y: ys }, { color: "--trace", ymin: 0, ymax: 100, xdp: 0 });
  }

  var lastFeedSig = null;
  function renderFeed(feed) {
    var ph = $("feed-ph"), list = $("feed-list");
    if (!list) return;
    // the feed array is replaced wholesale on each new diagnosis; memoize the
    // map->HTML work so idle-heartbeat / source emits don't re-stringify it.
    var fSig = (feed || []).map(function (f) { return (f.diagnosis_id != null ? f.diagnosis_id : f.at) + ":" + f.severity; }).join(",");
    if (fSig === lastFeedSig) return;
    lastFeedSig = fSig;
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

  function setLed(connected, idle) {
    var led = $("dash-led"), txt = $("dash-led-txt");
    if (!led) return;
    var st = !connected ? "closed" : (idle ? "idle" : "open");
    led.className = "led led--" + st;
    if (txt) txt.textContent = !connected ? "reconnecting" : (idle ? "paused" : "live");
  }

  /* ---- input-source switch (NVGate rig vs digital twin) ---------------- */
  var SOURCE_LABELS = { nvgate: "NVGate Rig", twin: "Digital Twin" };
  var srcSel = { active: null, available: [], busy: false };

  function renderSourceSwitch() {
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
  }

  function switchSource(name) {
    if (srcSel.busy || name === srcSel.active) return;
    // Optimistic: flip the toggle to the target immediately so the interaction
    // feels instant, then reconcile with the server's answer (or roll back to
    // the prior source if the switch fails).
    var prevActive = srcSel.active;
    srcSel.busy = true; srcSel.active = name; renderSourceSwitch();
    window.PrismAPI.setSource(name).then(function (r) {
      srcSel.active = r.active;
      srcSel.available = r.available || srcSel.available;
    }).catch(function () { srcSel.active = prevActive; /* roll back on failure */ })
      .then(function () { srcSel.busy = false; renderSourceSwitch(); });
  }

  function bindSourceSwitch() {
    var host = $("source-switch"); if (!host) return;
    host.addEventListener("click", function (ev) {
      var btn = ev.target.closest ? ev.target.closest("[data-source]") : null;
      if (btn) switchSource(btn.getAttribute("data-source"));
    });
  }

  function loadSource() {
    window.PrismAPI.getSource().then(function (r) {
      srcSel.active = r.active; srcSel.available = r.available || [];
      renderSourceSwitch();
    }).catch(function () {});
  }

  /* ---- boot ------------------------------------------------------------ */
  function boot() {
    if (!C || !window.PrismLive || !window.PrismAPI) return;
    renderSchematic({ latest: null, connected: false });
    bindSourceSwitch();
    loadSource();

    window.PrismAPI.bench().then(function (b) {
      BENCH = b;
      if (b && b.rig) $("dash-rig").textContent = b.rig;
      renderSchematic(window.PrismLive.state());
    }).catch(function () {});

    var lastFeedLen = -1;
    function loadRows() {
      window.PrismAPI.diagnoses(40).then(function (r) { renderTrend((r && r.diagnoses) || []); })
        .catch(function () { renderTrend([]); });
    }
    loadRows();

    window.PrismLive.start();
    window.PrismLive.subscribe(function (state) {
      setLed(state.connected);
      renderSchematic(state);
      renderState(state);
      renderFeed(state.feed);
      if (state.feed.length !== lastFeedLen) { lastFeedLen = state.feed.length; loadRows(); }
      // a switch from another tab/client arrives over /ws -> keep the toggle in sync
      if (state.source && !srcSel.busy && state.source !== srcSel.active) {
        srcSel.active = state.source; renderSourceSwitch();
      }
    });

    var y = document.querySelector("[data-year]");
    if (y) y.textContent = String(new Date().getFullYear());
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
