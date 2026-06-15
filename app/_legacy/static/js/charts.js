/* charts.js - PRISM_BEST chart module (Phase 7).
 *
 * Contract (built against app/index.html + app/static/mock/report.json):
 *
 *   window.PrismCharts.spectrum(elId, data)
 *     data = { freqs_hz:[Number...], amp:[Number...], fmax:Number }
 *     -> clean line plot, x = Frequency (Hz) in [0, fmax], y = Amplitude,
 *        single accent-colored trace.
 *
 *   window.PrismCharts.envelope(elId, data)
 *     data = { freqs_hz:[Number...], amp:[Number...], fmax:Number,
 *              fault_lines:[{label:String, hz:Number, family:String}, ...] }
 *     -> envelope spectrum line plot PLUS a vertical dashed marker (layout.shapes)
 *        at each fault_lines[i].hz, colored by family from a small theme-derived
 *        palette. To stay readable, only the first occurrence of each family gets
 *        a visible text annotation; every line gets its full label on hover via an
 *        invisible marker trace.
 *
 *   window.PrismCharts.orbit(elId, data)
 *     data = { x:[Number...], y:[Number...], unit:String } OR null/empty
 *     -> equal-aspect-ratio (yaxis.scaleanchor='x') line/scatter orbit plot,
 *        axis titles "dis1 (<unit>)" / "dis2 (<unit>)".
 *        If data is null/empty: el.innerHTML is set to a small centered muted note.
 *
 * All three methods:
 *   - no-op quietly if document.getElementById(elId) is null
 *   - no-op quietly (clear to an empty plot) if the data arrays are empty/missing
 *   - read theme colors at runtime from CSS custom properties on :root, with
 *     sensible fallbacks if a variable is empty
 *   - use Plotly.react so repeated calls re-render cleanly in place
 *   - use config {displayModeBar:false, responsive:true} and transparent
 *     paper/plot backgrounds so the surrounding card shows through
 *
 * ASCII-only; no external libraries beyond the globally-loaded window.Plotly.
 */
