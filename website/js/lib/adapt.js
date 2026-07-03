/* ============================================================================
   PrismAdapt -- convert a live build_web_report() payload (api/report.py) into
   the shapes window.PrismCharts expects. The live charts already ship
   normalized 0..1 arrays, so this is mostly a key remap:
     report.charts.spectrum {freqs_hz, amp, fmax}            -> {f, a, fmax, faults}
     report.charts.envelope {freqs_hz, amp, fmax, fault_lines} -> {f, a, fmax, faults}
     report.charts.orbit    {x, y, unit}                     -> {x, y, unit}
   The PrismCharts spectrum/envelope renderer wants a {family: fundamentalHz}
   "faults" map; we derive it from the envelope's fault_lines (lowest hz per
   family = the 1x fundamental). Plain script -> window.PrismAdapt. ASCII-only.
   ========================================================================== */
(function () {
  "use strict";

  // fault_lines: [{label, hz, family}] -> {family: lowestHz}
  function faultsMap(faultLines) {
    var m = {};
    if (!faultLines) return m;
    for (var i = 0; i < faultLines.length; i++) {
      var l = faultLines[i];
      if (l == null || l.family == null) continue;
      if (m[l.family] == null || l.hz < m[l.family]) m[l.family] = l.hz;
    }
    return m;
  }

  function spec(ch, faults) {
    if (!ch) return null;
    return { f: ch.freqs_hz, a: ch.amp, fmax: ch.fmax, faults: faults };
  }

  function adapt(report) {
    if (!report) return null;
    var c = report.charts || {};
    var faults = faultsMap(c.envelope && c.envelope.fault_lines);
    return {
      meta: {
        file: report.file,
        rpm: report.shaft ? report.shaft.rpm : null,
        fr_hz: report.shaft ? report.shaft.fr_hz : null,
        fs_hz: report.fs_source != null ? report.fs_source : null
      },
      verdict: report.verdict,
      severity: report.severity,
      health_index: report.health_index,
      operator: report.operator || null,
      iso: report.iso || null,
      geometry: report.geometry || null,   // bearing actually used (per-request override aware)
      summary: report.summary || "",
      findings: report.findings || [],
      severity_detail: report.severity_detail || null,
      advice: report.advice || null,
      matched: report.matched || [],
      fault_families: report.fault_families || {},
      fusion: report.fusion || null,   // three-expert reliability-gated fusion
      faults: faults,
      // chart-ready payloads
      spectrum: spec(c.spectrum, faults),
      envelope: spec(c.envelope, faults),
      orbit: c.orbit ? { x: c.orbit.x, y: c.orbit.y, unit: c.orbit.unit } : null,
      // raw passthrough chart payloads (already normalized by build_web_report)
      waveform: c.waveform || null,   // raw time-domain trace {y, fs, dur_ms}
      spectrogram: c.spectrogram || null,
      sk: c.sk || null,
      cepstrum: c.cepstrum || null,
      attribution: c.attribution || null,
      emd: c.emd || null               // EEMD intrinsic mode functions (IMF stack)
    };
  }

  window.PrismAdapt = { report: adapt, faultsMap: faultsMap };
})();
