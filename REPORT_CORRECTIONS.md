# PRISM Report — Correction Memo

Cross-checked `BEST_REPORT.pdf` (65 pp.) against the codebase on 2026-06-21.
Confirmed by author: **only the Python twin exists** (no Simulink); **EMD/EEMD were
notebook exploration only** — they do NOT feed the ML model or the DSP expert.

Priority key: **[C]** correctness (must fix before submission) · **[I]** internal
inconsistency · **[+]** strengthening (raises marks).

---

## PART A — Critical truth-alignment fixes [C]

### A1. Digital Twin: MATLAB/Simulink -> Python  (Abstract, §1.2, §1.4, §3.4.4, §4.2, §10.1, ref [14])
The repo has **no MATLAB/Simulink**. The twin is a Python package (`twin/engine.py`,
`signals.py`, `writer.py`) that physically synthesizes vibration for a chosen condition
(normal / outer_race / inner_race / ball_fault) and **writes synthetic OROS `.txt` files
into the same watched folder the real rig uses**, so the full pipeline
(ingest -> physics -> model -> DSP -> fusion -> report) runs with no hardware. It is
exposed as the live **Twin page** (`/api/twin`, condition picker, Start/Stop, raw-waveform
preview) and a Workbench "follow-live" mode.

- **Remove** every "MATLAB/Simulink" / "MathWorks" mention (Abstract p.iii; §1.2 p.2;
  §1.4 p.3; §3.4.4 pp.39-41; §4.2 p.51; §10.1 p.52).
- **Rewrite §3.4.4.1 / §3.4.4.2** — the Simulink block list (`fault_physics` subsystem,
  transfer-function plant, Butterworth block, `classify_fault` block, spectrum-analyzer
  block) describes software you don't have. Replace with the Python twin's real steps:
  per-condition impulse-train + bearing-resonance synthesis -> shaft harmonics + noise ->
  written as an OROS-format `.txt` at a set cadence -> consumed by the *same* diagnostic
  pipeline as the rig.
- **Fig 3.23** ("Simulink model") must be replaced or relabelled; **Fig 3.27** (web Twin
  module) is correct — keep it.
- **Reference [14] (MathWorks)** should be dropped or replaced once Simulink is removed.

> Suggested replacement sentence (Abstract):
> "To extend fault coverage beyond the outer-race data available on the rig, a Python-based
> digital twin was developed that synthesizes vibration for healthy and faulted conditions
> and emits synthetic OROS recordings into the live pipeline, enabling end-to-end validation
> and demonstration without hardware."

### A2. Signal processing: EMD/EEMD were not selected and do not feed the models  (§3.2, §3.3.2, §3.3.3, §3.5.1, §4.2, §10.1)
The deployed system uses **FFT, Hilbert envelope demodulation, spectral kurtosis,
kurtogram band selection, and cepstral rahmonic analysis** — there is no EMD/EEMD/VMD/
wavelet code. The **deep models train on raw waveforms**; the **classical models on 37
hand-crafted features** (stated verbatim in `model_benchmark.md`). The **DSP expert**
(`intelligence/experts.py`) = kurtogram-optimal-band envelope comb energy, gated by
spectral-kurtosis impulsiveness, boosted by cepstral rahmonics, plus time-domain
crest/kurtosis.

- **Do NOT claim** EMD/EEMD were "selected as the primary signal processing methods" or
  that ML models were "trained on features extracted from EMD/EEMD processed signals"
  (§3.2.3 p.21; §3.3.2 p.24; §3.3.3 p.25; §3.5.1 p.41).
- **Table 3.3** (EMD 96.5%, EEMD 97.2%, VMD 93.6%, ...) has no source in the benchmarks.
  Either delete it, or relabel the whole §3.2 as an **exploratory comparison** and state
  clearly that these methods were investigated in notebooks but **not adopted** in the
  final pipeline.
- **Rewrite §3.2** around the methods actually used and shown in the product (envelope
  spectrum, spectral kurtosis, kurtogram, cepstrum). Keep EMD/EEMD/VMD/Wavelet as a brief
  "methods surveyed" paragraph if you want the literature breadth, but the *selected*
  pipeline must be the real one.
