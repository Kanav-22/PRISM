/* ============================================================================
   home.js -- PRISM landing interactions (classic script, no dependencies):
     1. ENVELOPE TUNER -- scrub RPM, the real BPFO comb + physics lines move,
        a 2D bearing spins at the set speed.
     2. DRAG-TO-COMPARE -- reveal defective vs healthy envelope with a handle.
     3. telemetry ticker.
   All real ZHT1 data (window.PRISM_SWEEP / window.PRISM_SITE). Degrades safely.
   ========================================================================== */
(function () {
  "use strict";
  var C = window.PrismCharts;
  var SWEEP = window.PRISM_SWEEP || null;
  var SITE = window.PRISM_SITE || null;
  var REDUCE = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* --------------------------------------------------------- TUNER -------- */
  function initTuner() {
    if (!C || !SWEEP || !SWEEP.speeds || !SWEEP.speeds.length) return;
    var speeds = SWEEP.speeds.slice().sort(function (a, b) { return a.rpm - b.rpm; });
    var fmax = SWEEP.fmax_hz || 620;
    var range = document.getElementById("rpm-range");
    var specCanvas = document.getElementById("tuner-spec");
    if (!range || !specCanvas) return;
    range.max = String(speeds.length - 1);

    function dataAt(i) {
      var s = speeds[i];
      return { f: s.env.f, a: s.env.a, fmax: fmax,
               faults: { shaft: s.faults.shaft, BPFO: s.faults.BPFO, BPFI: s.faults.BPFI } };
    }
    var ctrl = C.spectrum(specCanvas, dataAt(+range.value), { fmax: fmax, harmonics: 4, color: "--trace" });

    // build slider ticks (every other speed to avoid crowding)
    var ticks = document.getElementById("rpm-ticks");
    if (ticks) ticks.innerHTML = speeds.map(function (s, i) {
      return "<span>" + (i % 2 === 0 ? s.rpm : "") + "</span>";
    }).join("");

    var spin = { rpm: speeds[+range.value].rpm };
    function update() {
      var i = Math.max(0, Math.min(speeds.length - 1, +range.value));
      var s = speeds[i];
      ctrl.setData(dataAt(i));
      spin.rpm = s.rpm;
      var rv = document.getElementById("rpm-val"); if (rv) rv.textContent = s.rpm;
      var fv = document.getElementById("fr-val"); if (fv) fv.textContent = s.fr.toFixed(1);
      range.setAttribute("aria-valuetext", s.rpm + " rpm");
      var read = document.getElementById("tuner-read");
      if (read) {
        var fam = [["BPFO", "--bpfo"], ["BPFI", "--bpfi"], ["FTF", "--ftf"], ["BSF", "--bsf"]];
        read.innerHTML = fam.map(function (k) {
          return '<dt style="color:var(' + k[1] + ')">' + k[0] + '</dt><dd>' +
            s.faults[k[0]].toFixed(1) + ' Hz</dd>';
        }).join("");
      }
    }
    // Coalesce slider redraws to one per animation frame: the range "input"
    // event can fire many times per frame during a fast drag, and each update()
    // does a full canvas redraw. rAF aligns the work to the paint cycle and
    // drops superseded frames, keeping the drag smooth.
    var rafPending = false;
    function onInput() {
      if (rafPending) return;
      rafPending = true;
      requestAnimationFrame(function () { rafPending = false; update(); });
    }
    range.addEventListener("input", onInput);
    update();

    // 2D bearing that spins at the set speed (visual feedback)
    var bc = document.getElementById("dial-bearing");
    if (bc) {
      var bx = bc.getContext("2d"), dpr = Math.min(window.devicePixelRatio || 1, 2);
      var SZ = 64; bc.width = SZ * dpr; bc.height = SZ * dpr; bx.scale(dpr, dpr);
      var ang = 0, running = false, visible = true;
      function ball(cx, cy, r, col) { bx.beginPath(); bx.arc(cx, cy, r, 0, 7); bx.fillStyle = col; bx.fill(); }
      function draw() {
        bx.clearRect(0, 0, SZ, SZ);
        var cx = SZ / 2, cy = SZ / 2;
        bx.strokeStyle = C.css("--signal"); bx.lineWidth = 2;
        bx.beginPath(); bx.arc(cx, cy, 27, 0, 7); bx.stroke();           // outer race
        bx.strokeStyle = C.css("--line-3"); bx.lineWidth = 1.4;
        bx.beginPath(); bx.arc(cx, cy, 11, 0, 7); bx.stroke();           // inner race
        var green = C.css("--trace");
        for (var b = 0; b < 8; b++) {
          var a = ang + (b / 8) * Math.PI * 2;
          ball(cx + Math.cos(a) * 19, cy + Math.sin(a) * 19, 3.4, green);
        }
        bx.fillStyle = C.css("--ink"); ball(cx, cy, 3, C.css("--ink"));
      }
      function loop() {
        if (!running) return;
        ang += (spin.rpm / 3000) * 0.16;   // visual speed scaled to set rpm
        draw(); requestAnimationFrame(loop);
      }
      function run(on) { if (on && !running && !REDUCE) { running = true; loop(); } else if (!on) running = false; }
      if ("IntersectionObserver" in window)
        new IntersectionObserver(function (e) { visible = e[0].isIntersecting; run(visible && !document.hidden); }, { threshold: 0.05 }).observe(bc);
      document.addEventListener("visibilitychange", function () { run(visible && !document.hidden); });
      draw(); if (!REDUCE) run(true);
    }
  }

  /* --------------------------------------------------- DRAG-TO-COMPARE ---- */
  function initCompare() {
    if (!C || !SITE || !SITE.cases) return;
    var stage = document.getElementById("compare-stage");
    var back = document.getElementById("cmp-back");   // healthy
    var front = document.getElementById("cmp-front");  // defective
    var handle = document.getElementById("cmp-handle");
    if (!stage || !back || !front) return;
    var H = SITE.cases.healthy, Dd = SITE.cases.defective;
    if (H && H.envelope) C.spectrum(back, { f: H.envelope.f, a: H.envelope.a }, { fmax: 400, color: "--trace" });
    if (Dd && Dd.envelope) C.spectrum(front, { f: Dd.envelope.f, a: Dd.envelope.a },
      { fmax: 400, color: "--bpfo", faults: { BPFO: Dd.faults.BPFO }, harmonics: 4 });

    function setSplit(pct) {
      pct = Math.max(4, Math.min(96, pct));
      stage.style.setProperty("--split", pct + "%");
      if (handle) handle.setAttribute("aria-valuenow", Math.round(pct));
    }
    setSplit(52);
    var dragging = false;
    function fromEvent(e) {
      var r = stage.getBoundingClientRect();
      setSplit(((e.clientX - r.left) / r.width) * 100);
    }
    stage.addEventListener("pointerdown", function (e) { dragging = true; stage.setPointerCapture(e.pointerId); fromEvent(e); });
    stage.addEventListener("pointermove", function (e) { if (dragging) fromEvent(e); });
    function end(e) { dragging = false; try { stage.releasePointerCapture(e.pointerId); } catch (er) {} }
    stage.addEventListener("pointerup", end); stage.addEventListener("pointercancel", end);
    if (handle) handle.addEventListener("keydown", function (e) {
      var cur = parseFloat(handle.getAttribute("aria-valuenow")) || 50;
      if (e.key === "ArrowLeft") { setSplit(cur - 4); e.preventDefault(); }
      else if (e.key === "ArrowRight") { setSplit(cur + 4); e.preventDefault(); }
    });
  }

  /* --------------------------------------------------------- TICKER ------- */
  function initTicker() {
    var track = document.getElementById("ticker-track"); if (!track) return;
    var f = (SITE && SITE.cases && SITE.cases.defective) ? SITE.cases.defective.faults : { shaft: 25, BPFO: 76.3, BPFI: 123.7, FTF: 9.5, BSF: 49.8 };
    var items = [
      ["1X", (f.shaft || 25).toFixed(1) + " Hz"],
      ["BPFO", (f.BPFO || 76.3).toFixed(1) + " Hz", 1],
      ["BPFI", (f.BPFI || 123.7).toFixed(1) + " Hz", 1],
      ["FTF", (f.FTF || 9.5).toFixed(1) + " Hz", 1],
      ["BSF", (f.BSF || 49.8).toFixed(1) + " Hz", 1],
      ["fs", "51.2 kHz"], ["bearing", "SKF 6203 // Nb 8"],
      ["speeds", "300-3000 rpm"], ["model", "transformer // macro-F1 0.992"],
      ["rule", "physics is ground truth"]
    ];
    var html = items.map(function (it) {
      return "<span>" + it[0] + ' <b class="' + (it[2] ? "amber" : "") + '">' + it[1] + "</b></span>";
    }).join('<span style="color:var(--faint)">/</span>');
    track.innerHTML = html + '<span style="color:var(--faint)">/</span>' + html;
  }

  function boot() { initTuner(); initCompare(); initTicker(); }
  if (document.readyState !== "loading") boot();
  else document.addEventListener("DOMContentLoaded", boot);
})();
