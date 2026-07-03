/* ============================================================================
   PrismCharts -- Canvas2D instrument primitives for the PRISM showcase site.
   Phosphor traces, physics fault-lines, Lissajous orbit, STFT spectrogram,
   generic curves, bars, ISO gauge. High-DPI, theme-aware (reads CSS vars),
   resize-safe (ResizeObserver), reduced-motion + offscreen aware.

   Every draw fn returns a controller: { redraw(), setData(d), stop(), canvas }.
   Global: window.PrismCharts   (plain script, include on any page).
   See website/CONTRACT.md for the full API.
   ========================================================================== */
(function () {
  "use strict";

  var REDUCE = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var FAULT_COLORS = { shaft: "--shaft", FTF: "--ftf", BPFO: "--bpfo", BPFI: "--bpfi", BSF: "--bsf" };

  function css(name, fallback) {
    var v = getComputedStyle(document.documentElement).getPropertyValue(name);
    return (v && v.trim()) || fallback || "#5ef2a6";
  }
  function fit(canvas) {
    var dpr = Math.min(window.devicePixelRatio || 1, 2);
    var w = canvas.clientWidth || canvas.parentElement.clientWidth || 300;
    var h = canvas.clientHeight || 150;
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    var ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return { ctx: ctx, w: w, h: h };
  }
  function roundRect(ctx, x, y, w, h, r) {
    r = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  /* base controller: handles DPI fit, ResizeObserver, IntersectionObserver,
     and an optional animation loop. drawFn(g, state) where g = {ctx,w,h}. */
  function make(canvas, drawFn, opts) {
    opts = opts || {};
    var state = { data: opts.data, t: 0, visible: true, raf: 0 };
    function redraw() {
      var g = fit(canvas);
      if (g.w < 2 || g.h < 2) return;
      g.ctx.clearRect(0, 0, g.w, g.h);
      drawFn(g, state);
    }
    function loop() {
      state.raf = 0;
      if (!opts.animated || REDUCE || !state.visible) { redraw(); return; }
      state.t += 1;
      redraw();
      state.raf = requestAnimationFrame(loop);
    }
    function start() { if (!state.raf) state.raf = requestAnimationFrame(loop); }
    function stop() { if (state.raf) cancelAnimationFrame(state.raf); state.raf = 0; }

    var ro = new ResizeObserver(function () { redraw(); });
    ro.observe(canvas);
    var io = new IntersectionObserver(function (es) {
      state.visible = es[0].isIntersecting;
      if (state.visible && opts.animated && !REDUCE) start(); else stop();
    }, { threshold: 0.05 });
    io.observe(canvas);

    if (opts.animated && !REDUCE) start(); else redraw();
    return {
      canvas: canvas, redraw: redraw, stop: function () { stop(); ro.disconnect(); io.disconnect(); },
      setData: function (d) { state.data = d; redraw(); }
    };
  }

  /* ---- shared frame: padding + faint grid + axis ticks ------------------- */
  function frame(g, pad, gridX, gridY) {
    var ctx = g.ctx, w = g.w, h = g.h;
    var p = pad || { l: 8, r: 8, t: 8, b: 8 };
    var x0 = p.l, y0 = p.t, iw = w - p.l - p.r, ih = h - p.t - p.b;
    ctx.strokeStyle = css("--grid", "rgba(120,200,165,.05)");
    ctx.lineWidth = 1;
    var i, gx, gy;
    if (gridX) for (i = 0; i <= gridX; i++) {
      gx = x0 + (iw * i) / gridX;
      ctx.beginPath(); ctx.moveTo(gx, y0); ctx.lineTo(gx, y0 + ih); ctx.stroke();
    }
    if (gridY) for (i = 0; i <= gridY; i++) {
      gy = y0 + (ih * i) / gridY;
      ctx.beginPath(); ctx.moveTo(x0, gy); ctx.lineTo(x0 + iw, gy); ctx.stroke();
    }
    return { x0: x0, y0: y0, iw: iw, ih: ih };
  }
  function glowStroke(ctx, color, width, blur) {
    ctx.lineJoin = "round"; ctx.lineCap = "round";
    ctx.strokeStyle = color; ctx.lineWidth = width;
    ctx.shadowColor = color; ctx.shadowBlur = blur || 0;
  }
  function noShadow(ctx) { ctx.shadowBlur = 0; ctx.shadowColor = "transparent"; }

  /* ====================================================================== */
  /* WAVEFORM -- normalised time trace, phosphor, optional left->right sweep */
  /* ====================================================================== */
  function waveform(canvas, wave, opts) {
    opts = opts || {};
    return make(canvas, function (g, st) {
      var data = st.data, ctx = g.ctx;
      var fr = frame(g, { l: 10, r: 10, t: 12, b: 12 }, 0, 4);
      var n = data.length, mid = fr.y0 + fr.ih / 2;
      var color = css(opts.color || "--trace");
      // zero line
      ctx.strokeStyle = css("--line-2"); ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(fr.x0, mid); ctx.lineTo(fr.x0 + fr.iw, mid); ctx.stroke();
      var sweep = (opts.animated && !REDUCE) ? (0.5 + 0.5 * Math.sin(st.t * 0.018)) : 1;
      var cut = Math.max(2, Math.floor(n * sweep));
      glowStroke(ctx, color, opts.width || 1.6, 10);
      ctx.beginPath();
      for (var i = 0; i < cut; i++) {
        var x = fr.x0 + (fr.iw * i) / (n - 1);
        var y = mid - data[i] * (fr.ih / 2) * 0.92;
        i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
      }
      ctx.stroke();
      // bright head dot during sweep
      if (sweep < 1) {
        var hx = fr.x0 + (fr.iw * (cut - 1)) / (n - 1);
        var hy = mid - data[cut - 1] * (fr.ih / 2) * 0.92;
        noShadow(ctx); ctx.fillStyle = css("--trace-2", "#8df7c2");
        ctx.beginPath(); ctx.arc(hx, hy, 2.4, 0, 7); ctx.fill();
      }
      noShadow(ctx);
    }, { data: wave, animated: opts.animated });
  }

  /* ====================================================================== */
  /* SPECTRUM -- FFT/envelope magnitude + physics fault-lines & labels       */
  /* data: {f:[],a:[]} normalised 0..1 ; opts.faults:{name:hz}, opts.fmax    */
  /* ====================================================================== */
  function spectrum(canvas, data, opts) {
    opts = opts || {};
    return make(canvas, function (g, st) {
      var d = st.data, ctx = g.ctx;
      var fr = frame(g, { l: 10, r: 10, t: 14, b: 22 }, 0, 4);
      var f = d.f, a = d.a, n = f.length;
      // faults + fmax may travel WITH the data (live RPM tuner) or via opts
      var fmax = (d && d.fmax) || opts.fmax || f[n - 1];
      var color = css(opts.color || "--trace");
      function X(hz) { return fr.x0 + (fr.iw * Math.min(hz, fmax)) / fmax; }
      function Y(v) { return fr.y0 + fr.ih - v * fr.ih * 0.94; }

      // fault lines (behind the trace)
      var faults = (d && d.faults) || opts.faults || {};
      ctx.font = "10px " + css("--font-mono", "monospace");
      for (var name in faults) {
        if (faults[name] > fmax || name === "shaft" && opts.hideShaft) continue;
        var fc = css(FAULT_COLORS[name] || "--signal");
        var harmonics = opts.harmonics || 1;
        for (var hh = 1; hh <= harmonics; hh++) {
          var hz = faults[name] * hh; if (hz > fmax) break;
          var lx = X(hz);
          ctx.strokeStyle = fc; ctx.globalAlpha = hh === 1 ? 0.55 : 0.22;
          ctx.setLineDash(hh === 1 ? [] : [2, 4]); ctx.lineWidth = 1;
          ctx.beginPath(); ctx.moveTo(lx, fr.y0); ctx.lineTo(lx, fr.y0 + fr.ih); ctx.stroke();
          ctx.setLineDash([]);
          if (hh === 1) {
            ctx.globalAlpha = 0.95; ctx.fillStyle = fc;
            ctx.save(); ctx.translate(lx + 2, fr.y0 + 4); ctx.textAlign = "left"; ctx.textBaseline = "top";
            ctx.fillText(name, 0, 0); ctx.restore();
          }
        }
      }
      ctx.globalAlpha = 1;

      // area fill under trace
      var grad = ctx.createLinearGradient(0, fr.y0, 0, fr.y0 + fr.ih);
      grad.addColorStop(0, css("--trace-soft", "rgba(94,242,166,.12)"));
      grad.addColorStop(1, "transparent");
      ctx.beginPath(); ctx.moveTo(fr.x0, fr.y0 + fr.ih);
      for (var i = 0; i < n; i++) ctx.lineTo(X(f[i]), Y(a[i]));
      ctx.lineTo(fr.x0 + fr.iw, fr.y0 + fr.ih); ctx.closePath();
      ctx.fillStyle = grad; ctx.fill();

      // trace
      glowStroke(ctx, color, 1.4, 8);
      ctx.beginPath();
      for (i = 0; i < n; i++) { var px = X(f[i]), py = Y(a[i]); i === 0 ? ctx.moveTo(px, py) : ctx.lineTo(px, py); }
      ctx.stroke(); noShadow(ctx);

      // x axis ticks (Hz)
      ctx.fillStyle = css("--muted"); ctx.font = "10px " + css("--font-mono", "monospace");
      ctx.textAlign = "center"; ctx.textBaseline = "top";
      var ticks = 5;
      for (i = 0; i <= ticks; i++) {
        var hzt = (fmax * i) / ticks;
        ctx.fillText(Math.round(hzt) + (i === ticks ? " Hz" : ""), fr.x0 + (fr.iw * i) / ticks, fr.y0 + fr.ih + 5);
      }
    }, { data: data });
  }

  /* ====================================================================== */
  /* ORBIT -- Lissajous (dis1 vs dis2) with fading trail + bright head       */
  /* ====================================================================== */
  function orbit(canvas, data, opts) {
    opts = opts || {};
    return make(canvas, function (g, st) {
      var d = st.data, ctx = g.ctx, w = g.w, h = g.h;
      var R = Math.min(w, h) / 2 - 14, cx = w / 2, cy = h / 2;
      // crosshair + rings
      ctx.strokeStyle = css("--grid", "rgba(120,200,165,.05)"); ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(cx - R, cy); ctx.lineTo(cx + R, cy);
      ctx.moveTo(cx, cy - R); ctx.lineTo(cx, cy + R); ctx.stroke();
      ctx.strokeStyle = css("--line");
      [0.5, 1].forEach(function (k) { ctx.beginPath(); ctx.arc(cx, cy, R * k, 0, 7); ctx.stroke(); });

      var x = d.x, y = d.y, n = x.length;
      var color = css(opts.color || "--trace");
      var head = (opts.animated && !REDUCE) ? (st.t * 4) % n : n;
      glowStroke(ctx, color, 1.4, 8);
      ctx.beginPath();
      var drawn = (opts.animated && !REDUCE) ? Math.min(n, head) : n;
      for (var i = 0; i < n; i++) {
        var px = cx + x[i] * R, py = cy - y[i] * R;
        i === 0 ? ctx.moveTo(px, py) : ctx.lineTo(px, py);
      }
      ctx.globalAlpha = 0.85; ctx.stroke(); ctx.globalAlpha = 1; noShadow(ctx);
      if (opts.animated && !REDUCE) {
        var hi = Math.floor(head) % n;
        ctx.fillStyle = css("--trace-2", "#8df7c2");
        ctx.beginPath(); ctx.arc(cx + x[hi] * R, cy - y[hi] * R, 3, 0, 7); ctx.fill();
      }
    }, { data: data, animated: opts.animated });
  }

  /* ====================================================================== */
  /* SPECTROGRAM -- STFT heatmap. data:{f:[],t:[],z:[[..]]} z in 0..1, [f][t] */
  /* ====================================================================== */
  function spectrogram(canvas, data, opts) {
    opts = opts || {};
    return make(canvas, function (g, st) {
      var d = st.data, ctx = g.ctx;
      var fr = frame(g, { l: 34, r: 8, t: 8, b: 18 }, 0, 0);
      var z = d.z, nf = z.length, nt = z[0].length;
      var cw = fr.iw / nt, ch = fr.ih / nf;
      // colormap: black -> trace-dim -> trace -> signal (phosphor heat)
      function color(v) {
        v = Math.max(0, Math.min(1, v));
        var r, gg, b;
        if (v < 0.5) { var u = v / 0.5; r = 8 + u * 30; gg = 20 + u * 154; b = 30 + u * 86; }
        else { var u2 = (v - 0.5) / 0.5; r = 38 + u2 * 217; gg = 174 + u2 * 6; b = 116 - u2 * 32; }
        return "rgb(" + (r | 0) + "," + (gg | 0) + "," + (b | 0) + ")";
      }
      for (var fi = 0; fi < nf; fi++) {
        var row = z[fi], yy = fr.y0 + fr.ih - (fi + 1) * ch;
        for (var ti = 0; ti < nt; ti++) {
          ctx.fillStyle = color(row[ti]);
          ctx.fillRect(fr.x0 + ti * cw, yy, cw + 0.6, ch + 0.6);
        }
      }
      // freq axis (kHz)
      ctx.fillStyle = css("--muted"); ctx.font = "10px " + css("--font-mono", "monospace");
      ctx.textAlign = "right"; ctx.textBaseline = "middle";
      var fmaxk = d.f[d.f.length - 1] / 1000;
      for (var k = 0; k <= 4; k++) {
        var yk = fr.y0 + fr.ih - (fr.ih * k) / 4;
        ctx.fillText((fmaxk * k / 4).toFixed(0) + (k === 4 ? "kHz" : ""), fr.x0 - 5, yk);
      }
      ctx.textAlign = "center"; ctx.textBaseline = "top";
      ctx.fillText("time ->", fr.x0 + fr.iw / 2, fr.y0 + fr.ih + 4);
    }, { data: data });
  }

  /* ====================================================================== */
  /* CURVE -- generic line for SK(f), cepstrum. data:{x:[],y:[]} (y auto-norm)*/
  /* ====================================================================== */
  function curve(canvas, data, opts) {
    opts = opts || {};
    return make(canvas, function (g, st) {
      var d = st.data, ctx = g.ctx;
      var fr = frame(g, { l: 10, r: 10, t: 12, b: 20 }, 0, 4);
      var x = d.x, y = d.y, n = x.length;
      var ymin = opts.ymin != null ? opts.ymin : Math.min.apply(null, y);
      var ymax = opts.ymax != null ? opts.ymax : Math.max.apply(null, y);
      var rng = (ymax - ymin) || 1, xmax = x[n - 1], xmin = x[0];
      function X(v) { return fr.x0 + (fr.iw * (v - xmin)) / (xmax - xmin || 1); }
      function Y(v) { return fr.y0 + fr.ih - ((v - ymin) / rng) * fr.ih * 0.92; }
      // threshold line
      if (opts.threshold != null) {
        ctx.strokeStyle = css("--signal"); ctx.globalAlpha = 0.45; ctx.setLineDash([3, 4]);
        var ty = Y(opts.threshold); ctx.beginPath(); ctx.moveTo(fr.x0, ty); ctx.lineTo(fr.x0 + fr.iw, ty); ctx.stroke();
        ctx.setLineDash([]); ctx.globalAlpha = 1;
      }
      var color = css(opts.color || "--ion");
      var grad = ctx.createLinearGradient(0, fr.y0, 0, fr.y0 + fr.ih);
      grad.addColorStop(0, "rgba(111,217,255,.14)"); grad.addColorStop(1, "transparent");
      ctx.beginPath(); ctx.moveTo(fr.x0, fr.y0 + fr.ih);
      for (var i = 0; i < n; i++) ctx.lineTo(X(x[i]), Y(y[i]));
      ctx.lineTo(fr.x0 + fr.iw, fr.y0 + fr.ih); ctx.closePath(); ctx.fillStyle = grad; ctx.fill();
      glowStroke(ctx, color, 1.4, 7); ctx.beginPath();
      for (i = 0; i < n; i++) { var px = X(x[i]), py = Y(y[i]); i === 0 ? ctx.moveTo(px, py) : ctx.lineTo(px, py); }
      ctx.stroke(); noShadow(ctx);
      ctx.fillStyle = css("--muted"); ctx.font = "10px " + css("--font-mono", "monospace");
      ctx.textAlign = "center"; ctx.textBaseline = "top";
      for (i = 0; i <= 4; i++) {
        var xv = xmin + ((xmax - xmin) * i) / 4;
        ctx.fillText(xv.toFixed(opts.xdp != null ? opts.xdp : 0) + (i === 4 ? (opts.xunit || "") : ""),
          fr.x0 + (fr.iw * i) / 4, fr.y0 + fr.ih + 4);
      }
    }, { data: data });
  }

  /* ====================================================================== */
  /* BARS -- horizontal labelled bars (attribution). items:[{label,value,color}]*/
  /* ====================================================================== */
  function bars(canvas, items, opts) {
    opts = opts || {};
    return make(canvas, function (g, st) {
      var it = st.data, ctx = g.ctx, w = g.w;
      var max = 0; it.forEach(function (d) { max = Math.max(max, d.value); }); max = max || 1;
      var rowH = g.h / it.length, padL = 52, barH = Math.min(14, rowH * 0.5);
      ctx.font = "11px " + css("--font-mono", "monospace");
      it.forEach(function (d, i) {
        var y = i * rowH + rowH / 2;
        ctx.fillStyle = css("--ink-dim"); ctx.textAlign = "right"; ctx.textBaseline = "middle";
        ctx.fillText(d.label, padL - 8, y);
        var bw = (w - padL - 44) * (d.value / max);
        var c = css(d.color || "--trace");
        ctx.fillStyle = css("--panel-3"); roundRect(ctx, padL, y - barH / 2, w - padL - 44, barH, 2); ctx.fill();
        ctx.fillStyle = c; ctx.shadowColor = c; ctx.shadowBlur = 8;
        roundRect(ctx, padL, y - barH / 2, Math.max(2, bw), barH, 2); ctx.fill(); noShadow(ctx);
        ctx.fillStyle = css("--ink"); ctx.textAlign = "left";
        ctx.fillText((d.value * 100).toFixed(opts.dp != null ? opts.dp : 0) + "%", padL + bw + 6, y);
      });
    }, { data: items });
  }

  /* ====================================================================== */
  /* ISO GAUGE -- horizontal A/B/C/D zone bar with measured RMS marker        */
  /* data:{rms_mms, zone, boundaries:{A_B,B_C,C_D}}                            */
  /* ====================================================================== */
  function isoGauge(canvas, data, opts) {
    opts = opts || {};
    return make(canvas, function (g, st) {
      var d = st.data, ctx = g.ctx;
      var fr = frame(g, { l: 12, r: 12, t: 26, b: 22 }, 0, 0);
      var b = d.boundaries, scaleMax = b.C_D * 1.5;
      var zones = [
        { k: "A", lo: 0, hi: b.A_B, c: "--ok" },
        { k: "B", lo: b.A_B, hi: b.B_C, c: "--watch" },
        { k: "C", lo: b.B_C, hi: b.C_D, c: "--warn" },
        { k: "D", lo: b.C_D, hi: scaleMax, c: "--crit" }
      ];
      function X(v) { return fr.x0 + (fr.iw * Math.min(v, scaleMax)) / scaleMax; }
      ctx.font = "11px " + css("--font-mono", "monospace");
      zones.forEach(function (z) {
        var x = X(z.lo), ww = X(z.hi) - X(z.lo), c = css(z.c);
        ctx.fillStyle = c; ctx.globalAlpha = (d.zone === z.k) ? 0.9 : 0.28;
        roundRect(ctx, x + 1, fr.y0, ww - 2, fr.ih, 2); ctx.fill(); ctx.globalAlpha = 1;
        ctx.fillStyle = (d.zone === z.k) ? "#04070a" : css("--ink-dim");
        ctx.textAlign = "center"; ctx.textBaseline = "middle";
        ctx.fillText(z.k, x + ww / 2, fr.y0 + fr.ih / 2);
      });
      // marker
      var mx = X(d.rms_mms);
      ctx.strokeStyle = css("--ink"); ctx.lineWidth = 2; ctx.shadowColor = css("--ink"); ctx.shadowBlur = 8;
      ctx.beginPath(); ctx.moveTo(mx, fr.y0 - 6); ctx.lineTo(mx, fr.y0 + fr.ih + 6); ctx.stroke(); noShadow(ctx);
      ctx.fillStyle = css("--ink"); ctx.textAlign = "center"; ctx.textBaseline = "bottom";
      ctx.fillText(d.rms_mms.toFixed(2) + " mm/s", mx, fr.y0 - 8);
    }, { data: data });
  }

  /* ====================================================================== */
  /* IMF STACK -- EMD/EEMD intrinsic mode functions, one trace per lane.     */
  /* data:{ t:[ms], imfs:[{label,y:[],selected,freq_hz,kurtosis}] }          */
  /* The selected (most-impulsive) IMF is accented; others dimmed.           */
  /* ====================================================================== */
  function imfStack(canvas, data, opts) {
    opts = opts || {};
    return make(canvas, function (g, st) {
      var d = st.data, ctx = g.ctx;
      var imfs = (d && d.imfs) || [];
      if (!imfs.length) return;
      var fr = frame(g, { l: 48, r: 46, t: 8, b: 18 }, 0, 0);
      var laneH = fr.ih / imfs.length;
      var accent = css(opts.accent || "--ion"), dim = css("--trace");
      ctx.font = "10px " + css("--font-mono", "monospace");
      imfs.forEach(function (imf, li) {
        var y = imf.y || [], n = y.length;
        var yc = fr.y0 + laneH * (li + 0.5), half = laneH * 0.42;
        var amax = 0, k; for (k = 0; k < n; k++) { var a = Math.abs(y[k]); if (a > amax) amax = a; }
        amax = amax || 1;
        function Y(v) { return yc - (v / amax) * half; }
        if (imf.selected) { ctx.fillStyle = "rgba(111,217,255,.07)";
          ctx.fillRect(fr.x0, fr.y0 + laneH * li, fr.iw, laneH); }
        ctx.strokeStyle = css("--grid", "rgba(120,200,165,.05)"); ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(fr.x0, yc); ctx.lineTo(fr.x0 + fr.iw, yc); ctx.stroke();
        var col = imf.selected ? accent : dim;
        ctx.globalAlpha = imf.selected ? 1 : 0.5;
        glowStroke(ctx, col, imf.selected ? 1.4 : 1.0, imf.selected ? 7 : 0);
        ctx.beginPath();
        for (var i = 0; i < n; i++) { var px = fr.x0 + fr.iw * (n > 1 ? i / (n - 1) : 0), py = Y(y[i]);
          i === 0 ? ctx.moveTo(px, py) : ctx.lineTo(px, py); }
        ctx.stroke(); noShadow(ctx); ctx.globalAlpha = 1;
        ctx.fillStyle = imf.selected ? accent : css("--ink-dim");
        ctx.textAlign = "right"; ctx.textBaseline = "middle";
        ctx.fillText(imf.label || ("IMF" + (li + 1)), fr.x0 - 6, yc);
        ctx.fillStyle = css("--muted"); ctx.textAlign = "left";
        var fh = imf.freq_hz;
        var lbl = fh == null ? "" : (fh >= 1000 ? (fh / 1000).toFixed(1) + "k" : Math.round(fh)) + "Hz";
        ctx.fillText(lbl, fr.x0 + fr.iw + 6, yc);
      });
      ctx.fillStyle = css("--muted"); ctx.textAlign = "center"; ctx.textBaseline = "top";
      ctx.fillText("time (ms)", fr.x0 + fr.iw / 2, fr.y0 + fr.ih + 4);
    }, { data: data });
  }

  window.PrismCharts = {
    css: css, waveform: waveform, spectrum: spectrum, orbit: orbit,
    spectrogram: spectrogram, curve: curve, bars: bars, isoGauge: isoGauge,
    imfStack: imfStack,
    FAULT_COLORS: FAULT_COLORS, REDUCE: REDUCE
  };
})();