- **Fix the DSP expert description** (§3.5.1 p.41 says the 3rd module "evaluates fault
  signatures extracted using EMD and EEMD"): the DSP expert uses
  kurtogram + spectral kurtosis + cepstrum + envelope, independent of physics.

### A3. Fusion weights are swapped, and the gate is not static  (§1.4 p.3, §3.5.1 Table 3.5 p.42, §4.2 p.51)
`config.yaml` base weights are **physics 0.40, model 0.35, DSP 0.25** — **physics carries
the highest base weight, not the Transformer.** The report inverts this and says "greater
importance is given to the Transformer."

- **Table 3.5** -> Physics 40%, Transformer/Model 35%, DSP 25%.
- **Remove** "greater importance given to the Transformer." Physics is co-equal (and
  highest base trust).
- **Add the real mechanism:** these are *base* weights for a **condition-aware analytic
  gate** that rescales each expert's weight per recording using reliability features
  (shaft confidence, model entropy/anomaly, spectral-kurtosis peak, ISO zone), and the
  system **surfaces dissent** when experts disagree rather than hiding it. This
  reliability-gated, dissent-surfacing fusion (Phase 8) is the project's main novelty —
  right now it is omitted and mis-stated as fixed weights.

### A4. "Transformer had the highest accuracy" is false per your own Table 3.4  (Abstract, §1.4, §4.2, §10.1)
Table 3.4 (correct, matches benchmark) shows **Extra Trees highest accuracy (0.951)**,
**CNN-1D highest macro-F1 (0.958)**, **Transformer lowest log-loss (0.135)**. Your
§3.3.4-§3.3.5 already say this correctly. But the Abstract, §1.4, §4.2, and Conclusion
revert to "Transformer achieved the highest classification accuracy."

- **Replace everywhere** with the calibration framing: "The Transformer was selected not
  for the highest accuracy but for the **best probability calibration** (lowest log-loss,
  0.135), which is what the confidence-weighted fusion gate depends on. Its accuracy
  (0.944) and macro-F1 (0.954) are within noise of the top models."

---

## PART B — Internal consistency fixes [I]

### B1. Transformer accuracy stated 3 ways
94.5% (Abstract, §3.3.3.3, Table 3.4=0.944) vs **95.0%** (§1.4, §4.2, §10.1).
-> Use **0.944 (94.4%)** everywhere (matches Table 3.4 and the benchmark).

### B2. §4.2 invents numbers
"CNN 94.6%, RF 94.2%" do not match Table 3.4 (both 0.949). -> Use Table 3.4 values, or
drop the per-model accuracy recap in Results and point to Table 3.4.

### B3. Abstract numbers (94.5 / 94.3 / 93.9)
Don't match Table 3.4. -> Reconcile to: Transformer 0.944 acc / 0.954 macro-F1 / 0.135
log-loss; note CNN-1D and Extra Trees edge it on accuracy.

### B4. Chapter numbering
Results = "Chapter 4", then Conclusion = **"Chapter 10"** (ToC p.iv + body p.52).
-> Renumber Conclusion to **Chapter 5** (and 5.1 / 5.2).

### B5. Acronym consistency
Report uses "Predictive Rotor Integrity and Sensor Monitoring." Codebase uses
"physics-informed bearing & rotor health-monitoring system" everywhere;
`PRESENTATION_PROMPT.md` uses a third expansion. -> Pick ONE expansion and use it in the
report, deck, and (ideally) the site.

### B6. ToC formatting
§1.5/1.6 page numbers are garbled (4,4,5,5 stacked). Clean up the dot leaders/pages.

---

## PART C — Strengthening additions [+]  (high ROI for marks)

### C1. Two-stage transfer learning + cross-condition validation  (add to §3.3.2 / new subsection)
The model is **CWRU-pretrained (48 kHz) then ZHT1 transfer-fine-tuned (51.2 kHz)**, and
validated **leave-one-load-out (CWRU)** / **leave-one-speed-out (ZHT1)** — never a random
split. §3.3.2 currently describes a generic train/test split, which (a) contradicts how
Table 3.4 was actually produced (leave-one-load-out) and (b) hides your most rigorous work.
Add: why random splits on vibration data leak (adjacent windows), and that holding out
entire operating conditions is the honest metric.
- ZHT1 leave-one-speed-out macro-F1 ~0.992 — **re-run/confirm before quoting**; it's from
  the transfer run, not the benchmark suite folder.

### C2. Fusion/gate + dissent  (expand §3.5)
See A3 — describe reliability features, per-recording weight shifting, and dissent
surfacing. This is the headline contribution.

### C3. Physics expert standalone results  (add to §3.4 / §4.2 — you already have the data)
From `physics_eval`: detection **specificity 1.000** (never false-alarms a healthy
bearing), fault-frequency **localization error 1.44 Hz**, perfect IR/OR precision; weak on
ball faults (a known, surfaced limitation — and the reason fusion with model+DSP matters).
This is an honest, strong result currently absent from Results.

### C4. A real Results chapter  (§4)
Currently ~1.5 pages of re-narration. Add actual evidence you already have:
XAI faithfulness (stability 0.970, sparsity 0.966, comprehensiveness 0.836, mean top
freq 2561 Hz), RAG retrieval (below), physics standalone (above), website metrics, and a
fused-verdict example with the dissent flag.

### C5. Engineering rigor  (mention somewhere in §3.6 / deployment)
16,384-sample window (~10 shaft revs), 51.2 kHz resample, **one config.yaml as single
source of truth** (rates/geometry/classes/thresholds), FastAPI REST + WebSocket,
storage seam (SQLite local / Supabase Postgres hosted), zero-build static site,
HF Spaces deployment.

---

## PART D — Verified numbers (use these exact values)

**Model benchmark — CWRU leave-one-load-out (`model_benchmark.md`):**
| Model | Acc | Macro-F1 | ROC-AUC | MCC | Log-Loss |
|---|---|---|---|---|---|
| Transformer | 0.944 | 0.954 | 0.995 | 0.922 | **0.135** (best) |
| CNN-1D | 0.949 | **0.958** (best F1) | 0.993 | 0.929 | 0.220 |
| Extra Trees | **0.951** (best acc) | 0.938 | 0.998 | 0.935 | 0.175 |
| Random Forest | 0.949 | 0.935 | 0.997 | 0.931 | 0.192 |

**Fusion base weights (`config.yaml`):** physics **0.40**, model **0.35**, DSP **0.25**
(condition-aware analytic gate; dissent surfaced).

**Physics expert (`physics_eval`):** specificity 1.000, localization error 1.44 Hz,
acc 0.550, balanced acc 0.625, macro-F1 0.504 (misses ball faults).

**XAI (`xai_eval`):** physics-agreement 0.545, comprehensiveness 0.836, sufficiency 0.087,
stability 0.970, sparsity 0.966, mean top freq 2561 Hz, deletion-AUC ordered 0.160 /
random 0.697, faithfulness gap 0.538.

**RAG (`rag_eval`):** Hit@4 0.917, Precision@4 0.594, Recall@4 0.688, MRR 0.729,
nDCG@4 0.786, citation coverage 1.000, hallucinated sources 0, 28 docs / 242 chunks.

**Website (`website_eval`):** 0 runtime JS deps, 0 third-party/CDN JS, 193.9 KB gzip,
~159 ms load @10 Mbps, 6 pages, own 378-LOC canvas chart library.

**Actual signal-processing / DSP methods:** FFT, Hilbert envelope demodulation, spectral
kurtosis, kurtogram band selection, cepstral rahmonics, ISO 20816 band-limited velocity
RMS, orbit analysis. (NO EMD/EEMD/VMD/wavelet in the pipeline.)

**Model classes:** normal, inner_race, outer_race, ball_fault. cage/FTF is a *surfaced
physics finding*, not a fused class (so "4 fault categories classified" is wrong — it's
3 fault classes + healthy; FTF is computed but not classified). The Limitations section
already states this correctly.
