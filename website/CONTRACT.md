# PRISM showcase site — BUILD CONTRACT

A **standalone, zero-build** static site in `website/`. No npm, no bundler. Pages are
plain `.html` that pull shared CSS + JS by relative path. Open `index.html` directly or
serve the folder. Identity = **phosphor instrument** (NOT the dark control-room landing,
NOT the React console). Keep all three pages visually coherent via the tokens below.

> Core ethos (from the project): **physics is ground truth; the model confirms.** All charts
> render REAL ZHT1 data. Never fabricate curves.

## Pages
- `index.html` — Home: 3D rotor hero, scrollytelling story, capabilities, CTA. (REFERENCE PAGE — match its polish.)
- `workbench.html` — **The Workbench**: a dotted-grid canvas of **draggable / resizable** instrument panels (the signature "movable elements" experience). Healthy⇄Defective toggle.
- `results.html` — **Signal Lab**: gallery of every signal-processing result (FFT, envelope, orbit, spectrogram, spectral kurtosis, cepstrum, ISO 20816, model-vs-physics), healthy vs defective.

## Every page's `<head>` + shell (copy verbatim, change `<title>` + active nav)
```html
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#04070a">
<link rel="icon" type="image/svg+xml" href="assets/favicon.svg">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Archivo:wght@500;600;700;800&family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="styles/tokens.css">
<link rel="stylesheet" href="styles/base.css">
<link rel="stylesheet" href="styles/<page>.css">
```
- First element in `<body>`: `<div class="field-bg" aria-hidden="true"></div>` (the dotted/scanline backdrop).
- Then the shared **nav** and, at the end, the shared **footer** (markup in `index.html` — copy it, set `aria-current` is automatic via reveal.js).
- Before `</body>`, in order: `<script src="js/data.js"></script>` and/or `<script src="js/site-data.js"></script>`, then `<script src="js/lib/charts.js"></script>`, `js/lib/drag.js` (workbench only), `<script src="js/lib/reveal.js"></script>`, then the page script `<script type="module" src="js/<page>.js"></script>` (module only if it imports three; else plain).

## Design tokens (`styles/tokens.css`) — USE THESE, never raw hex in pages
- Surfaces: `--bg`, `--panel`, `--panel-2`, `--panel-3`. Text: `--ink`, `--ink-dim`, `--muted`. Lines: `--line`, `--line-2`, `--line-3`.
- **Two meaning-bearing data colours:** `--trace` (phosphor green = what the machine MEASURES) and `--signal` (amber = PRISM/system/UI). `--ion` (cyan) = model, used sparingly.
- Fault families: `--shaft`(amber) `--ftf`(cyan) `--bpfo`(orange) `--bpfi`(red) `--bsf`(violet). Severity: `--ok --watch --warn --crit`.
- Type: `--font-display` (Archivo, headings), `--font-body` (Inter), `--font-mono` (JetBrains Mono — all labels/readouts/eyebrows). Classes: `.display .h2 .h3 .eyebrow .lede .mono .tnum`.
- Radii are **sharp** (2–8px). Motion tokens `--dur-1..4`, `--ease`, `--ease-out`, `--spring`. Spacing `--s1..s10`, `--gutter`, `--maxw`.
- Reusable components in base.css: `.btn .btn--solid .btn--trace`, `.tag` (+ `.led .led--live`), `.panel` (`.panel__head .panel__title .panel__dot .panel__body .panel__corner--tl/tr/bl/br`), `.readout` (dl/dt/dd), `.nav .brand .nav__links`, `.footer`, `.wrap .section .stack .row .spread .eyebrow`. `[data-reveal]` fades/rises in; wrap groups in `[data-reveal-group]` for auto-stagger.

## Real data (already on disk)
`js/data.js` → `window.PRISM_DATA` (light, 900-pt, healthy 1500rpm): `{ meta, wave:[…], spectrum:{f,a}, orbit:{x,y}, faults:{shaft,FTF,BPFO,BPFI,BSF} }` (normalised 0..1).

`js/site-data.js` → `window.PRISM_SITE` (full pipeline, **use for results.html + workbench.html**):
```
{ geometry:{part,Nb,Bd,Pd,theta_deg,estimated},
  model:{arch,macro_f1,agree}, iso_boundaries:{A_B,B_C,C_D},
  cases:{ healthy:{…}, defective:{…} } }
```
Each case:
```
meta:{file,label,rpm,fr_hz,fs_hz}
wave:[…900] (norm), wave_peak (m/s^2), rms
spectrum:{f:[…],a:[…]}          // 2..500 Hz, a norm 0..1
envelope:{f:[…],a:[…],band_hz}  // Hilbert envelope spectrum 2..400 Hz
orbit:{x:[…],y:[…]}             // norm -1..1
spectrogram:{f:[…],t:[…],z:[[…]]} // z[freq][time] in 0..1, up to 16 kHz
sk:{f:[…],a:[…]}                // spectral kurtosis (excess) vs Hz
cepstrum:{q:[…ms],a:[…]}        // real cepstrum, quefrency ms, a norm
iso:{rms_mms,zone:"A|B|C|D",boundaries}
faults:{shaft,FTF,BPFO,BPFI,BSF} // Hz, from physics/fault_frequencies.py
attribution:{shaft,FTF,BPFO,BPFI,BSF} // 0..1 fractions (envelope band energy)
```
Real numbers to surface: bearing **SKF 6203**, Nb 8, Bd 6.747 mm, Pd 28.5 mm; fs **51.2 kHz**;
1500 rpm → fr 25 Hz; **BPFO 76.3**, BPFI 123.7, FTF 9.5, BSF 49.8 Hz; healthy ISO ≈ zone C,
defective ≈ zone D; model = transformer, leave-one-speed-out macro-F1 **0.992**, physics AGREE.

## `window.PrismCharts` (charts.js) — controller `{redraw,setData,stop,canvas}`
- `waveform(canvas, wave[], {color?, width?, animated?})`
- `spectrum(canvas, {f,a}, {faults?, fmax?, color?, harmonics?, hideShaft?})` — draws fault lines + labels
- `orbit(canvas, {x,y}, {color?, animated?})`
- `spectrogram(canvas, {f,t,z}, {})`
- `curve(canvas, {x,y}, {color?, ymin?, ymax?, threshold?, xunit?, xdp?})` — for SK, cepstrum
- `bars(canvas, [{label,value,color}], {dp?})` — attribution
- `isoGauge(canvas, {rms_mms,zone,boundaries}, {})`
Canvas must have a CSS height (charts read clientHeight). Pass `animated:true` only for hero/feature charts.

## `window.PrismDrag` (drag.js, workbench only)
`PrismDrag.board(containerEl, { grid?, storageKey?, padding? })` → `{reset(), arrange(), save()}`.
Each draggable child: `<div class="wb-panel" data-panel="ID" data-title="Spectrum">` with a
`[data-drag-handle]` (use `.panel__head`) and optional `[data-resize]` corner. The board auto-flows
initial positions, restores saved layout, supports arrow-key nudge. Provide visible buttons that call
`reset()` / `arrange()`.

## Non-negotiables (UX guardrails)
Touch targets ≥44px · visible focus rings (don't remove) · `prefers-reduced-motion` respected (charts/anim already guard) · color never the ONLY signal (label fault lines, zones) · keyboard reachable · no layout shift (reserve chart heights) · ASCII-only in any console output · no emoji as icons (use inline SVG) · zero console errors.
