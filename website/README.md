# PRISM // showcase site

A **standalone, zero-build** marketing + interactive showcase site for PRISM — separate from
the React console (`app/console/`) and the old landing page (`app/landing.html`). Its own
identity: **phosphor instrument** (near-black field, phosphor-green measured traces, amber
system accent, monospace readouts, draggable instrument panels).

Everything it draws is **real ZHT1 bench data** run through the actual pipeline — in keeping
with the project rule *physics is ground truth; never fabricate curves*.

## Run it

No build step, no npm. Two ways:

```bash
# 1) just open it
#    double-click website/index.html   (the 3D hero + charts need a network connection
#                                        for the Google Fonts + three.js CDN)

# 2) serve the folder (recommended — module/CDN paths behave best over http)
python -m http.server 8123 --directory website
#    -> http://127.0.0.1:8123/
```

It is fully **self-contained** — every link stays inside the site; it does not depend on, or
link out to, the FastAPI backend / production console.

## Pages

| Page | What |
|------|------|
| `index.html` | Home — draggable 3D bearing/rotor hero, scrollytelling story (Listen / Transform / Decide), capabilities, telemetry ticker. |
| `workbench.html` | **The Workbench** — a dotted-grid canvas of **drag / drop / resize** instrument panels you rearrange. Healthy ⇄ Defective toggle. Layout persists in `localStorage`. |
| `results.html` | **Signal Lab** — the full signal-processing chain on real data (FFT, Hilbert envelope, orbit, STFT spectrogram, spectral kurtosis, cepstrum, ISO 20816, model-vs-physics + attribution), Healthy vs Defective. |

## Structure

```
website/
  index.html  workbench.html  results.html
  CONTRACT.md            # binding design/API spec (tokens, data shapes, chart/drag APIs)
  styles/  tokens.css base.css home.css workbench.css results.css
  js/      data.js            # light real data (window.PRISM_DATA)
           site-data.js       # full pipeline output, healthy + defective (window.PRISM_SITE)
           home.js workbench.js results.js
           lib/ charts.js      # Canvas2D instrument primitives (window.PrismCharts)
                drag.js        # movable/resizable panels (window.PrismDrag)
                reveal.js      # scroll-reveal, count-up, nav state
  assets/  favicon.svg
```

## Regenerate the data

The real derived series are produced by running the live pipeline on actual recordings:

```bash
python -m scripts.make_site_data      # -> website/js/site-data.js  (healthy + defective @ 1500 rpm)
python -m scripts.make_landing_data   # -> app/static/landing/data.js (also copied to website/js/data.js)
```

`make_site_data.py` loads the OROS files, runs FFT / Hilbert envelope / STFT / spectral kurtosis /
cepstrum / ISO 20816, and pulls fault frequencies from `physics/fault_frequencies.py` (the single
source of truth — BPFO 76.3 Hz / BPFI 123.7 Hz at 1500 rpm for the confirmed SKF 6203 geometry).

## Verify

```bash
python .tmp_qa/site_check.py index workbench results
```

Serves the folder, drives headless Edge, asserts each page renders (charts sized, globals defined,
no horizontal overflow, zero console errors) and writes screenshots to `.tmp_qa/shots/`.
