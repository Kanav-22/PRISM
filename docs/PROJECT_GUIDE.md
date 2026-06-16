# PRISM_BEST — Project Guide & Build Plan (V2, from scratch)

> This document is the single guiding reference for the rebuilt project, **PRISM_BEST**.
> It is written to be dropped into the new repo (as `docs/PROJECT_GUIDE.md`) and followed
> by both the human team and any AI agents. It captures **what the system is, what it must
> do, the full pipeline, how each stage connects, the exact data form, the build order, and
> every problem from V1 we must not repeat.**
>
> **Status: planning only. No code is to be written until this guide is approved and the new
> `PRISM_BEST` folder is created.**

---

## 1. Context — why we are rebuilding

V1 (the `M:\PRISM` folder) worked end-to-end but was built **reactively**: the ML model came
first (a transformer trained on CWRU to 99.93%), and physics, XAI, and RAG were bolted on
afterwards to justify it. The mentor's review identified the core flaw: a black-box model with
decorative explanations is not defensible for an industrial health-monitoring system.

**V2 inverts the authority.** Classical vibration physics is the ground truth. The pipeline is:

```
Hardware (ZHT1 rig) -> OROS / NVGate DAQ -> exported recording
   -> PHYSICS: FFT peaks matched against theoretical fault frequencies (done by hand first,
              then automated) -> this DEFINES what condition each session is (the label)
   -> ML MODEL: learns to reproduce the physics-confirmed diagnosis, fast and at scale
   -> XAI: proves the model agrees with the physics (SHAP + counterfactual)
   -> RAG: turns the diagnosis into cited, standards-grounded, machine-specific advice
   -> WEB APP: presents it all (LAST — not built until everything above is solid)
```

The single design rule that follows from this: **physics, the model, and DSP are three
co-equal experts fused by a condition-aware gate (Phase 8).** When they disagree, the
disagreement is surfaced, not hidden.

> **Superseded (2026-06-17).** The original rule was "physics is primary, the model
> confirms; when they disagree, physics wins." Phase 8 replaces the physics veto with
> reliability-gated fusion of three co-equal experts. Physics stays an independent,
> first-class expert and the single source of fault-frequency truth — it is simply
> weighted, not dominant. The invariant that survives: disagreement is always surfaced.

---

## 2. What PRISM_BEST is (system identity)

PRISM_BEST is a **physics-informed bearing & rotor health-monitoring system** for the ZHT1
rotor test bench. It has **two delivery modes built on one shared engine**:

1. **Post-run diagnosis** (primary workflow today): a recording is exported from OROS, ingested,
   and turned into a structured diagnostic report — spectrum, matched fault frequencies, health
   index, severity, and advisory.
2. **Live monitor**: the same engine runs continuously on incoming recordings / streamed data,
   showing health on a dashboard and raising an alarm when a fault signature appears.

**Primary users: both, via a view toggle** — an *Expert* view (raw spectra, matched frequencies,
configurable parameters; for the lab team and the writeup) and an *Operator* view (plain-language
state + recommended action).

**Rig scope (confirmed): bearings + shaft + rotor disc only. No gearbox.** The physics engine is
still built **extensible** so gear-mesh analysis could be added later with no rework.

---

## 3. What is expected from it (success criteria)

- **Physically correct:** every diagnosis traces to a matched theoretical frequency or shaft
  signature the team can verify by hand. No unexplained verdicts.
- **A professional model:** does not overfit or underfit; validated **across operating
  conditions** (not a random split); honest accuracy that holds at speeds/loads it was not
  trained on. Preferably a transformer, but the architecture is chosen **empirically by
  benchmark**, not assumed.
