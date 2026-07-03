/* ============================================================================
   workbench.js -- PRISM workbench page. A LIVE-ONLY instrument board: on load
   every panel shows a neutral "upload a recording" placeholder; the user picks
   an OROS .txt (+ optional rpm) and clicks Run -> PrismAPI.diagnose ->
   PrismAdapt.report fills every panel with REAL physics results.

   No demo mode, no baked data, no drag/snap. Panels with no live payload for a
   given recording (e.g. no orbit channels) show an ASCII placeholder -- never
   fabricated data.

   Plain classic script (PrismCharts / PrismAPI / PrismAdapt are window globals).
   No-ops safely if PrismCharts is missing. ASCII-only.
   ========================================================================== */
(function () {
  "use strict";

  function boot() {
    var C = window.PrismCharts || null;
    if (!C) return;                 // defensive: nothing to draw

    var LIVE = null;                // last adapted live report (PrismAdapt output)
    var LAST_EXPLAIN = null;        // last /api/explain payload (model headline)
    var charts = {};                // panel id -> chart controller

    /* ---- $ helpers ------------------------------------------------------- */
    function $(id) { return document.getElementById(id); }
    function on(el, ev, fn) { if (el) el.addEventListener(ev, fn); }

    /* iso zone boundaries for the live gauge (live report omits them) */
    function isoBoundaries() {
      return (window.PRISM_BENCH && window.PRISM_BENCH.iso_zones)
        || { A_B: 2.8, B_C: 7.1, C_D: 18.0 };
    }

    /* tear down every live chart controller (stop animation loops, free
       ResizeObserver/IntersectionObserver) before a re-render. */
    function teardownCharts() {
      Object.keys(charts).forEach(function (k) {
        var c = charts[k];
        if (c) { try { if (c.stop) c.stop(); } catch (e) {} }
        delete charts[k];
      });
    }

    /* a panel body may have been swapped to a placeholder; this restores its
       original <canvas> markup so a new live run can draw into it again. We
       cache the original body HTML per panel id on load. */
    var BODY_HTML = {};
    function cacheBodies() {
      var panels = document.querySelectorAll(".wb-panel");
      Array.prototype.forEach.call(panels, function (p) {
        var id = p.dataset.panel, body = p.querySelector(".panel__body");
        if (id && body && BODY_HTML[id] == null) BODY_HTML[id] = body.innerHTML;
      });
    }
    function restoreBody(panelId) {
      var p = document.querySelector('.wb-panel[data-panel="' + panelId + '"]');
      if (!p) return null;
      var body = p.querySelector(".panel__body");
      if (body && BODY_HTML[panelId] != null && body.dataset.ph === "1") {
        body.innerHTML = BODY_HTML[panelId];
        delete body.dataset.ph;
      }
      return body;
    }
    function placeholder(panelId, text) {
      var p = document.querySelector('.wb-panel[data-panel="' + panelId + '"]');
      if (!p) return;
      var body = p.querySelector(".panel__body");
      if (!body) return;
      body.dataset.ph = "1";
      body.innerHTML = '<p class="wb-live-ph">' + text + '</p>';
    }

    /* ---- text helpers ---------------------------------------------------- */
    function escText(s) {
      return String(s == null ? "" : s)
        .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    }
    function asciiUnit(s) {
      // PrismAdapt gives "mm/s" already ASCII; guard any stray unit oddities.
      return String(s == null ? "" : s).replace(/[^\x20-\x7e]/g, "");
    }

    /* ---- fault-frequency readout ----------------------------------------- */
    var FAULT_ROWS = [
      ["shaft", "1X shaft"], ["BPFO", "BPFO"], ["BPFI", "BPFI"],
      ["FTF", "FTF"], ["BSF", "BSF"]
    ];
    function renderFaultsFrom(faults) {
      var box = $("wb-faults"); if (!box) return;
      var f = faults || {};
      var g = (LIVE && LIVE.geometry) || {};
      var part = g.part_number || "config default";
      var nb = (g.Nb != null) ? g.Nb : "--";
      var html = "";
      html += '<dt>bearing</dt><dd>' + part + (g.estimated ? ' <span class="mono" style="color:var(--muted)">(est.)</span>' : '') + '</dd>';
      html += '<dt>Nb</dt><dd>' + nb + ' balls</dd>';
      FAULT_ROWS.forEach(function (row) {
        var key = row[0], v = f[key];
        if (v == null) return;
        var sw = C.css(C.FAULT_COLORS[key] || "--signal");
        html += '<dt><span class="wb-faults__sw" style="background:' + sw + '"></span>' + row[1] + '</dt>' +
          '<dd>' + v.toFixed(1) + ' Hz</dd>';
      });
      box.innerHTML = html;
    }

    /* ---- verdict severity tint ------------------------------------------- */
    var SEV_CLASS = { A: "is-normal", B: "is-watch", C: "is-warning", D: "is-critical" };
    function setVerdictZone(zone) {
      var panel = $("wb-verdict");
      var card = panel ? panel.closest(".wb-panel") : null;
      if (card) {
        card.classList.remove("is-normal", "is-watch", "is-warning", "is-critical");
        card.classList.add(SEV_CLASS[zone] || "is-warning");
      }
    }

    /* ====================================================================== */
    /* LIVE rendering                                                         */
    /* ====================================================================== */
    function renderLive() {
      var a = LIVE;
      var el;

      // raw waveform: short time-domain window (a few shaft revolutions)
      if (a && a.waveform && a.waveform.y && a.waveform.y.length) {
        if ((el = restoreBody("wave") && $("wb-wave")))
          charts.wave = C.waveform(el, a.waveform.y, {});
      } else {
        placeholder("wave", "no waveform in this recording");
      }

      // spectrum
      if ((el = restoreBody("spectrum") && $("wb-spec"))) {
        if (a && a.spectrum) charts.spectrum = C.spectrum(el, a.spectrum, { harmonics: 3 });
        else placeholder("spectrum", "no spectrum in report");
      }

      // envelope
      if ((el = restoreBody("envelope") && $("wb-env"))) {
        if (a && a.envelope) charts.envelope = C.spectrum(el, a.envelope, { harmonics: 3, color: "--signal" });
        else placeholder("envelope", "no envelope in report");
      }

      // orbit (may be null if the recording has no displacement channels)
      if (a && a.orbit && a.orbit.x && a.orbit.x.length) {
        if ((el = restoreBody("orbit") && $("wb-orbit")))
          charts.orbit = C.orbit(el, { x: a.orbit.x, y: a.orbit.y }, {});
      } else {
        placeholder("orbit", "no orbit channels in this recording");
      }

      // spectrogram (live STFT heatmap; null when not in the report)
      if (a && a.spectrogram) {
        if ((el = restoreBody("spectrogram") && $("wb-sgram")))
          charts.spectrogram = C.spectrogram(el, a.spectrogram, {});
      } else {
        placeholder("spectrogram", "no spectrogram for this recording");
      }

      // spectral kurtosis (SK excess vs frequency)
      if (a && a.sk) {
        if ((el = restoreBody("sk") && $("wb-sk")))
          charts.sk = C.curve(el, { x: a.sk.f, y: a.sk.a },
            { color: "--ion", threshold: 1, xunit: " Hz" });
      } else {
        placeholder("sk", "no spectral kurtosis for this recording");
      }

      // cepstrum (rahmonic spacing vs quefrency in ms)
      if (a && a.cepstrum) {
        if ((el = restoreBody("cepstrum") && $("wb-cep")))
          charts.cepstrum = C.curve(el, { x: a.cepstrum.q, y: a.cepstrum.a },
            { color: "--signal", xunit: " ms", xdp: 0 });
      } else {
        placeholder("cepstrum", "no cepstrum for this recording");
      }

      // EMD / EEMD intrinsic mode functions (adaptive impulse decomposition)
      if (a && a.emd && a.emd.imfs && a.emd.imfs.length) {
        if ((el = restoreBody("emd") && $("wb-emd")))
          charts.emd = C.imfStack(el, a.emd, { accent: "--ion" });
        var es = $("wb-emd-sub");
        if (es) {
          var sel = a.emd.selected;
          es.textContent = (a.emd.method || "EEMD") +
            " - " + a.emd.imfs.length + " IMFs" +
            (a.emd.ensembles ? " (" + a.emd.ensembles + " ensembles)" : "") +
            (sel ? " - IMF" + sel + " most impulsive (fault-carrier candidate)" : "");
        }
      } else {
        placeholder("emd", "no EMD decomposition for this recording");
      }

      // attribution (envelope-band energy share per fault family)
      if (a && a.attribution) {
        if ((el = restoreBody("attribution") && $("wb-attr"))) {
          var items = [
            { label: "1X",   value: a.attribution.shaft || 0, color: "--shaft" },
            { label: "FTF",  value: a.attribution.FTF   || 0, color: "--ftf" },
            { label: "BPFO", value: a.attribution.BPFO  || 0, color: "--bpfo" },
            { label: "BPFI", value: a.attribution.BPFI  || 0, color: "--bpfi" },
            { label: "BSF",  value: a.attribution.BSF   || 0, color: "--bsf" }
          ];
          charts.attribution = C.bars(el, items, { dp: 0 });
        }
      } else {
        placeholder("attribution", "no attribution for this recording");
      }

      // iso gauge
      if (a && a.iso && a.iso.v_rms_mm_s != null) {
        if ((el = restoreBody("iso") && $("wb-iso")))
          charts.iso = C.isoGauge(el, {
            rms_mms: a.iso.v_rms_mm_s,
            zone: a.iso.zone || "C",
            boundaries: isoBoundaries()
          }, {});
      } else {
        placeholder("iso", "no ISO velocity channel in this recording");
      }

      renderLiveReadouts();
      renderLiveIsoNote();
    }

    function renderLiveFaults() {
      var a = LIVE;
      renderFaultsFrom((a && a.faults) || {});
    }

    function renderLiveIsoNote() {
      var note = $("wb-iso-note"); if (!note) return;
      var a = LIVE; var iso = (a && a.iso) || null;
      if (iso && iso.v_rms_mm_s != null) {
        note.textContent = "zone " + (iso.zone || "--") + " // " +
          iso.v_rms_mm_s.toFixed(2) + " mm/s velocity RMS";
      } else {
        note.textContent = "no ISO velocity channel in this recording";
      }
    }

    function renderLiveReadouts() {
      var a = LIVE;
      renderLiveFaults();

      var call = $("wb-verdict-call"), sub = $("wb-verdict-sub");
      var grid = $("wb-verdict-grid"), model = $("wb-verdict-model");

      if (!a) {
        if (call) call.textContent = "awaiting analysis";
        if (sub) sub.textContent = "upload a recording and run the diagnosis";
        if (grid) grid.innerHTML = "";
        if (model) model.textContent = "live physics diagnosis";
        return;
      }

      var iso = a.iso || {};
      var zone = iso.zone || "C";
      setVerdictZone(zone);

      var op = a.operator || {};
      if (call) call.textContent = String(a.verdict || op.state || "--").toLowerCase();
      var firstFinding = (a.findings && a.findings.length) ? a.findings[0] : (a.summary || "");
      if (sub) sub.textContent = escText(firstFinding) || "live diagnosis";

      var sev = { A: "good", B: "satisfactory", C: "unsatisfactory", D: "unacceptable" }[zone] || "--";
      var rms = (iso.v_rms_mm_s != null) ? iso.v_rms_mm_s.toFixed(2) : "--";
      var hi = (a.health_index != null) ? Math.round(a.health_index) : "--";
      var rpm = (a.meta && a.meta.rpm != null) ? (Math.round(a.meta.rpm) + " rpm") : "--";
      var sevBadge = op.badge ? escText(op.badge) : (a.severity != null ? escText(a.severity) : "--");

      if (grid) {
        grid.innerHTML =
          '<dt>state</dt><dd>' + escText(op.state || a.verdict || "--") + '</dd>' +
          '<dt>severity</dt><dd>' + sevBadge + '</dd>' +
          '<dt>health</dt><dd>' + hi + '</dd>' +
          '<dt>ISO zone</dt><dd><span class="wb-zone">' + zone + '</span> // ' + sev + '</dd>' +
          '<dt>vel RMS</dt><dd>' + asciiUnit(rms) + ' mm/s</dd>' +
          '<dt>shaft</dt><dd>' + rpm + '</dd>';
      }
      if (model) {
        var backend = a.advice && a.advice.backend ? a.advice.backend : "template";
        model.innerHTML = 'live physics diagnosis &middot; advisor: <b>' + escText(backend) + '</b>';
      }
    }

    function renderActive() {
      teardownCharts();
      renderLive();
    }

    /* ====================================================================== */
    /* MODEL HEADLINE + SEVERITY                                               */
    /* ====================================================================== */

    /* underscores -> spaces, Title Case ("outer_race" -> "Outer Race") */
    function humanLabel(s) {
      return String(s == null ? "" : s).replace(/_/g, " ")
        .replace(/\b\w/g, function (m) { return m.toUpperCase(); });
    }
    function pct(x, dp) {
      if (x == null || isNaN(x)) return "--";
      return (x * 100).toFixed(dp == null ? 0 : dp) + "%";
    }
    /* format a frequency in Hz or kHz (>=1000 -> "2.7 kHz") */
    function fmtHz(hz) {
      if (hz == null || isNaN(hz)) return "--";
      if (hz >= 1000) return (hz / 1000).toFixed(1) + " kHz";
      return Math.round(hz) + " Hz";
    }
    /* format a lo..hi band, kHz if the hi side is >= 1000 */
    function fmtBand(lo, hi) {
      if (lo == null || hi == null) return "--";
      if (hi >= 1000) {
        return (lo / 1000).toFixed(1) + "-" + (hi / 1000).toFixed(1) + " kHz";
      }
      return Math.round(lo) + "-" + Math.round(hi) + " Hz";
    }

    /* (5) READABLE XAI "why" -- plain-language sentences from real fields.
       Returns an array of escaped HTML paragraph strings. */
    function art(word) {
      // "a" / "an" by leading vowel sound (good enough for our class labels)
      return /^[aeiou]/i.test(String(word || "").trim()) ? "an" : "a";
    }
    function buildWhy(ex) {
      var out = [];
      var cls = humanLabel(ex.predicted || "");

      // 1) confidence sentence
      if (ex.confidence != null && cls) {
        out.push("The model is " + pct(ex.confidence) + " confident this recording is " +
          art(cls) + " " + cls.toLowerCase() + " fault.");
      }

      // 2) band-focus sentence from model_top_freqs ([[hz,val],...])
      var tops = ex.model_top_freqs || [];
      if (tops.length) {
        var lo = Infinity, hi = -Infinity;
        for (var i = 0; i < tops.length; i++) {
          var hz = tops[i] && tops[i][0];
          if (hz == null || isNaN(hz)) continue;
          if (hz < lo) lo = hz;
          if (hz > hi) hi = hz;
        }
        if (lo !== Infinity) {
          out.push("It concentrated on the " + fmtBand(lo, hi) +
            " band, where bearing impacts ring the structure into resonance.");
        }
      }

      // 3) physics-tie sentence from overlay + agree
      var fam = humanLabel(ex.physics_family || "");
      if (ex.agree) {
        var ov = (ex.overlay && ex.overlay.length) ? ex.overlay[0] : null;
        var peak = ov && ov.peak_hz != null ? fmtHz(ov.peak_hz) : null;
        var famLc = (fam || "fault").toLowerCase();
        out.push("Physics independently confirms it: " + art(famLc) + " " + famLc + " comb" +
          (peak ? " at " + peak : "") + " (x1-x5). Model and physics AGREE.");
      } else {
        out.push("Physics did NOT independently confirm this family. Physics and the " +
          "model are co-equal experts: the FUSION panel below weights them (with DSP) " +
          "into the final verdict. The disagreement is surfaced, not hidden.");
      }

      // 4) counterfactual sentence
      var cf = ex.counterfactual || null;
      if (cf && cf.success && cf.rel_change_pct != null &&
          cf.top_changed_freqs && cf.top_changed_freqs.length &&
          cf.top_changed_freqs[0] && cf.top_changed_freqs[0][0] != null) {
        var rc = Number(cf.rel_change_pct);
        var rcStr = isNaN(rc) ? String(cf.rel_change_pct) : rc.toFixed(2);
        out.push("A change of just " + rcStr + "% concentrated near " +
          fmtHz(cf.top_changed_freqs[0][0]) +
          " would flip the model to healthy -- the fault evidence is concentrated there.");
      }

      return out.map(function (s) { return "<p>" + escText(s) + "</p>"; });
    }

    /* class probability bars (HTML/CSS). probs:{class:prob}, predicted=top class */
    var PROB_ORDER = ["normal", "inner_race", "outer_race", "ball_fault"];
    function buildProbs(probs, predicted) {
      if (!probs) return "";
      var keys = PROB_ORDER.filter(function (k) { return probs[k] != null; });
      // include any extra keys not in the canonical order
      Object.keys(probs).forEach(function (k) {
        if (keys.indexOf(k) === -1) keys.push(k);
      });
      var html = "";
      keys.forEach(function (k) {
        var v = Number(probs[k]) || 0;
        var w = Math.max(0, Math.min(100, v * 100));
        var top = (k === predicted) ? " is-top" : "";
        html += '<div class="wb-prob' + top + '">' +
          '<span class="wb-prob__lbl">' + escText(humanLabel(k)) + '</span>' +
          '<span class="wb-prob__track"><span class="wb-prob__fill" style="width:' +
            w.toFixed(1) + '%"></span></span>' +
          '<span class="wb-prob__val">' + pct(v) + '</span>' +
          '</div>';
      });
      return html;
    }

    /* reveal #wb-model in a "running model..." pending state on a run */
    function showModelPending() {
      var sec = $("wb-model"); if (!sec) return;
      sec.hidden = false;
      sec.classList.remove("is-unavailable");
      var call = $("wb-model-call"); if (call) call.textContent = "running model...";
      var conf = $("wb-model-conf"); if (conf) conf.textContent = "";
      var agree = $("wb-model-agree"); if (agree) agree.innerHTML = "";
      var probs = $("wb-model-probs"); if (probs) probs.innerHTML = "";
      var why = $("wb-model-why"); if (why) why.innerHTML = "";
      var bands = $("wb-model-bands"); if (bands) bands.textContent = "";
      var cf = $("wb-model-cf"); if (cf) cf.textContent = "";
      var note = $("wb-model-note"); if (note) note.textContent = "";
    }

    /* the model could not run (rejected or available:false) -- degrade
       gracefully; physics stays fully shown. */
    function showModelUnavailable(msg) {
      var sec = $("wb-model"); if (!sec) return;
      sec.hidden = false;
      sec.classList.add("is-unavailable");
      var call = $("wb-model-call"); if (call) call.textContent = "model unavailable";
      var conf = $("wb-model-conf");
      if (conf) conf.textContent = "physics diagnosis below is unaffected";
      var agree = $("wb-model-agree"); if (agree) agree.innerHTML = "";
      var probs = $("wb-model-probs"); if (probs) probs.innerHTML = "";
      var why = $("wb-model-why"); if (why) why.innerHTML = "";
      var bands = $("wb-model-bands"); if (bands) bands.textContent = "";
      var cf = $("wb-model-cf"); if (cf) cf.textContent = "";
      var note = $("wb-model-note");
      if (note) note.textContent = msg ? String(msg) : "no model available for this recording";
    }

    /* render the full model headline from a successful explain payload */
    function renderModel(ex) {
      var sec = $("wb-model"); if (!sec) return;
      if (!ex || ex.available === false) {
        showModelUnavailable(ex && ex.note ? ex.note : null);
        return;
      }
      sec.hidden = false;
      sec.classList.remove("is-unavailable");

      var call = $("wb-model-call");
      if (call) call.textContent = humanLabel(ex.predicted || "--");
      var conf = $("wb-model-conf");
      if (conf) {
        var archBits = [];
        if (ex.arch) archBits.push(String(ex.arch));
        if (ex.stage) archBits.push(String(ex.stage));
        conf.textContent = pct(ex.confidence) + " confidence" +
          (archBits.length ? "  //  " + archBits.join(" ") : "");
      }

      var agree = $("wb-model-agree");
      if (agree) {
        if (ex.agree) {
          agree.innerHTML = '<span class="chip is-agree"><span class="led"></span>' +
            'PHYSICS CONFIRMS</span>';
        } else {
          agree.innerHTML = '<span class="chip is-disagree"><span class="led"></span>' +
            'PHYSICS DISAGREES -- see fusion</span>';
        }
      }

      var probsEl = $("wb-model-probs");
      if (probsEl) probsEl.innerHTML = buildProbs(ex.probs, ex.predicted);

      var why = $("wb-model-why");
      if (why) why.innerHTML = buildWhy(ex).join("");

      // "what the model looked at" line
      var bands = $("wb-model-bands");
      if (bands) {
        var tops = ex.model_top_freqs || [];
        if (tops.length) {
          var lo = Infinity, hi = -Infinity;
          for (var i = 0; i < tops.length; i++) {
            var hz = tops[i] && tops[i][0];
            if (hz == null || isNaN(hz)) continue;
            if (hz < lo) lo = hz; if (hz > hi) hi = hz;
          }
          bands.innerHTML = (lo !== Infinity)
            ? 'what the model looked at: <b>' + escText(fmtBand(lo, hi)) + '</b> band'
            : "";
        } else {
          bands.textContent = "";
        }
      }

      var cfEl = $("wb-model-cf");
      if (cfEl) {
        var cf = ex.counterfactual || null;
        if (cf && cf.success && cf.rel_change_pct != null &&
            cf.top_changed_freqs && cf.top_changed_freqs.length &&
            cf.top_changed_freqs[0]) {
          var rc = Number(cf.rel_change_pct);
          var rcStr = isNaN(rc) ? String(cf.rel_change_pct) : rc.toFixed(2);
          cfEl.innerHTML = 'counterfactual: a <b>' + escText(rcStr) +
            '%</b> change near <b>' + escText(fmtHz(cf.top_changed_freqs[0][0])) +
            '</b> would flip the call to healthy';
        } else {
          cfEl.textContent = "";
        }
      }

      var note = $("wb-model-note");
      if (note) note.textContent = ex.note ? String(ex.note) : "";
    }

    /* SEVERITY card -- only shown when a fault is confirmed (verdict !== healthy) */
    var SEV_LEVEL_CLASS = {
      watch: "is-watch", warning: "is-warning", warn: "is-warning",
      critical: "is-critical", crit: "is-critical"
    };
    /* ====================================================================== */
    /* FUSION -- three co-equal experts, reliability-gated -> final verdict    */
    /* ====================================================================== */
    var EXPERT_LABEL = { physics: "Physics", model: "Model", dsp: "DSP" };

    function renderFusion(adapted) {
      var sec = $("wb-fusion"); if (!sec) return;
      var fu = adapted && adapted.fusion ? adapted.fusion : null;
      if (!fu) { sec.hidden = true; return; }
      sec.hidden = false;

      var v = String(fu.verdict || "--").toLowerCase();
      sec.classList.remove("is-normal", "is-fault");
      sec.classList.add(v === "normal" ? "is-normal" : "is-fault");

      var call = $("wb-fusion-call");
      if (call) call.textContent = humanLabel(fu.verdict || "--");
      var method = $("wb-fusion-method");
      if (method) method.textContent = (fu.method === "learned" ? "learned gate" : "analytic gate");
      var conf = $("wb-fusion-conf");
      if (conf) conf.textContent = pct(fu.confidence) + " fused confidence";

      // per-expert weight bars (weight = how much the gate trusted it here)
      var wrap = $("wb-fusion-weights");
      if (wrap) {
        var experts = fu.experts || [];
        var weights = fu.weights || {};
        var html = "";
        for (var i = 0; i < experts.length; i++) {
          var e = experts[i];
          var w = weights[e.name] != null ? Number(weights[e.name]) : 0;
          var pctW = Math.round(w * 100);
          var agree = e.verdict === fu.verdict;
          html +=
            '<div class="wb-fexp ' + (agree ? "is-agree" : "is-dissent") +
              (e.available === false ? " is-off" : "") + '">' +
              '<div class="wb-fexp__top">' +
                '<span class="wb-fexp__name">' + escText(EXPERT_LABEL[e.name] || e.name) + '</span>' +
                '<span class="wb-fexp__pct mono">' + pctW + '%</span>' +
              '</div>' +
              '<div class="wb-fexp__bar"><span style="width:' + pctW + '%"></span></div>' +
              '<div class="wb-fexp__call mono">' +
                (e.available === false ? "unavailable" :
                  humanLabel(e.verdict) + " // " + pct(e.confidence)) +
              '</div>' +
            '</div>';
        }
        wrap.innerHTML = html;
      }

      // surfaced dissent
      var dis = $("wb-fusion-dissent");
      if (dis) {
        var d = fu.dissent || [];
        if (!d.length) {
          dis.innerHTML = '<span class="chip is-agree"><span class="led"></span>' +
            'ALL THREE EXPERTS AGREE</span>';
        } else {
          var names = d.map(function (x) {
            return escText(EXPERT_LABEL[x.expert] || x.expert) + " says " + humanLabel(x.verdict);
          }).join("; ");
          dis.innerHTML = '<span class="chip is-disagree"><span class="led"></span>DISSENT</span> ' +
            escText(names) + " -- surfaced, not hidden.";
        }
      }
    }

    /* DSP EXPERT output card -- the third expert's own call + per-class scores */
    function renderDspCard(adapted) {
      var panel = document.querySelector('.wb-panel--dsp');
      var fu = adapted && adapted.fusion ? adapted.fusion : null;
      var dsp = null;
      if (fu && fu.experts) {
        for (var i = 0; i < fu.experts.length; i++) {
          if (fu.experts[i].name === "dsp") { dsp = fu.experts[i]; break; }
        }
      }
      var callEl = $("wb-dsp-call"), subEl = $("wb-dsp-sub");
      var scoresEl = $("wb-dsp-scores"), gridEl = $("wb-dsp-grid");
      if (!dsp || dsp.available === false) {
        if (callEl) callEl.textContent = dsp ? "DSP unavailable" : "awaiting analysis";
        if (scoresEl) scoresEl.innerHTML = "";
        if (gridEl) gridEl.innerHTML = "";
        if (panel) panel.classList.remove("is-normal", "is-fault");
        return;
      }
      var v = String(dsp.verdict || "--").toLowerCase();
      if (panel) {
        panel.classList.remove("is-normal", "is-fault");
        panel.classList.add(v === "normal" ? "is-normal" : "is-fault");
      }
      if (callEl) callEl.textContent = humanLabel(dsp.verdict) + " // " + pct(dsp.confidence);
      if (subEl) subEl.textContent = "kurtogram-band envelope + spectral kurtosis + cepstrum";

      // per-class score bars (sorted by the verdict on top, like the model probs)
      if (scoresEl) {
        var scores = dsp.scores || {};
        var keys = Object.keys(scores);
        var top = dsp.verdict;
        var html = keys.map(function (k) {
          var val = Number(scores[k]) || 0;
          var w = Math.round(val * 100);
          return '<div class="wb-prob' + (k === top ? " is-top" : "") + '">' +
            '<span class="wb-prob__lbl">' + escText(humanLabel(k)) + '</span>' +
            '<span class="wb-prob__track"><span class="wb-prob__fill" style="width:' + w + '%"></span></span>' +
            '<span class="wb-prob__val">' + w + '%</span></div>';
        }).join("");
        scoresEl.innerHTML = html;
      }

      // supporting DSP reliability metrics
      if (gridEl) {
        var r = dsp.reliability || {};
        function num(x, dp) { return (x == null || isNaN(Number(x))) ? "--" : Number(x).toFixed(dp == null ? 2 : dp); }
        gridEl.innerHTML =
          '<dt>SK peak</dt><dd>' + num(r.sk_peak_norm) + ' x thr</dd>' +
          '<dt>crest factor</dt><dd>' + num(r.crest_factor) + '</dd>' +
          '<dt>kurtosis</dt><dd>' + num(r.kurtosis) + '</dd>';
      }
    }

    function renderSeverity(adapted) {
      var sec = $("wb-severity"); if (!sec) return;
      var verdict = adapted && adapted.verdict ? String(adapted.verdict).toLowerCase() : "";
      var sd = adapted && adapted.severity_detail ? adapted.severity_detail : null;

      // gate to faults only: hidden on healthy or when no detail available
      if (verdict === "healthy" || !sd) {
        sec.hidden = true;
        return;
      }
      sec.hidden = false;

      var level = sd.level ? String(sd.level).toLowerCase() : "warning";
      sec.classList.remove("is-watch", "is-warning", "is-critical");
      sec.classList.add(SEV_LEVEL_CLASS[level] || "is-warning");

      var levelEl = $("wb-sev-level");
      if (levelEl) levelEl.textContent = level.toUpperCase();

      function num(v, dp, unit) {
        if (v == null || isNaN(Number(v))) return "--";
        return Number(v).toFixed(dp == null ? 2 : dp) + (unit || "");
      }
      var grid = $("wb-sev-grid");
      if (grid) {
        var iso = sd.iso_zone != null ? escText(sd.iso_zone) : "--";
        var rms = num(sd.v_rms_mm_s, 2, " mm/s");
        var hi = (sd.health_index != null) ? Math.round(sd.health_index) : "--";
        var fam = sd.confirmed_family ? escText(sd.confirmed_family) : "--";
        var mod = num(sd.modulation_depth_pct, 1, "%");
        grid.innerHTML =
          '<dt>ISO zone</dt><dd><span class="wb-zone">' + iso + '</span> // ' + rms + '</dd>' +
          '<dt>health index</dt><dd>' + hi + '</dd>' +
          '<dt>mod depth (' + fam + ')</dt><dd>' + mod + '</dd>' +
          '<dt>crest factor</dt><dd>' + num(sd.crest_factor, 2) + '</dd>' +
          '<dt>kurtosis</dt><dd>' + num(sd.kurtosis, 2) + '</dd>' +
          '<dt>SK peak</dt><dd>' + num(sd.sk_peak, 2) + '</dd>';
      }
    }

    /* ====================================================================== */
    /* NEUTRAL placeholders on load                                           */
    /* ====================================================================== */
    function showPlaceholders() {
      placeholder("wave", "upload a recording to analyze");
      placeholder("wave", "upload a recording to analyze");
      placeholder("spectrum", "upload a recording to analyze");
      placeholder("envelope", "upload a recording to analyze");
      placeholder("orbit", "upload a recording to analyze");
      placeholder("spectrogram", "upload a recording to analyze");
      placeholder("sk", "upload a recording to analyze");
      placeholder("cepstrum", "upload a recording to analyze");
      placeholder("emd", "upload a recording to analyze");
      placeholder("attribution", "upload a recording to analyze");
      placeholder("iso", "upload a recording to analyze");

      // verdict + fault readout: neutral awaiting state (no charts)
      renderFaultsFrom({});
      var call = $("wb-verdict-call"), sub = $("wb-verdict-sub");
      var grid = $("wb-verdict-grid"), model = $("wb-verdict-model");
      if (call) call.textContent = "awaiting analysis";
      if (sub) sub.textContent = "upload a recording and run the diagnosis";
      if (grid) grid.innerHTML = "";
      if (model) model.textContent = "live physics diagnosis";
      var note = $("wb-iso-note");
      if (note) note.textContent = "band-limited velocity RMS vs zone boundaries";

      // dsp expert card: neutral awaiting state
      var dcall = $("wb-dsp-call"), dscores = $("wb-dsp-scores"), dgrid = $("wb-dsp-grid");
      if (dcall) dcall.textContent = "awaiting analysis";
      if (dscores) dscores.innerHTML = "";
      if (dgrid) dgrid.innerHTML = "";
      var dpanel = document.querySelector(".wb-panel--dsp");
      if (dpanel) dpanel.classList.remove("is-normal", "is-fault");
    }

    /* ====================================================================== */
    /* LIVE upload + diagnose                                                 */
    /* ====================================================================== */
    function status(msg, kind) {
      var el = $("wb-live-status"); if (!el) return;
      el.textContent = msg;
      el.classList.remove("is-error", "is-busy");
      if (kind) el.classList.add(kind);
    }

    function wireLive() {
      var fileInput = $("wb-file"), nameEl = $("wb-file-name");
      var rpmInput = $("wb-rpm"), runBtn = $("wb-run");
      if (!fileInput || !runBtn) return;

      on(fileInput, "change", function () {
        var f = fileInput.files && fileInput.files[0];
        if (nameEl) nameEl.textContent = f ? f.name : "Choose .txt recording";
      });

      on(runBtn, "click", function () {
        var api = window.PrismAPI, adapt = window.PrismAdapt;
        if (!api || !adapt) { status("live data layer unavailable", "is-error"); return; }
        var f = fileInput.files && fileInput.files[0];
        if (!f) { status("choose a .txt recording first", "is-error"); return; }
        var rpm = rpmInput && rpmInput.value !== "" ? rpmInput.value : null;

        runBtn.disabled = true;
        runBtn.classList.add("is-loading");   // spinner replaces the label; blocks double-submit
        status("analyzing " + f.name + "...", "is-busy");

        // reveal the model card in its "running model..." pending state; the
        // model runs IN PARALLEL with physics and never blocks it.
        showModelPending();
        var fsec = $("wb-fusion"); if (fsec) fsec.hidden = true;   // fused panel waits for physics
        LAST_EXPLAIN = null;   // fresh model payload per run

        // (a) physics diagnosis -- the authority. Drives the grid + severity.
        var pDiag = api.diagnose(f, rpm).then(function (report) {
          LIVE = adapt.report(report);
          renderActive();
          renderFusion(LIVE);
          renderDspCard(LIVE);
          renderSeverity(LIVE);
          var v = LIVE && LIVE.verdict ? LIVE.verdict : "diagnosis complete";
          status("done // " + f.name + " // " + v, null);
          revealChat();
        }).catch(function (err) {
          status(String(err && err.message ? err.message : err), "is-error");
        });

        // (b) model explanation -- runs alongside; failure degrades gracefully
        // to a "model unavailable" note. Physics is never blocked on the model.
        var pExplain = Promise.resolve()
          .then(function () { return api.explain ? api.explain(f, rpm) : null; })
          .then(function (ex) { LAST_EXPLAIN = ex; renderModel(ex); })
          .catch(function (err) {
            showModelUnavailable(err && err.message ? err.message : String(err));
          });

        // re-enable only after BOTH settle (neither can reject -- handled above)
        Promise.all([pDiag, pExplain]).then(function () {
          runBtn.disabled = false;
          runBtn.classList.remove("is-loading");
        });
      });
    }

    /* ====================================================================== */
    /* ADVISOR -- ask the RAG chatbot about THIS reading (shared PrismChat)    */
    /* ====================================================================== */
    var chatCtl = null;
    var drawerOpen = false;

    /* the live reading distilled into the /api/chat context payload */
    function chatContext() {
      var a = LIVE; if (!a) return null;
      var matched = (a.matched || []).slice(0, 6).map(function (m) {
        return { label: m.label, hz: (m.peak_hz != null ? m.peak_hz : m.hz) };
      }).filter(function (m) { return m.label; });
      var sd = a.severity_detail || {};
      var ctx = {
        file: a.meta && a.meta.file,
        verdict: a.verdict,
        severity: a.severity,
        health_index: a.health_index,
        shaft_rpm: a.meta && a.meta.rpm,
        iso_zone: a.iso && a.iso.zone,
        bearing: a.geometry && a.geometry.part_number,
        matched: matched,
        modulation: sd.confirmed_family
          ? { family: sd.confirmed_family, depth_pct: sd.modulation_depth_pct } : null
      };
      var ex = LAST_EXPLAIN;
      if (ex && ex.available !== false && ex.predicted) {
        ctx.model = { predicted: ex.predicted, confidence: ex.confidence, agree: ex.agree };
      }
      return ctx;
    }

    function chatCtxLabel() {
      var a = LIVE; if (!a) return "";
      var v = a.verdict ? String(a.verdict) : "--";
      var z = (a.iso && a.iso.zone) ? a.iso.zone : "--";
      var rpm = (a.meta && a.meta.rpm != null) ? Math.round(a.meta.rpm) + " rpm" : "";
      return "reading: <b>" + escText(v) + "</b> // ISO " + escText(z) +
        (rpm ? " // " + escText(rpm) : "");
    }

    function openChat() {
      var bd = $("wb-chat-backdrop"), dr = $("wb-chat-drawer"), ctxEl = $("wb-chat-ctx");
      if (!dr) return;
      if (ctxEl) ctxEl.innerHTML = chatCtxLabel();
      bd.hidden = false; dr.hidden = false;
      void dr.offsetWidth;                 // reflow so the slide-in transition runs
      bd.classList.add("is-open"); dr.classList.add("is-open");
      drawerOpen = true;
      if (chatCtl) chatCtl.focus();
    }
    function closeChat() {
      var bd = $("wb-chat-backdrop"), dr = $("wb-chat-drawer"), fab = $("wb-chat-fab");
      if (!dr) return;
      bd.classList.remove("is-open"); dr.classList.remove("is-open");
      drawerOpen = false;
      window.setTimeout(function () { bd.hidden = true; dr.hidden = true; }, 340);
      if (fab) fab.focus();
    }
    /* show the FAB + (re)bind the chat after a successful run; reset the thread
       so the conversation matches the NEW reading. */
    function revealChat() {
      var fab = $("wb-chat-fab");
      if (fab) fab.hidden = false;
      var root = document.querySelector("#wb-chat-drawer .chat");
      if (!chatCtl && window.PrismChat && root) {
        chatCtl = window.PrismChat.attach(root, { getContext: chatContext });
      } else if (chatCtl) {
        chatCtl.reset();
      }
      var ctxEl = $("wb-chat-ctx");
      if (ctxEl) ctxEl.innerHTML = chatCtxLabel();
    }
    function wireChat() {
      on($("wb-chat-fab"), "click", openChat);
      on($("wb-chat-close"), "click", closeChat);
      on($("wb-chat-backdrop"), "click", closeChat);
      document.addEventListener("keydown", function (e) {
        if (e.key === "Escape" && drawerOpen) closeChat();
      });
    }

    /* ====================================================================== */
    /* FOLLOW LIVE -- auto-render readings as the watcher processes them, so a  */
    /* running digital twin (or the rig) populates the workbench hands-free.   */
    /* Off by default; auto-enabled when the twin is the live source. The model */
    /* card needs the file (/api/explain), so live mode shows a note there.    */
    /* ====================================================================== */
    function wireFollowLive() {
      var live = window.PrismLive, api = window.PrismAPI, adapt = window.PrismAdapt;
      if (!live || !adapt) return;
      var follow = false, lastId = null, twinRunning = false, activeSource = null;
      var caughtUp = false;
      var banner = $("wb-follow"), toggle = $("wb-follow-toggle");
      var hint = $("wb-follow-hint"), simb = $("wb-simbadge");

      function refresh() {
        if (!banner) return;
        banner.hidden = false;
        var isTwin = activeSource === "twin" || twinRunning;
        if (toggle) {
          toggle.setAttribute("aria-checked", follow ? "true" : "false");
          toggle.classList.toggle("is-on", follow);
        }
        if (simb) simb.hidden = !isTwin;
        if (hint) hint.textContent = follow
          ? (isTwin ? "auto-loading twin readings as they arrive"
                    : "auto-loading live readings as they arrive")
          : "off -- click to auto-load new readings here";
      }
      function setFollow(v) {
        follow = v; refresh();
        if (v) catchUp();      // show the most recent reading on opening / enabling
      }

      // run the model card (model-vs-physics + XAI) on the stored recording, so a
      // live reading shows the model WITHOUT re-uploading the file.
      function loadModelCard(id) {
        if (id == null || !api.explainStored) {
          showModelUnavailable("model explanation needs a stored recording"); return;
        }
        showModelPending();
        api.explainStored(id).then(function (res) {
          if (res && res.available && res.explain) {
            LAST_EXPLAIN = res.explain; renderModel(res.explain);
          } else {
            showModelUnavailable((res && res.detail) || "model explanation unavailable");
          }
        }).catch(function (err) {
          showModelUnavailable(err && err.message ? err.message : String(err));
        });
      }

      function renderReport(report) {
        LIVE = adapt.report(report);
        renderActive(); renderFusion(LIVE); renderDspCard(LIVE); renderSeverity(LIVE);
        var v = LIVE && LIVE.verdict ? LIVE.verdict : "diagnosis";
        status("live // " + ((LIVE.meta && LIVE.meta.file) || "") + " // " + v, null);
        revealChat();
        loadModelCard(report && report.diagnosis_id);
      }

      // catch-up: a page only renders while it is open, so on arrival pull the most
      // recent stored reading and show it (then new ones stream in over /ws).
      function catchUp() {
        if (caughtUp || !api.latest || !api.report) return;
        caughtUp = true;
        api.latest().then(function (sum) {
          var id = sum && (sum.id != null ? sum.id
                   : (sum.diagnosis_id != null ? sum.diagnosis_id : null));
          if (id == null) return null;
          return api.report(id).then(function (res) {
            if (res && res.available && res.report) {
              var rep = res.report; rep.diagnosis_id = id;   // stored blob omits it
              lastId = id; renderReport(rep);
            }
          });
        }).catch(function () { caughtUp = false; });
      }

      if (toggle) on(toggle, "click", function () { setFollow(!follow); });

      if (api && api.getSource) api.getSource().then(function (r) {
        activeSource = r.active;
        if (activeSource === "twin") setFollow(true); else refresh();
      }).catch(function () {});

      live.start();
      live.subscribe(function (st) {
        if (st.source) activeSource = st.source;
        if (st.twin) {
          twinRunning = !!st.twin.running;
          if (twinRunning && !follow) setFollow(true);
        }
        refresh();
        var rep = st.latest;
        var id = rep && rep.diagnosis_id != null ? rep.diagnosis_id : null;
        if (follow && rep && id != null && id !== lastId) { lastId = id; renderReport(rep); }
      });
    }

    /* ---- init ------------------------------------------------------------ */
    cacheBodies();
    showPlaceholders();
    wireLive();
    wireFollowLive();
    wireChat();

    // best-effort: fetch bench once so the live iso gauge has zone boundaries.
    // Non-blocking.
    if (window.PrismAPI && window.PrismAPI.bench) {
      try {
        window.PrismAPI.bench().then(function (b) { window.PRISM_BENCH = b; })
          .catch(function () {});
      } catch (e) {}
    }

    // footer year
    var y = document.querySelector("[data-year]");
    if (y) y.textContent = String(new Date().getFullYear());
  }

  if (document.readyState === "loading")
    document.addEventListener("DOMContentLoaded", boot);
  else
    boot();
})();