(function () {
  'use strict';

  // ---- theme helpers --------------------------------------------------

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
      accentInk: cssVar('--accent-ink', '#0a5b63'),
      accentSoft: cssVar('--accent-soft', '#e0f2f3'),
      ink: cssVar('--ink', '#0f1b2d'),
      muted: cssVar('--muted', '#5b6b80'),
      line: cssVar('--line', '#dde6f1'),
      surface: cssVar('--surface', '#ffffff'),
      ok: cssVar('--ok', '#1f9d57'),
      watch: cssVar('--watch', '#c08a00'),
      warn: cssVar('--warn', '#d4781b'),
      crit: cssVar('--crit', '#d23b3b'),
      font: cssVar('--font', 'Inter, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif'),
      mono: cssVar('--mono', 'JetBrains Mono, ui-monospace, "Cascadia Code", Consolas, monospace')
    };
  }

  // Small consistent palette for fault-family lines, derived from theme tokens
  // (status colors + accent variants) so it stays visually cohesive with the
  // rest of the dashboard rather than introducing arbitrary new hues.
  function familyPalette(t) {
    return {
      shaft: t.muted,
      BPFO: t.crit,
      BPFI: t.accent,
      BSF: t.warn,
      BDF: t.watch,
      FTF: t.accentInk
    };
  }

  function colorForFamily(t, palette, family) {
    if (family && Object.prototype.hasOwnProperty.call(palette, family)) {
      return palette[family];
    }
    return t.muted;
  }

  // ---- shared layout/config -------------------------------------------

  function baseLayout(t, extra) {
    var layout = {
      paper_bgcolor: 'rgba(0,0,0,0)',
      plot_bgcolor: 'rgba(0,0,0,0)',
      font: { family: t.font, color: t.ink, size: 12 },
      margin: { l: 52, r: 16, t: 16, b: 44 },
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
        showgrid: true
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

  var PLOT_CONFIG = { displayModeBar: false, responsive: true };

  function getEl(elId) {
    if (!elId) { return null; }
    return document.getElementById(elId);
  }

  function isEmptyArray(a) {
    return !a || !a.length;
  }

  function clearPlot(el) {
    try { window.Plotly.react(el, [], baseLayout(theme()), PLOT_CONFIG); } catch (e) { /* ignore */ }
  }

  // ---- 1) spectrum -----------------------------------------------------

  function spectrum(elId, data) {
    var el = getEl(elId);
    if (!el) { return; }
    if (!data || isEmptyArray(data.freqs_hz) || isEmptyArray(data.amp)) {
      clearPlot(el);
      return;
    }
    var t = theme();
    var fmax = (typeof data.fmax === 'number' && isFinite(data.fmax) && data.fmax > 0)
      ? data.fmax
      : data.freqs_hz[data.freqs_hz.length - 1];

    var trace = {
      type: 'scatter',
      mode: 'lines',
      x: data.freqs_hz,
      y: data.amp,
      line: { color: t.accent, width: 1.5 },
      hovertemplate: '%{x:.1f} Hz<br>amp %{y:.4g}<extra></extra>'
    };

    var layout = baseLayout(t, {
      xaxis: Object.assign({}, baseLayout(t).xaxis, {
        title: { text: 'Frequency (Hz)', font: { color: t.muted, size: 12 } },
        range: [0, fmax]
      }),
      yaxis: Object.assign({}, baseLayout(t).yaxis, {
        title: { text: 'Amplitude', font: { color: t.muted, size: 12 } }
      })
    });

    window.Plotly.react(el, [trace], layout, PLOT_CONFIG);
  }

  // ---- 2) envelope (+ fault-line overlay) ------------------------------

  function envelope(elId, data) {
    var el = getEl(elId);
    if (!el) { return; }
    if (!data || isEmptyArray(data.freqs_hz) || isEmptyArray(data.amp)) {
      clearPlot(el);
      return;
    }
    var t = theme();
    var palette = familyPalette(t);
    var fmax = (typeof data.fmax === 'number' && isFinite(data.fmax) && data.fmax > 0)
      ? data.fmax
      : data.freqs_hz[data.freqs_hz.length - 1];

    // Amplitude scale: ignore the DC / near-zero region. In an envelope
    // spectrum the bin at ~0 Hz is a detection artifact (the mean of the
    // rectified signal) with no diagnostic value; letting it set the scale
    // squashes the real modulation peaks into the floor. Every fault line
    // sits well above it (lowest is FTF, ~13 Hz here), so excluding the
    // sub-DC_IGNORE_HZ band from the autoscale is safe.
    var DC_IGNORE_HZ = 2.0;
    var ampMax = 0;
    for (var i = 0; i < data.amp.length; i++) {
      var fHz = data.freqs_hz[i];
      if (typeof fHz === 'number' && fHz < DC_IGNORE_HZ) { continue; }
      var v = data.amp[i];
      if (typeof v === 'number' && isFinite(v) && v > ampMax) { ampMax = v; }
    }
    if (ampMax <= 0) {
      // fallback: nothing above the DC floor -> autoscale over everything
      for (var i2 = 0; i2 < data.amp.length; i2++) {
        var v2 = data.amp[i2];
        if (typeof v2 === 'number' && isFinite(v2) && v2 > ampMax) { ampMax = v2; }
      }
    }
    if (ampMax <= 0) { ampMax = 1; }
    var yTop = ampMax * 1.08;

    var traces = [];

    traces.push({
      type: 'scatter',
      mode: 'lines',
      name: 'envelope',
      x: data.freqs_hz,
      y: data.amp,
      line: { color: t.accent, width: 1.5 },
      hovertemplate: '%{x:.1f} Hz<br>amp %{y:.4g}<extra></extra>',
      showlegend: false
    });

    var shapes = [];
    var faultLines = Array.isArray(data.fault_lines) ? data.fault_lines : [];

    // Per-line hover detail via an invisible marker trace at each line's top,
    // plus a compact color key (legend proxy trace per family) in the empty
    // top-right. This replaces the old in-plot text labels, which collided into
    // an illegible blob whenever several families shared the low-freq band.
    var hoverX = [];
    var hoverY = [];
    var hoverText = [];
    var hoverColor = [];
    var famOrder = [];
    var seenFamily = {};

    for (var j = 0; j < faultLines.length; j++) {
      var fl = faultLines[j];
      if (!fl || typeof fl.hz !== 'number' || !isFinite(fl.hz)) { continue; }
      if (fl.hz < 0 || fl.hz > fmax) { continue; }

      var fam = fl.family || 'shaft';
      var color = colorForFamily(t, palette, fam);
      var label = fl.label || (fam + ' @ ' + fl.hz.toFixed(1) + ' Hz');

      shapes.push({
        type: 'line',
        xref: 'x',
        yref: 'y',
        x0: fl.hz,
        x1: fl.hz,
        y0: 0,
        y1: yTop,
        line: { color: color, width: 1.25, dash: 'dash' },
        opacity: 0.7,
        layer: 'above'
      });

      hoverX.push(fl.hz);
      hoverY.push(yTop);
      hoverText.push(label + ' (' + fam + ', ' + fl.hz.toFixed(2) + ' Hz)');
      hoverColor.push(color);

      if (!seenFamily[fam]) {
        seenFamily[fam] = true;
        famOrder.push({ fam: fam, color: color });
      }
    }

    // Legend proxy: one dashed swatch per family (no data points drawn) so the
    // color -> family mapping is explicit, living in the chart's empty corner.
    for (var k = 0; k < famOrder.length; k++) {
      traces.push({
        type: 'scatter',
        mode: 'lines',
        name: famOrder[k].fam,
        x: [null],
        y: [null],
        line: { color: famOrder[k].color, width: 2, dash: 'dash' },
        hoverinfo: 'skip',
        showlegend: true
      });
    }

    if (hoverX.length) {
      traces.push({
        type: 'scatter',
        mode: 'markers',
        name: 'fault lines',
        x: hoverX,
        y: hoverY,
        marker: { color: hoverColor, size: 6, symbol: 'triangle-down', opacity: 0.9 },
        text: hoverText,
        hovertemplate: '%{text}<extra></extra>',
        showlegend: false
      });
    }

    var layout = baseLayout(t, {
      xaxis: Object.assign({}, baseLayout(t).xaxis, {
        title: { text: 'Frequency (Hz)', font: { color: t.muted, size: 12 } },
        range: [0, fmax]
      }),
      yaxis: Object.assign({}, baseLayout(t).yaxis, {
        title: { text: 'Amplitude', font: { color: t.muted, size: 12 } },
        range: [0, yTop]
      }),
      shapes: shapes,
      showlegend: true,
      legend: {
        x: 0.99, xanchor: 'right',
        y: 0.99, yanchor: 'top',
        bgcolor: t.surface,
        bordercolor: t.line,
        borderwidth: 1,
        font: { family: t.mono, size: 10, color: t.ink },
        itemsizing: 'constant',
        tracegroupgap: 0
      }
    });

    window.Plotly.react(el, traces, layout, PLOT_CONFIG);
  }

  // ---- 3) orbit ---------------------------------------------------------

  function noOrbitNote(el) {
    el.innerHTML = '<div style="display:flex;align-items:center;justify-content:center;' +
      'height:100%;width:100%;min-height:120px;color:var(--muted,#5b6b80);' +
      'font-family:var(--font,Inter,system-ui,sans-serif);font-size:0.85rem;' +
      'text-align:center;padding:0 1rem;">' +
      'No proximity-probe channels for orbit</div>';
  }

  function orbit(elId, data) {
    var el = getEl(elId);
    if (!el) { return; }

    if (!data || isEmptyArray(data.x) || isEmptyArray(data.y)) {
      noOrbitNote(el);
      return;
    }

    var t = theme();
    var unit = data.unit || 'um';

    var trace = {
      type: 'scatter',
      mode: 'lines',
      x: data.x,
      y: data.y,
      line: { color: t.accent, width: 1.25 },
      hovertemplate: 'dis1 %{x:.2f}<br>dis2 %{y:.2f}<extra></extra>'
    };

    var layout = baseLayout(t, {
      xaxis: Object.assign({}, baseLayout(t).xaxis, {
        title: { text: 'dis1 (' + unit + ')', font: { color: t.muted, size: 12 } }
      }),
      yaxis: Object.assign({}, baseLayout(t).yaxis, {
        title: { text: 'dis2 (' + unit + ')', font: { color: t.muted, size: 12 } },
        scaleanchor: 'x',
        scaleratio: 1
      })
    });

    window.Plotly.react(el, [trace], layout, PLOT_CONFIG);
  }

  // ---- export -----------------------------------------------------------

  window.PrismCharts = {
    spectrum: spectrum,
    envelope: envelope,
    orbit: orbit
  };
})();