- **Genuine XAI:** SHAP **and** counterfactual ("what minimal change would make this read
  healthy?"), tied back to physics. Not a decorative heatmap.
- **Non-gimmicky RAG:** advice is grounded in real standards, datasheets, and the lab manual,
  cites its sources, and is specific to *this machine's this reading* — not a generic chatbot.
- **Config-driven:** sampling rate, bearing geometry, classes, thresholds, channel routing —
  all live in one config file and can be changed without touching code.
- **Looks professional:** the final website is aesthetic and bespoke, not a generic
  AI-generated template.

---

## 4. The data form (know this cold before any code)

This is where V1 lost the most time. Document and respect the exact formats.

### 4.1 ZHT1 / OROS export (`.txt`)
- Tab-separated, **latin-1 encoded** (contains the squared char = byte `0xB2` — UTF-8 read will crash).
- Sections delimited by `BEGIN_HEADER` / `BEGIN_INFO` / `BEGIN_DATA` / `END_DATA`.
- The header **pre-writes the expected total sample count** at recording start — it does **not**
  reflect the actual rows written. Never trust it; count actual data rows. (In V1 a file claimed
  1.5M samples but held 1024 — the loader was right, the recording was just short.)
- **5 channels** in current setup: `acc` (accelerometer, IN1), `vel` (velocity, IN2),
  `dis1` & `dis2` (eddy-current proximity probes, IN3/IN4), plus an external sync column.
- **Sampling rate:** currently 25600 Hz. **Mentor has directed raising it to ~51.2 kHz**
  (confirm exact value — likely 51200, the natural 2x OROS step). This becomes `source_fs`.
- **No tachometer on the OROS** (mentor confirmed it is not needed). Shaft speed is either
  entered manually or estimated from the 1X spectral peak.

**Robust loader rules (carry forward from V1's hard-won fixes):**
- Open with `encoding="latin-1", errors="replace"`.
- Extract the data section line-by-line into a `io.StringIO` buffer, skipping `END_DATA`.
- Parse with `pandas.read_csv(buf, sep="\t", header=None, engine="c", usecols=range(n_tracks))`.
  (Regex separators + the python engine mis-parsed large files in V1.)

### 4.2 CWRU reference data
- Accelerometer only. Available at **12 kHz and 48 kHz** drive-end. **Use the 48 kHz set** — it
  is far closer to 51.2 kHz, so upsampling adds the fewest artifacts.
- Used **only to pretrain** the model, which is then transferred/mapped to ZHT1.

### 4.3 Channel routing (modular, **alterable** — to be finalized with mentor)
- `acc` -> the **ML model** (this is what transfers from CWRU).
- `dis1`, `dis2` -> **physics layer**: shaft orbit / centerline analysis (imbalance, misalignment).
- `vel` -> **ISO overall vibration level** (ISO 20816 velocity zones).
- This split is config-driven so it can change after the mentor discussion.

### 4.4 Sampling-rate reconciliation (config-driven, **changeable any time**)
- `model_fs` (the rate the model and physics run at) lives in config.
- Default plan: **upsample CWRU -> `model_fs` (~51.2 kHz)**. 12000->51200 is exactly x64/15;
  48000->51200 is exactly x16/15 (cleaner — another reason to use 48 kHz CWRU).
- One config value flips the whole pipeline's rate. Nothing is hardcoded.

### 4.5 Model input window
- Single channel (acc), windows of `window_size` samples, normalized per-window.
- **Window size is a benchmark choice**, but it must span **several shaft revolutions** so
  low-frequency fault tones are resolvable. (At 51.2 kHz, a window must be much longer than
  V1's 1024 samples to cover the same number of revolutions — size it by *time*, not sample count.)

### 4.6 Bearing fault-frequency formulas (the physics core — `physics/fault_frequencies.py`)

These are the formulas the team matches against FFT peaks by hand, and that the engine
automates. **Single source of truth — defined once, imported everywhere.**

```
Symbols:
  fr = shaft rotational frequency = RPM / 60        (Hz)   [config: rpm, or estimated 1X peak]
  n  = number of rolling elements (balls)                  [config: Nb]
  d  = rolling-element (ball) diameter                     [config: Bd]
  Dp = pitch diameter                                      [config: Pd]
  B  = contact angle (degrees)                             [config: theta_deg]

Fundamental fault frequencies (output in Hz when fr is in Hz):

  FTF  (cage / fundamental train freq):
        FTF  = (fr / 2) * ( 1 - (d / Dp) * cos B )

  BPFO (ball pass frequency, OUTER race):
        BPFO = (n * fr / 2) * ( 1 - (d / Dp) * cos B )

  BPFI (ball pass frequency, INNER race):
        BPFI = (n * fr / 2) * ( 1 + (d / Dp) * cos B )

  BSF  (ball spin frequency — standard convention):
        BSF  = ( Dp * fr / (2 * d) ) * ( 1 - ( (d / Dp) * cos B )^2 )

  BDF  (ball DEFECT frequency = 2 x BSF — the form the mentor pasted):
        BDF  = ( Dp * fr / d ) * ( 1 - ( (d / Dp) * cos B )^2 )
```

**The exact formulas you provided (mentor's notation, shaft freq f, n balls, B contact angle,
Dp pitch dia, d ball dia):**

```
  BPFO = (n / 2) * f * ( 1 - (d / Dp) * cos B )
  BPFI = (n / 2) * f * ( 1 + (d / Dp) * cos B )
  FTF  = (1 / 2) * f * ( 1 - (d / Dp) * cos B )
  BSF  = (Dp / d) * f * ( 1 - ( (d / Dp) * cos B )^2 )   <- this is the DEFECT form (= 2 x spin)
```

**Convention note (important):** the mentor's BSF uses `(Dp/d)` (no /2), which is **twice** the
standard ball *spin* frequency — i.e. the ball *defect* frequency (a defect on a ball strikes a
race twice per ball revolution). The engine computes **both** `BSF` (spin) and `BDF` (defect) and
labels them, so a detected peak matches whichever convention a source uses.

**Sanity relationships (use as unit tests):** `BPFO + BPFI = n * fr` and `FTF = BPFO / n`.

**The engine searches more than fundamentals:** each fault also shows **harmonics (x1...x5)** and
characteristic **sidebands** — `BPFI +/- fr` (rotating inner race), `BSF/BDF +/- FTF` (ball) — so
matching is done over harmonics and sideband families, not just the base tone.

---

## 5. The full pipeline & how each stage connects

```
[ZHT1 rig: normal / inner / outer / ball bearing, x2 loads, 2-3 speeds]
        | vibration
        v
[OROS DAQ @ ~51.2 kHz, NVGate] --exports .txt-->  data/zht1_raw/<session>/
        |
        v
INGESTION  (ingestion/)
  oros_loader.py  -> robust parse -> channels @ source_fs
  resample.py     -> acc resampled/aligned to model_fs (config-driven)
  windowing.py    -> normalized windows
  cwru_loader.py  -> CWRU 48 kHz -> upsample to model_fs (pretraining only)
        |
        +--------------> PHYSICS  (physics/)            <-- GROUND TRUTH
        |     fault_frequencies.py  single source of truth: shaft 1X/2X/3X,
        |                           BPFI/BPFO/FTF/BSF + BDF(=2*BSF), sidebands, harmonics
        |     spectrum.py           FFT (Hz axis), envelope (Hilbert demod), peak detect,
        |                           shaft-speed estimate (1X) with manual override
        |     orbit.py              dis1/dis2 -> orbit & centerline (imbalance/misalignment)
        |     iso_levels.py         vel -> ISO 20816 A/B/C/D severity zone
        |     diagnose.py           ORCHESTRATOR -> structured diagnostic report:
        |                           matched peaks, %deviation, ranked findings, plain summary
        |                           -- used by hand FIRST to LABEL sessions --
        |
        v
MODEL  (model/)   learns to reproduce the physics-confirmed label, fast
   datamodule.py     cross-condition splits (leave-one-speed/load-out) — NOT random
   pretrain_cwru.py  stage 1: train from scratch on CWRU (upsampled)
   transfer_zht1.py  stage 2: transfer/fine-tune on physics-labelled ZHT1
   architectures/    candidate models for benchmark (transformer preferred, must prove it)
   heads.py          3 outputs: class + health index (0-100) + anomaly (healthy-trained)
   benchmark.py      pick the winner on cross-condition validation
        |
        v
XAI  (xai/)
   shap_analysis.py       which frequencies drove the decision
   counterfactual.py      minimal change to flip to "healthy" — the compelling explanation
   physics_agreement.py   overlay model-important freqs on physics theoretical freqs ->
                          explicit "MODEL AGREES WITH PHYSICS" check (headline credibility)
        |
        v
RAG  (rag/)
   knowledge/   datasheets (each component) + BEST lab manual + ISO/standards + handbooks
   ingest.py    build vector store
   advisor.py   consumes the LIVE diagnostic numbers (matched freq, ISO zone, health index,
                counterfactual) -> returns cited, standards-referenced, machine-specific advice
        |
        v
INTELLIGENCE  (intelligence/)   consensus buffer, progression trend, severity classifier
        |                       (carry the working V1 logic — it was sound)
        v
API  (api/)   FastAPI: /diagnose, /health, websockets; watcher.py for live folder mode
        |
        v
WEB APP  (app/)   LAST PHASE — aesthetic dual-view (Expert / Operator), Vercel + Render
```

**The key connections (what feeds what):**
- Physics output is **both** a live diagnosis **and** the **label generator** for training data.
- The model is trained on **physics-confirmed labels**, so XAI's "agreement with physics" is a
  real, closed-loop validation — not circular hand-waving, because physics frequencies are
  derived from bearing geometry, independent of the model.
- RAG never invents: it is handed the actual numbers the physics/model produced and grounds its
  advice in indexed authoritative documents.

---

## 6. Repository layout (`PRISM_BEST/`)

```
PRISM_BEST/
  config/config.yaml        # SINGLE SOURCE OF TRUTH (rates, geometry, classes, thresholds, paths)
  data/
    cwru/                   # CWRU 48 kHz drive-end (pretraining)
    zht1_raw/               # raw OROS .txt, organized per session
    zht1_processed/         # windowed + labelled arrays
    manifest.csv            # DoE manifest: one row per recording
  ingestion/                # oros_loader, cwru_loader, resample, windowing
  physics/                  # fault_frequencies, spectrum, orbit, iso_levels, diagnose
  model/                    # datamodule, architectures/, pretrain_cwru, transfer_zht1, heads, benchmark, evaluate
  xai/                      # shap_analysis, counterfactual, physics_agreement
  rag/                      # knowledge/, ingest, advisor
  intelligence/             # consensus, progression, severity
  storage/                  # persistence interface: SQLite (local) / Postgres (hosted)
  api/                      # main (FastAPI), watcher
  app/                      # frontend — LAST
  docs/                     # PROJECT_GUIDE.md (this file), DoE_matrix.md, V1_postmortem.md
  tests/
```

### 6.1 Data persistence & storage — the database decision

Decided up front so it does not become a late-stage surprise. What gets stored, and where:

| Data | Store | Why |
|---|---|---|
| Raw OROS `.txt`, processed `.npy` windows, model weights | **Filesystem** | Large, non-relational, versioned on disk |
| DoE manifest + diagnosis / prediction history + session metadata | **SQLite** (one file, built into Python, zero-config) | Relational, queryable, reproducible, no server |
| RAG knowledge embeddings | **ChromaDB** (embedded, persists to disk) | Purpose-built local vector store |

- **Local lab use and all of Phases 0-6: NO external/managed database needed.** SQLite +
  ChromaDB + filesystem cover everything, cost nothing, run fully offline.
- **Hosted website (Phase 7) — the one gotcha:** Render's (and most PaaS) filesystem is
  **ephemeral** and resets on every deploy, so a local SQLite file will **not** persist there.
  - Hosted site shows only the **current/latest diagnosis** (live demo) -> still no managed DB.
  - Hosted site must **persist history / show trends / serve multiple users** -> use a
    **managed Postgres**. Recommended **Supabase** (free tier = Postgres + storage + auth) or
    **Render's own managed Postgres**. **Avoid AWS RDS/S3** — heavier and paid, no benefit here.
- **Design rule that makes this a non-event:** all persistence goes behind a thin **`storage/`
  interface** from Phase 0 (SQLite implementation locally; Postgres implementation if hosted).
  Switching backends is then a config change, not a rewrite.

---

## 7. Build order (phases — agents follow this sequence)

**Phase 0 — Foundation (build first, no lab data needed)**
- Scaffold repo; write `config/config.yaml` as the single source of truth; write `CLAUDE.md`
  with the cross-cutting rules in section 9.
- Port the robust `oros_loader.py` (with all section 4.1 fixes) and `cwru_loader.py`.
- *Verify:* load an existing healthy recording end-to-end, print channel count, fs, duration.

**Phase 1 — Physics engine (build now; works today on the healthy recording)**
- `fault_frequencies.py` (single source of truth), `spectrum.py` (FFT + Hilbert envelope + peak
  detect + shaft-speed estimate w/ manual override), `orbit.py`, `iso_levels.py`,
  `diagnose.py` (orchestrator -> structured report).
- *Verify:* on the healthy recording at the set RPM -> shaft 1X ~ RPM/60, **no** bearing-fault
  matches above threshold, verdict "healthy", clean envelope. This same tool then assists the
  by-hand labelling.

**Phase 2 — Data-collection system (design now, run in lab)**
- DoE matrix: **health state x 2 loads x 2-3 speeds x replicates**, balanced & documented in
  `docs/DoE_matrix.md`.
- `manifest.csv` schema: health state, speed, load, replicate, bearing serial/geometry, OROS
  file, duration, timestamp.
- Document the **by-hand FFT-vs-formula labelling procedure** (your pen-and-paper step) as the
  authoritative way each session gets its label.

**Phase 3 — ML (design now, train when fault data exists)**
- `datamodule.py` with **cross-condition splits** (leave-one-speed-out / leave-one-load-out).
- Pretrain from scratch on CWRU (upsampled) -> transfer to physics-labelled ZHT1.
- Benchmark candidate architectures (transformer preferred but must win on cross-condition
  validation); 3 heads (class + health index + anomaly); proper regularization, honest metrics.

**Phase 4 — XAI** — SHAP + counterfactual + `physics_agreement.py` ("model agrees with physics").

**Phase 5 — RAG** — build `knowledge/` (component datasheets + BEST lab manual + ISO 20816 and
related standards + vibration/maintenance handbooks); `advisor.py` consumes live diagnostic
numbers and returns cited, machine-specific advice.

**Phase 6 — Integration** — API (`/diagnose`, websockets), live `watcher.py`, intelligence layer
(consensus/progression/severity carried from V1).

**Phase 7 — Website (LAST)** — aesthetic dual-view frontend; deploy Vercel (frontend) + Render
(API). Not started until 0-6 are solid.

---

## 8. V1 post-mortem — problems we must not repeat

**Architectural / strategic**
1. **ML-first, everything bolted on.** -> V2: physics is ground truth; model confirms.
2. **No data strategy.** One healthy recording was treated as a dataset. -> V2: DoE matrix +
   manifest designed before collection.
3. **Decorative RAG/XAI.** They didn't connect to physics or each other. -> V2: XAI proves
   physics-agreement; RAG consumes real diagnostic numbers and cites sources.
4. **No system identity.** Tried to be everything. -> V2: one engine, two explicit modes, dual-view UI.
5. **Inflated accuracy from random splits.** 99.93% on a random CWRU split says nothing about a
   real rig. -> V2: cross-condition validation only.
6. **Duplicated physics formulas** (physics_explainer vs planned diagnostics). -> V2: one
   `fault_frequencies.py`, imported everywhere.
7. **BSF convention confusion** (ball *spin* vs *defect* = 2xspin). -> V2: compute and label both.
8. **Bearing geometry hardcoded/estimated, scattered.** -> V2: one config block, marked estimated
   until the technician confirms the serial number.

**Technical (concrete fixes to carry into V2 from day one)**
9. **OROS parsing:** latin-1 encoding, `END_DATA` rows breaking pandas, header pre-writing a fake
   sample count, regex-separator mis-parses. -> Fix: latin-1 + StringIO buffer + `sep="\t"` +
   `engine="c"` (all in section 4.1).
10. **Windows console Unicode crashes** on arrow/multiply/squared chars. -> Use ASCII (`->`, `x`) in all console output.
11. **Module path errors** running the API. -> Set project root on `sys.path` / run from root.
12. **Upload race condition:** file watcher and upload endpoint both processed the same file ->
    "Network error: Failed to fetch". -> Fix: upload only *saves* to the watched folder; the
    watcher is the only processor.
13. **Sampling handled ad hoc** (forced 25600->12000 to fit a fixed model). -> V2: config-driven
    `model_fs`, upsample CWRU instead.
14. **ONNX/deployment rabbit hole** (Phase 5 in V1). -> Deferred; not in scope until the very end.

---

## 9. Cross-cutting rules (put in `CLAUDE.md`)

- **One config file is the single source of truth.** No magic numbers in code — rates, geometry,
  classes, thresholds, channel routing, paths all live in `config/config.yaml`.
- **One source of truth for fault frequencies** (`physics/fault_frequencies.py`); everything else
  imports it.
- **Physics is an independent, co-equal expert (Phase 8).** Derived from geometry + signal
  physics alone (never trained against the model) and still the single source of
  fault-frequency truth, but WEIGHTED alongside the model and DSP experts by the fusion gate
  rather than acting as a veto. Disagreements are always surfaced (`fusion.dissent`).
- **Validate across operating conditions, never a random split.**
- **ASCII-only console output** (Windows cp1252 safe).
- **Loaders trust actual data, not headers.**
- **Build in phase order; the website is last.**
- **Nothing about the model is assumed** — architecture, window size, input representation, and
  sampling are decided by benchmark, then frozen in config.

---

## 10. Open items to confirm (do NOT block Phases 0-1)

- Exact OROS sampling rate (50 vs **51.2 kHz**) — set `source_fs`/`model_fs` once confirmed.
- Bearing **serial number + geometry** (`Nb, Bd, Pd, B`) from the technician -> replaces estimates.
- Final **channel-routing** decision with mentor (kept modular meanwhile).
- Confirm shaft-speed strategy (auto 1X estimate vs manual entry) — engine supports both.
- When fault bearings become available (gates Phase 3 training).
- **Website scope** (live-demo only vs persistent history / multi-user) -> decides whether a
  managed Postgres (Supabase) is needed in Phase 7. No database is needed before then; all
  persistence stays behind the `storage/` interface so the choice can be deferred safely.

---

## 11. Verification per phase

- **Phase 0:** healthy recording loads; correct channel count, fs, duration printed.
- **Phase 1:** `python -m physics.diagnose <healthy_recording>` -> shaft 1X ~ RPM/60, no fault
  matches, "healthy" verdict, clean envelope spectrum.
- **Phase 3:** cross-condition validation report (leave-one-speed/load-out) with honest,
  non-inflated metrics; the model's flagged frequencies match the physics on known cases.
- **Phase 4:** physics-agreement check shows the model's top frequencies coincide with the
  theoretical fault lines on a known fault recording.
- **Phase 5:** advisory cites a real source (e.g. an ISO 20816 zone) and references the specific
  matched frequency / health index from the live diagnosis.
- **End-to-end:** record a known fault bearing -> physics flags the matching frequency -> model
  agrees -> RAG advises with citation -> dashboard (both views) renders it.
