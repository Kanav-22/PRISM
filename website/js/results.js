/* ============================================================================
   results.js -- PRISM Signal Lab. Builds every instrument chart from REAL
   ZHT1 site data and switches the WHOLE lab between the healthy and defective
   bearing via a segmented control. Plain classic script (PrismCharts is a
   window global). Defensively no-ops if window.PRISM_SITE is absent.
   ========================================================================== */
(function () {
  "use strict";

  var SITE = window.PRISM_SITE || null;
  var C = window.PrismCharts || null;
  var CUR = "defective"; // default to defective so the fault is visible

  function num(v, dp) { return (v == null ? 0 : v).toFixed(dp == null ? 1 : dp); }
  function $(id) { return document.getElementById(id); }
  function caseData() { return SITE && SITE.cases ? SITE.cases[CUR] : null; }

  /* ---- attribution -> bar items (1X, FTF, BPFO, BPFI, BSF) ---------------- */
  function attributionItems(c) {
    var a = (c && c.attribution) || {};
    return [
      { label: "1X",   value: a.shaft || 0, color: "--shaft" },
      { label: "FTF",  value: a.FTF   || 0, color: "--ftf" },
      { label: "BPFO", value: a.BPFO  || 0, color: "--bpfo" },
      { label: "BPFI", value: a.BPFI  || 0, color: "--bpfi" },
      { label: "BSF",  value: a.BSF   || 0, color: "--bsf" }
    ];
  }

  /* ---- per-case verdict copy (physics is ground truth) -------------------- */
  var VERDICT = {
    healthy: {
      sevClass: "is-normal", sev: "normal", label: "no bearing fault confirmed",
      headline: "1X dominates; no BPFO / BPFI comb above the envelope floor -- physics and model AGREE.",
      physics: "normal", model: "normal", agree: true,
      note: "ISO zone scores OVERALL band-limited vibration; it is independent of bearing-fault confirmation."
    },
    defective: {
      sevClass: "is-critical", sev: "critical", label: "outer race",
      headline: "BPFO comb confirmed in the Hilbert envelope -- physics and model AGREE.",
      physics: "outer_race", model: "outer_race", agree: true,
      note: "ISO zone scores OVERALL band-limited vibration; it confirms severity, not the fault family."
    }
  };

  /* ---- build all chart controllers once, keyed by id --------------------- */
  var ctrl = {};
  function build() {
    if (!C) return;
    var c = caseData(); if (!c) return;

    if ($("c-wave"))
      ctrl.wave = C.waveform($("c-wave"), c.wave, {});
    if ($("c-spec"))
      ctrl.spec = C.spectrum($("c-spec"), c.spectrum, { faults: c.faults, fmax: 400, harmonics: 1 });
    if ($("c-env"))
      ctrl.env = C.spectrum($("c-env"), c.envelope, { faults: c.faults, fmax: 400, harmonics: 1 });
    if ($("c-orbit"))
      ctrl.orbit = C.orbit($("c-orbit"), c.orbit, {});
    if ($("c-spectro"))
      ctrl.spectro = C.spectrogram($("c-spectro"), c.spectrogram, {});
    if ($("c-sk"))
      ctrl.sk = C.curve($("c-sk"), { x: c.sk.f, y: c.sk.a }, { color: "--ion", threshold: 1, xunit: " Hz" });
    if ($("c-cep"))
      ctrl.cep = C.curve($("c-cep"), { x: c.cepstrum.q, y: c.cepstrum.a }, { color: "--signal", xunit: " ms", xdp: 0 });
    if ($("c-iso"))
      ctrl.iso = C.isoGauge($("c-iso"), c.iso, {});
    if ($("c-bars"))
      ctrl.bars = C.bars($("c-bars"), attributionItems(c), { dp: 0 });
  }

  /* ---- push the current case into every controller ----------------------- */
  function render() {
    var c = caseData(); if (!c) return;
    if (ctrl.wave)    ctrl.wave.setData(c.wave);
    if (ctrl.orbit)   ctrl.orbit.setData(c.orbit);
    if (ctrl.spectro) ctrl.spectro.setData(c.spectrogram);
    if (ctrl.sk)      ctrl.sk.setData({ x: c.sk.f, y: c.sk.a });
    if (ctrl.cep)     ctrl.cep.setData({ x: c.cepstrum.q, y: c.cepstrum.a });
    if (ctrl.iso)     ctrl.iso.setData(c.iso);
    if (ctrl.bars)    ctrl.bars.setData(attributionItems(c));
    // spectrum/envelope carry per-case fault lines via opts -> rebuild fully
    if (C && $("c-spec")) {
      if (ctrl.spec) ctrl.spec.stop();
      ctrl.spec = C.spectrum($("c-spec"), c.spectrum, { faults: c.faults, fmax: 400, harmonics: 1 });
    }
    if (C && $("c-env")) {
      if (ctrl.env) ctrl.env.stop();
      ctrl.env = C.spectrum($("c-env"), c.envelope, { faults: c.faults, fmax: 400, harmonics: 1 });
    }
    updateText(c);
  }

  /* ---- verdict banner + captions + geometry ------------------------------ */
  function setCap(id, html) { var el = $(id); if (el) el.innerHTML = html; }

  function updateText(c) {
    var v = VERDICT[CUR];
    var band = (c.envelope && c.envelope.band_hz) || [2000, 8000];
    var bandLo = (band[0] / 1000).toFixed(1), bandHi = (band[1] / 1000).toFixed(1);

    // verdict banner
    var banner = $("verdict");
    if (banner) {
      banner.classList.remove("is-normal", "is-critical", "is-warning", "is-watch");
      banner.classList.add(v.sevClass);
    }
    if ($("vb-eyebrow")) $("vb-eyebrow").textContent = "VERDICT // " + CUR.toUpperCase();
    if ($("vb-file")) $("vb-file").textContent = (c.meta && c.meta.file) || "";
    if ($("vb-label")) $("vb-label").textContent = v.label;
    if ($("vb-headline")) $("vb-headline").innerHTML = v.headline;
    if ($("vb-zone")) $("vb-zone").textContent = c.iso ? c.iso.zone : "-";
    if ($("vb-rms")) $("vb-rms").textContent = (c.iso ? num(c.iso.rms_mms, 2) : "-") + " mm/s";
    if ($("vb-sev")) $("vb-sev").textContent = v.sev;
    if ($("vb-note")) $("vb-note").textContent = v.note;

    // model vs physics
    if ($("mvp-physics")) $("mvp-physics").textContent = v.physics;
    if ($("mvp-model")) $("mvp-model").textContent = v.model;
    if ($("mvp-word")) $("mvp-word").textContent = v.agree ? "AGREE" : "DISAGREE";
    var badge = $("mvp-badge");
    if (badge) badge.classList.toggle("is-disagree", !v.agree);

    // captions with REAL numbers
    setCap("cap-wave", "rms " + num(c.rms, 4) + " &middot; peak " + num(c.wave_peak, 4) + " m/s&sup2;");
    setCap("cap-spec", "1X @ " + num(c.faults.shaft, 1) + " Hz &middot; BPFO " + num(c.faults.BPFO, 1) +
      " Hz &middot; fault lines from physics/fault_frequencies.py");
    setCap("cap-env", "band " + bandLo + "&ndash;" + bandHi + " kHz &middot; " +
      (CUR === "defective" ? "BPFO comb confirms here" : "no fault comb above the floor"));
    setCap("cap-orbit", "dis1 &times; dis2 &middot; 6 revs &middot; Lissajous");
    setCap("cap-spectro", "0&ndash;16 kHz &middot; normalised STFT magnitude");
    setCap("cap-sk", "SK &gt; 1 marks the impulsive band to demodulate");
    setCap("cap-cep", "quefrency in ms &middot; rahmonics = periodic family spacing");
    setCap("cap-iso", "band 10&ndash;1000 Hz velocity RMS &middot; " +
      (c.iso ? ("zone " + c.iso.zone + " @ " + num(c.iso.rms_mms, 2) + " mm/s") : "zoned"));
    setCap("cap-bars", "envelope-band energy share per fault family (occlusion-style attribution)");
  }

  /* ---- geometry strip (static, from real geometry) ----------------------- */
  function fillGeometry() {
    var g = SITE && SITE.geometry; if (!g) return;
    var ro = $("geo-readout"); if (!ro) return;
    ro.innerHTML =
      "<dt>bearing</dt><dd>" + g.part + "</dd>" +
      "<dt>Nb</dt><dd>" + g.Nb + "</dd>" +
      "<dt>Bd</dt><dd>" + g.Bd + " mm</dd>" +
      "<dt>Pd</dt><dd>" + g.Pd + " mm</dd>" +
      "<dt>theta</dt><dd>" + g.theta_deg + " deg</dd>" +
      "<dt>fs</dt><dd>51.2 kHz</dd>";
  }

  /* ---- case selector ------------------------------------------------------ */
  function wireSelector() {
    var btns = document.querySelectorAll(".seg__btn[data-case]");
    btns.forEach(function (b) {
      b.addEventListener("click", function () {
        var next = b.getAttribute("data-case");
        if (!next || next === CUR) return;
        CUR = next;
        btns.forEach(function (x) {
          var on = x.getAttribute("data-case") === CUR;
          x.classList.toggle("is-on", on);
          x.setAttribute("aria-pressed", on ? "true" : "false");
        });
        render();
      });
    });
  }

  /* ---- boot --------------------------------------------------------------- */
  function init() {
    if (!SITE || !C) return; // defensive no-op
    fillGeometry();
    wireSelector();
    build();
    render(); // sync verdict/captions to the default (defective) case
  }

  if (document.readyState !== "loading") init();
  else document.addEventListener("DOMContentLoaded", init);
})();
