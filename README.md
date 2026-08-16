---
title: PRISM BEST
emoji: 📈
colorFrom: green
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
---

# PRISM — three co-equal experts, one fused verdict

**Physics-informed bearing and rotor health monitoring for the ZHT1 rotor test bench.**

Every recording is diagnosed three times, independently: by a **physics engine** derived
from bearing geometry, by a **transformer** trained on raw vibration, and by a **DSP
expert** built on spectral kurtosis and cepstral analysis. A condition-aware gate weights
the three into one verdict — and when they disagree, **the disagreement is surfaced, never
hidden**.

[![CI](https://github.com/Kanav-22/PRISM/actions/workflows/ci.yml/badge.svg)](https://github.com/Kanav-22/PRISM/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.12-3776ab?logo=python&logoColor=white)](requirements.txt)
[![PyTorch](https://img.shields.io/badge/PyTorch-transformer-ee4c2c?logo=pytorch&logoColor=white)](model/)
[![FastAPI](https://img.shields.io/badge/FastAPI-API%20%2B%20site-009688?logo=fastapi&logoColor=white)](api/main.py)
[![Tests](https://img.shields.io/badge/tests-244%20passing-3fb950)](tests/)
[![Zero-build UI](https://img.shields.io/badge/frontend-0%20JS%20deps-f7b32b)](website/)
[![Docker](https://img.shields.io/badge/deploy-HF%20Spaces-2496ed?logo=docker&logoColor=white)](Dockerfile)

- Authoritative spec: [`docs/PROJECT_GUIDE.md`](docs/PROJECT_GUIDE.md)
- Always-on rules for every contributor/agent: [`CLAUDE.md`](CLAUDE.md)
- Single source of truth for all settings: [`config/config.yaml`](config/config.yaml)
- Full benchmark report: [`benchmarks/results/PRISM_BENCHMARK_REPORT.md`](benchmarks/results/PRISM_BENCHMARK_REPORT.md)

---

## Why three experts instead of one model

A single classifier that says *"outer race, 99% confident"* is unfalsifiable on a factory
floor. You cannot tell a maintenance engineer to pull a machine apart on a number with no
provenance.

So PRISM runs three genuinely independent diagnosticians and shows its work:

| Expert | Derived from | Blind to | Fails when |
|---|---|---|---|
| **Physics** | Bearing geometry + envelope spectrum. Never trained against the model. | The model's opinion | Faults with weak modulation — ball faults especially |
| **Model** | Transformer over the raw waveform (CWRU pretrain → ZHT1 transfer) | Physics' fault-frequency math | Operating conditions far outside training |
| **DSP** | Kurtogram-band envelope combs, spectral kurtosis, cepstral rahmonics, crest/kurtosis | Both of the above | Low-impulsiveness, smeared signatures |

Their weaknesses are *different*, which is the entire point — and each one's weakness is
measured, not asserted. The physics expert alone scores **macro-F1 0.504** on labelled
CWRU with **0.000 F1 on ball faults**, while holding **1.000 specificity** (it never calls
a healthy bearing faulty). That is a precise, useful instrument with a known blind spot,
not a bad classifier.

> **Governance note (2026-06-17).** Physics used to be an automatic veto. It no longer is —
> it is one weighted expert of three under reliability-gated fusion. It remains the single
> source of truth for fault-frequency math, and it is still never trained against the model.
> The half that holds without exception: **disagreement is surfaced, never hidden**
> (`fusion.dissent`).

---

## A real diagnosis, end to end

Uploading `defective_1500r_noload2.txt` — a real OROS recording from the ZHT1 bench:

![Workbench fusion verdict](docs/screenshots/05b-workbench-fusion-panel.png)

```
FUSION // FINAL VERDICT      Outer Race        72% fused confidence     ANALYTIC GATE

  Physics  40%   Outer Race // 54%
  Model    35%   Outer Race // 99%
  DSP      25%   Outer Race // 64%

  ● ALL THREE EXPERTS AGREE
```

The gate gave physics the largest weight (40%) despite it being the *least* confident
expert (54%) — because at 1500 rpm with a clean shaft-speed estimate, physics is the most
*reliable* signal, and reliability is what the gate weights, not confidence.

The explanation above the verdict is generated, not written:

> The model is 99% confident this recording is an outer race fault.
> It concentrated on the **2.7–3.5 kHz** band, where bearing impacts ring the structure into resonance.
> Physics independently confirms it: an **outer race comb at 77 Hz (×1–×5)**. Model and physics **AGREE**.
> A change of just **0.12% concentrated near 2.9 kHz** would flip the model to healthy — the fault evidence is concentrated there.

That last line is a counterfactual, and it is the most useful sentence on the page: it
says exactly *where* the evidence lives, so a human can go check it.

---

## The site

| Landing | Workbench (full diagnosis) |
|---|---|
| ![Landing](docs/screenshots/01-landing.png) | ![Workbench](docs/screenshots/04-workbench-idle.png) |

| Dashboard | History |
|---|---|
| ![Dashboard](docs/screenshots/03-dashboard.png) | ![History](docs/screenshots/06-history.png) |

| RAG advisor (cited) | Digital twin |
|---|---|
| ![Advisor](docs/screenshots/07-advisor-rag.png) | ![Twin](docs/screenshots/08-digital-twin.png) |

The advisor answers from an indexed knowledge base and **cites its sources** — in the
screenshot above it attributes its recommendation to `bearing_fault_kb.txt`,
`bearing_datasheet.txt` and `maintenance_actions.txt`, and explicitly says *"the urgency is
not explicitly stated for an outer race fault in the provided context"* rather than
inventing one.

`docs/screenshots/` also has the [full-page landing](docs/screenshots/02-landing-full.png),
the [complete workbench diagnosis](docs/screenshots/05-workbench-defective-diagnosis.png),
[API docs](docs/screenshots/09-api-docs.png), and [mobile](docs/screenshots/10-mobile-workbench.png).

---

## Measured results

Every number below is read from `benchmarks/results/*.json` and regenerated by the
`benchmarks/*` scripts. **Protocol throughout: cross-condition validation, never a random
split** — no operating condition seen in training, no window leaking across the split.

### Model — transformer vs. the field

Leave-one-load-out on CWRU (loads 0/1/2/3), 2139 windows, 4 classes. Deep models read the
raw waveform; classical models read a 37-d hand-crafted bearing feature set from the
**same** windows.

| Rank | Model | Family | Macro-F1 | ROC-AUC | LogLoss | Params |
|---:|---|---|---:|---:|---:|---:|
| 1 | cnn1d | deep | **0.943** | 0.993 | 0.220 | 144,598 |
| 2 | **transformer** | deep | 0.933 | **0.995** | **0.135** | 415,494 |
| 3 | xgboost | classical | 0.932 | 0.996 | 0.203 | — |
| 4 | extra_trees | classical | 0.930 | 0.998 | 0.175 | — |
| 5 | random_forest | classical | 0.926 | 0.997 | 0.192 | — |
| … | | | | | | |
| 11 | tcn | deep | 0.797 | 0.979 | 0.429 | 143,926 |
| 12 | dummy_mostfreq | baseline | 0.111 | 0.494 | 25.512 | — |

**Read this honestly:** on clean 4-class CWRU the task is near-saturated — the top five
models sit inside one fold's standard deviation (σ ≈ 0.06–0.07). This benchmark does *not*
crown a runaway winner. Two things survive the noise:

1. The two **raw-waveform deep models lead macro-F1** over every classical model, i.e.
   they handle the minority fault classes better — which is what matters for a safety tool.
2. The transformer is the **best-calibrated model in the entire field** — lowest log-loss
   by ~23% over the best tree and ~40% over CNN-1D, joint-top ROC-AUC. Its probabilities
   mean what they say, which is precisely what a fusion gate needs to consume.

That is why the transformer ships despite CNN-1D's marginally higher macro-F1.

### XAI faithfulness — is the explanation real?

11 labelled CWRU recordings, frequency-band occlusion (64 bands, top-k = 6):

| Metric | Value | Reading |
|---|---:|---|
| Comprehensiveness | 0.836 | probability collapses when top bands removed → they mattered |
| Sufficiency | 0.087 | top bands alone nearly reproduce the call |
| Deletion AUC (ranked) | 0.160 | lower is more faithful |
| Deletion AUC (random) | 0.697 | the baseline it must beat |
| **Faithfulness gap** | **0.538** | > 0 means the attribution ranking is genuinely informative |
| Stability under noise | 0.970 | explanations are reproducible |
| Sparsity | 0.966 | attribution is concentrated, not smeared |
| Mean top attended frequency | **2561 Hz** | the impact-excited resonance band — physically correct |

The model independently learned to look where bearing physics says the evidence is. It was
never told.

**Physics-agreement rate is 0.545, and that is reported rather than buried.** The
disagreements are not random: they are concentrated on ball faults and mid-severity
inner/outer race faults, exactly where the physics expert's envelope modulation is weak.
This is the case *for* fusion, not against it.

### RAG advisor — grounding discipline

Gold set of 24 question→source pairs over 28 documents / 242 chunks:

| Metric | Value |
|---|---:|
| Hit-rate@4 | 0.917 |
| MRR | 0.729 |
| nDCG@4 | 0.786 |
| Citation coverage | **1.000** |
| **Hallucinated sources** | **0** |

### Frontend — the cost of zero dependencies

| Metric | Value |
|---|---:|
| Runtime JS dependencies | **0** |
| Third-party JS / CDN | **0** |
| Build system | none |
| Own canvas chart library | 378 LOC |
| Total payload (gzip) | **193.9 KB** |
| HTML pages | 6 |

Six pages of live instrument charts — spectrum, envelope, orbit, spectrogram, spectral
kurtosis, cepstrum — with no bundler and no charting library.

---

## Architecture

```mermaid
flowchart TB
  OROS[["OROS .txt recording<br/><i>or digital twin</i>"]] --> ING[ingestion/<br/>loader · resample · windowing]

  ING --> PH[physics/<br/>fault_frequencies · spectrum<br/>Hilbert envelope · orbit · ISO 20816]
  ING --> MD[model/<br/>transformer<br/>CWRU pretrain → ZHT1 transfer]
  ING --> DSP[DSP expert<br/>kurtogram · spectral kurtosis<br/>cepstrum · crest/kurtosis]

  PH --> EX[intelligence/experts.py<br/>per-class score vectors]
  MD --> EX
  DSP --> EX

  MD --> XAI[xai/<br/>occlusion · SHAP · counterfactual<br/>physics-agreement]

  EX --> GATE{{"intelligence/fusion.py<br/>reliability-gated weighting"}}
  GATE --> V[["Fused verdict<br/>+ weights + dissent"]]

  XAI --> RPT[api/report.py<br/>build_web_report]
  V --> RPT
  PH --> RPT

  RPT --> RAG[rag/<br/>ChromaDB → cited advisory]
  RPT --> ST[(storage/<br/>SQLite | Postgres)]
  RPT --> WS[/WebSocket /ws/]

  RAG --> SITE[website/<br/>zero-build static site]
  ST --> SITE
  WS --> SITE
```

### Reliability gating, concretely

The gate does not average the experts. It computes reliability features per reading —
`speed`, `shaft_conf`, `model_anomaly`, `model_entropy`, `sk_peak`, `iso_zone` — and scales
each expert's base trust by how reliable *that expert* is *on this particular recording*:

- High shaft-speed confidence → physics is trustworthy → its weight rises.
- High model entropy or anomaly score → the model is out of distribution → its weight falls.
- Low spectral-kurtosis peak → the signal is not impulsive → DSP has little to work with.

`gate: analytic` (deterministic, cold-start-safe) is the shipping default.
`GateNet` — a small learned meta-gate trained with cross-condition leave-one-group-out
(`model/train_gate.py`) — is scaffolded but **deliberately not enabled**: the served model
is ZHT1-transferred, so the learned gate must be trained on ZHT1 fault data rather than
CWRU before it can be trusted.

---

## Data and persistence

### Recordings

| Store | Contents |
|---|---|
| `data/zht1_raw/` | Real OROS `.txt` from the ZHT1 bench — 90 files, ~2.6 GB, healthy + defective across 900–3000 rpm at no-load and 2-load |
| `data/cwru/` | Case Western 48 kHz bearing dataset, used for Stage-1 pretraining |
| `data/twin_incoming/` | Digital-twin generated recordings (`twin/engine.py`) |
| `data/manifest.csv` | Registry of every recording — **sample counts read from actual rows, never from the header** |

> **Loaders trust the file, not the header.** OROS headers pre-write an *expected*
> `Number_of_points` that is routinely wrong — observed: header claimed 11,643,136, the
> file held 974,848. Sampling frequency is read from the header (a real DAQ setting);
> everything else is counted.

Raw recordings are git-ignored (GBs). The **model checkpoints are committed on purpose** —
`model/saved/*.pt` is 1.6 MB each and the model is mandatory in any deploy.

### Database

One `Store` interface, two backends, chosen by config or environment — feature code never
opens a database directly.

```sql
sessions   (id, name, rpm, load, operator, notes, created_at)
recordings (id, session_id → sessions, oros_file, health_state, speed_rpm, load,
            replicate, bearing_serial, bearing_geometry JSON, source_fs,
            duration_s, n_samples, notes, created_at)
diagnoses  (id, recording_id → recordings, source, verdict, health_index, severity,
            shaft_rpm, iso_zone, model_class, model_confidence, matched_peaks JSON,
            notes, created_at, report_json)
```

`source` is `physics | model | consensus`. `report_json` carries the full web report so the
history drill-down replays a stored diagnosis rather than recomputing it.

| Backend | When | Set by |
|---|---|---|
| SQLite (`data/prism.db`) | Local, lab, tests — zero config | default |
| Postgres / Supabase (`storage/schema_postgres.sql`) | Hosted deploy | `PRISM_STORAGE_BACKEND=postgres` + `SUPABASE_DB_URL` |

> **Postgres connection gotcha:** use the Supabase **Session pooler** host
> (`aws-1-<region>.pooler.supabase.com:5432`, IPv4). The direct `db.<ref>.supabase.co` host
> is IPv6-only and will not resolve on an IPv4 network.

### RAG knowledge base

28 curated documents in [`rag/knowledge/`](rag/knowledge/) — bearing fundamentals, fault
frequencies, ISO 20816 severity, signal-processing theory, rotor dynamics, lubrication,
maintenance actions, ZHT1 operating limits and sensor calibration, plus PRISM's own
architecture. `rag/ingest.py` chunks them into a **ChromaDB** collection (`prism_knowledge`,
384-d MiniLM/ONNX embeddings, 242 chunks). The store is git-ignored and rebuilt at image
build time, so the deployed image never downloads at runtime.

---

## Run it

```bash
pip install -r requirements.txt
```

```bash
python -m api.main
```

The site is at `http://127.0.0.1:8000`, API docs at `/docs`.

### Verify

```bash
python -m pytest
```

`244 passed` as of the last run. Phase gates run independently:

```bash
python -m tests.verify_phase7
```

### Regenerate the benchmarks

```bash
python -m benchmarks.model_benchmark && python -m benchmarks.make_charts && python -m benchmarks.make_report
```

### Configuration

Secrets live in a git-ignored `.env` (template: [`.env.example`](.env.example)) or as host
secrets — never committed.

| Var | Purpose |
|---|---|
| `PRISM_STORAGE_BACKEND` | `postgres` for the hosted DB; unset/`sqlite` for local |
| `SUPABASE_DB_URL` | Supabase **Session pooler** URI (IPv4) |
| `PRISM_AUTH_SECRET` | Stable 64-hex secret signing login tokens |
| `GROQ_API_KEY` | Optional — the advisor falls back to a deterministic template without it |

### Deploy

[`Dockerfile`](Dockerfile) is CPU-only torch with the RAG store built at image time,
configured for **Hugging Face Spaces (Docker SDK, port 7860)**. Full steps:
[`docs/deployment_runbook.md`](docs/deployment_runbook.md).

---

## Repository map

```text
config/        config.yaml = SINGLE SOURCE OF TRUTH; load_config() helper
data/          cwru/ · zht1_raw/ · zht1_processed/ · twin_incoming/ · manifest.csv
ingestion/     oros_loader · cwru_loader · resample · windowing · manifest
physics/       fault_frequencies (one source of truth) · spectrum · orbit
               iso_levels (ISO 20816) · diagnose (orchestrator)
model/         datamodule (cross-condition splits) · architectures/ (cnn1d/tcn/transformer)
               heads · engine · pretrain_cwru · transfer_zht1 · benchmark · train_gate
xai/           attribution (band occlusion) · shap_analysis · counterfactual
               physics_agreement
intelligence/  experts.py (physics | model | DSP) · fusion.py (reliability gate)
               consensus · progression · severity
rag/           knowledge/ (28 docs) · ingest (→ ChromaDB) · advisor (cited, grounded)
twin/          engine · signals · writer — digital twin of the rig
storage/       store.py (interface) · postgres_store.py · schema_postgres.sql
api/           main (FastAPI + static mount) · service · report · watcher
website/       zero-build static site — 6 pages, own design system + canvas chart lib
benchmarks/    model · physics · xai · rag · website evaluations → results/ + charts/
deck/          A3 / BEST posters (HTML → PDF → PNG)
docs/          PROJECT_GUIDE · DoE_matrix · deployment_runbook · screenshots/ · paper/
tests/         unit battery + verify_phase0..8 gates
```

---

## Engineering rules

These are enforced, not aspirational — see [`CLAUDE.md`](CLAUDE.md):

1. **One config file is the single source of truth.** No magic numbers in code — rates,
   geometry, classes, thresholds, channel routing and paths all live in `config/config.yaml`.
2. **One source of truth for fault frequencies** (`physics/fault_frequencies.py`). Nothing
   else re-derives BPFO/BPFI/FTF/BSF.
3. **Validate across operating conditions, never a random split.**
4. **Loaders trust actual data, not headers.**
5. **Persistence goes through `storage/`** so the backend switches by config alone.
6. **ASCII-only console output** — Windows cp1252 will crash on Unicode arrows. (The OROS
   files themselves contain `0xB2`, which is why loaders open `latin-1, errors="replace"`.)
7. **Honest reporting.** If a verification step fails, say so with the output.

---

## Limitations

- **The learned fusion gate is not enabled.** `gate: analytic` ships. `GateNet` needs
  training on ZHT1 fault data — training it on CWRU would gate a ZHT1-transferred model
  with the wrong prior.
- **Physics-agreement is 0.545, not 1.0.** Ball faults are the systematic gap: the physics
  expert scores 0.000 F1 on them because ball-fault envelope modulation is weak. Fusion
  exists to cover this; it does not erase it.
- **CWRU is near-saturated.** The 4-class benchmark separates the top five models by less
  than one fold's σ. Treat the ranking as a tier list, not a leaderboard.
- **Stage-2 transfer is gated on lab data.** The ZHT1 fault set is smaller than CWRU, so
  the transferred model's operating envelope is narrower than the pretrain metrics suggest.
- **RAG retrieval latency is ~862 ms mean / ~1.9 s p95** — acceptable for an advisory
  panel, too slow for an inline hint.
- **This is a research and demonstration system**, not certified condition-monitoring
  equipment. It does not replace ISO-qualified analysis for safety decisions.

---

## Branches

| Branch | What it holds |
|---|---|
| `main` | Current product — twin engine, benchmarks suite, fusion, XAI corrections, UI |
| `vibecoder/performance` | A 47-step frontend performance audit; ~37 steps concluded "n/a" for a zero-build site, the rest (gzip transit, deferred scripts, non-blocking fonts, route prefetch) predate the current UI and are preserved for reference rather than merged |
| `hf-deploy` | Hugging Face Spaces deployment configuration |

---

## License

[MIT](LICENSE)
