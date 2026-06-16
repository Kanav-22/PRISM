# CLAUDE.md — PRISM_BEST governance

This file governs **every agent and every phase** of PRISM_BEST. Read it before doing
anything. The authoritative spec is [`docs/PROJECT_GUIDE.md`](docs/PROJECT_GUIDE.md);
this file is the distilled, always-on rule set.

PRISM_BEST is a physics-informed bearing & rotor health-monitoring system for the ZHT1
rotor test bench. **Three CO-EQUAL experts diagnose every recording — physics, the
transformer model, and a DSP expert — and a condition-aware gate weights them into one
fused verdict (Phase 8).** Disagreement between experts is always **surfaced, not hidden**
(`fusion.dissent`).

> **Governance change (2026-06-17).** Physics is no longer an automatic veto; it is one
> weighted expert of three. The earlier rule ("physics is primary; the model confirms;
> when they disagree physics wins") is **superseded** by reliability-gated fusion. Physics
> remains a first-class, INDEPENDENTLY-derived expert (it is never trained against the
> model, and it stays the single source of truth for fault-frequency math) — it simply no
> longer overrides the others by fiat. The half that still holds without exception:
> **disagreement is surfaced, never hidden.**

---

## 9. Cross-cutting rules (verbatim from the Project Guide)

- **One config file is the single source of truth.** No magic numbers in code — rates, geometry,
  classes, thresholds, channel routing, paths all live in `config/config.yaml`.
- **One source of truth for fault frequencies** (`physics/fault_frequencies.py`); everything else
  imports it.
- **Physics is an independent, co-equal expert** (Phase 8). It is derived from geometry +
  signal physics alone (never trained against the model) and remains the single source of
  fault-frequency truth, but it is now WEIGHTED alongside the model and DSP experts by the
  fusion gate, not an automatic veto. Disagreements are always surfaced (`fusion.dissent`).
- **Validate across operating conditions, never a random split.**
- **ASCII-only console output** (Windows cp1252 safe).
- **Loaders trust actual data, not headers.**
- **Build in phase order; the website is last.**
- **Nothing about the model is assumed** — architecture, window size, input representation, and
  sampling are decided by benchmark, then frozen in config.

---

## Operational rules for agents (how the above is enforced)

1. **Config access.** Never hardcode a rate, geometry value, class list, threshold, path, or
   channel name. Read it from config via `from config import load_config; cfg = load_config()`.
   If a value you need is not in `config/config.yaml`, add it there first, then read it.

2. **Phase gating is strict.** Build only the phase you were authorized for. Stop at the phase
   boundary, summarize, and wait for explicit human go-ahead before the next phase. Do not
   "get a head start" on a later phase.

3. **Loaders trust the file, not the header.** For OROS `.txt`: read the sampling frequency from
   the header (a real DAQ setting), but **count actual data rows** for sample count and duration.
   The header's `Number_of_points` pre-writes an *expected* count and is routinely wrong
   (observed: header claimed 11,643,136; file held 974,848).

4. **ASCII-only console output.** Use `->`, `x`, `deg`, `^2` — never Unicode arrows, the multiply
   sign, the degree sign, or the squared char. Windows cp1252 will crash on them. (The OROS files
   themselves contain `0xB2`/squared in the unit line — that is why loaders open with
   `encoding="latin-1", errors="replace"`.)

5. **Run from the repo root** so package imports resolve (`python -m ingestion.oros_loader ...`,
   `python -m tests.verify_phase0`). Every Python package directory has an `__init__.py`.

6. **Persistence goes through `storage/`.** Never open SQLite (or any DB) directly from feature
   code. Use the `Store` interface so the backend can switch (SQLite local -> Postgres hosted)
   by config alone.

7. **One source of truth for physics.** All fault-frequency math lives in
   `physics/fault_frequencies.py` (Phase 1). Nothing else re-derives BPFO/BPFI/FTF/BSF/BDF.

8. **Honest reporting.** If a verification step fails, say so with the output. Do not claim a
   thing works until it has been run and observed.

---

## Repo map (section 6 of the guide)

```
config/        config.yaml = SINGLE SOURCE OF TRUTH; load_config() helper
data/          cwru/ (48 kHz pretraining) | zht1_raw/ (OROS .txt) | zht1_processed/ | manifest.csv
ingestion/     oros_loader, cwru_loader, resample, windowing
physics/       fault_frequencies, spectrum, orbit, iso_levels, diagnose   (Phase 1)
model/         datamodule, architectures/, pretrain_cwru, transfer_zht1, heads, benchmark  (Phase 3)
xai/           shap_analysis, counterfactual, physics_agreement           (Phase 4)
rag/           knowledge/, ingest, advisor                                (Phase 5)
intelligence/  consensus, progression, severity                          (Phase 6)
storage/       store.py = persistence interface (SQLite now, Postgres later)
api/           main (FastAPI), watcher                                    (Phase 6)
app/           console/ = React+Vite SPA (THE product, served at /) | landing.html +
               static/landing/ = marketing page | _legacy/ = archived v1 vanilla SPA  (Phase 7)
docs/          PROJECT_GUIDE.md, DoE_matrix.md, V1_postmortem.md
tests/
```

## Phase status

- **Phase 0 — Foundation: COMPLETE.** Scaffold, config, ingestion loaders, resample, windowing,
  storage interface. Verified: healthy recording loads with correct channel count, fs, duration.
  (`python -m tests.verify_phase0`)
- **Phase 1 — Physics engine: COMPLETE.** `fault_frequencies` (single source of truth),
  `spectrum` (FFT/Hilbert envelope/peaks/1X), `orbit`, `iso_levels` (ISO 20816, band-limited),
  `diagnose` (orchestrator). Verified on the healthy sample: 1X ~ RPM/60, no bearing fault
  confirmed, bearing verdict healthy, clean envelope. (`python -m tests.verify_phase1`)
  NOTE: the data/zht1_raw recording is a PLACEHOLDER sample with high overall vibration
  (strong 4X shaft harmonic -> ISO zone D); replace with the real lab healthy reading and
  re-run to confirm a clean overall state.
- **Phase 2 — Data-collection system: COMPLETE (design; run in lab later).**
  `docs/DoE_matrix.md` (balanced 4 health x 2-3 speeds x 2 loads x 3 replicates, enabling
  leave-one-speed/load-out), `ingestion/manifest.py` (register recordings -> SQLite source of
  truth + CSV mirror, trusting actual rows), `docs/labelling_procedure.md` (authoritative
  by-hand FFT-vs-formula labelling; diagnose assists, human signs off). Verified:
  `python -m tests.verify_phase2`. Speeds/loads/bearing-serial are open items to confirm
  with the mentor (do not block the design).
- **Phase 3 — ML: SCAFFOLD COMPLETE (Stage 1 runs; Stage 2 gated on lab fault data).**
  `model/datamodule.py` (windowing + CROSS-CONDITION leave-one-group-out split, no
  window leakage), `architectures/` (base contract + cnn1d/tcn/transformer candidates,
  all benchmarked), `heads.py` (class+health+anomaly), `engine.py` (train/eval, honest
  metrics), `pretrain_cwru.py` (Stage 1), `transfer_zht1.py` (Stage 2, GATED),
  `benchmark.py` (picks the architecture; nothing assumed). 48 kHz CWRU fetched via
  `data/download_cwru.py`. Verified `python -m tests.verify_phase3`; a real CWRU
  leave-one-load-out pretrain reached ~0.76 held-out acc (5 epochs, honest). Stage-2
  transfer + the final architecture freeze wait for ZHT1 fault data. Full all-3
  CWRU benchmark: transformer 0.945 / cnn1d 0.943 / tcn 0.939 mean macro-F1.
- **Phase 4 — XAI: COMPLETE.** `xai/attribution.py` (frequency-band occlusion: which
  frequencies drove the model), `shap_analysis.py` (Kernel SHAP over frequency bands),
  `counterfactual.py` (minimal change to flip to healthy), `physics_agreement.py`
  (HEADLINE: model label vs independent envelope-spectrum physics from geometry ->
  explicit AGREE / surfaced-disagreement; physics wins). Verified
  `python -m tests.verify_phase4` on the transformer: clean AGREE on IR007 (BPFI comb)
  and OR007 (BPFO comb); honest DISAGREEMENT surfaced on weak ball-fault envelope.
  XAI/occlusion/SHAP/counterfactual all agree the model keys on the 2.5-5 kHz
  impact-excited resonance band (physically correct). 121 unit tests pass.
- **Phase 5 — RAG advisor: COMPLETE (offline; hosted-LLM ready).** `rag/ingest.py`
  (chunk knowledge -> ChromaDB vector store, built-in MiniLM/ONNX embeddings),
  `rag/advisor.py` (consumes LIVE diagnosis numbers -> retrieve -> cited, grounded,
  machine-specific advice; pluggable generator: template default, groq/anthropic/ollama
  via config + env key). Knowledge bootstrapped from V1 docs in `rag/knowledge/`.
  Verified `python -m tests.verify_phase5`: 85 chunks indexed, advice cites sources,
  and a LIVE physics.diagnose result feeds straight into the advisor. 127 unit tests pass.
- **Phase 6 — API & integration: COMPLETE.** `intelligence/` (consensus/progression/
  severity + PrismIntelligence orchestrator, carried from V1, config-driven),
  `api/service.py` (`process_recording`: physics.diagnose -> advisor -> storage, +
  optional INDICATIVE model/intelligence pass), `api/main.py` (FastAPI: /health,
  /diagnose, /upload, /diagnoses[/latest], WebSocket /ws), `api/watcher.py` (live
  folder watcher = SOLE processor; upload only saves -> V1 race fix #12). Storage made
  thread-safe (check_same_thread=False + lock) for the web worker threads. Verified
  `python -m tests.verify_phase6`; 139 unit tests pass; gates verify_phase0..6 all PASS.
- **Phase 7 — Web app: COMPLETE (React console is the product; Phase E cutover done).**
  The current UI is a **React 18 + TypeScript + Vite** single-page app in
  `app/console/` (the "console"), three themes (night default / blueprint / clinical),
  Plotly for charts. `api/report.py` (`build_web_report`: physics -> downsampled
  spectrum/envelope+fault-lines/orbit chart arrays + operator summary + cited advice;
  `build_explain`: model-vs-physics + XAI), `api/main.py` serves the Vite build and
  the API (`/api/diagnose`, `/api/explain`, `/api/bench`, `/diagnoses[/{id}/report]`,
  WS `/ws`). Pages: Dashboard (live BenchSchematic SVG of the rig + Trend + feed),
  Analyze (upload -> ReportView -> ExplainCard), History (table -> drill-down via the
  stored report). Shared seam: `app/console/src/components/report/ReportView.tsx`.
  **Node/npm is required to BUILD the console** (the old "no Node" constraint is lifted
  for the frontend only; the Python backend is unchanged). Commands:
  `npm --prefix app/console install` then `npm --prefix app/console run build`
  (outputs `app/console/dist/`); dev: `npm --prefix app/console run dev` (proxies the
  :8000 API). FastAPI serves `app/console/dist` at `/` and `/console`.
  - **Cutover (Phase E, 2026-06-13):** `config api.serve_console_at_root: true` makes
    the console THE product at `/`. The legacy vanilla SPA (`index.html` +
    `static/{css,js,mock}`) is ARCHIVED to `app/_legacy/` and no longer served. The
    landing page (`app/landing.html` + `app/static/landing/*`, served via `/static` and
    `/landing`) is UNTOUCHED. `tests/verify_phase7.py` was rewritten for the cutover:
    asserts the build exists (clear "run npm build" failure), `/` carries
    `data-app="prism-console"`, hashed `/assets/*` load, the `/api/diagnose` contract +
    persistence (`/diagnoses/{id}/report`), `/api/bench` shape, and `/api/explain`.
  - **Revamp history:** A (report_json persistence, unified WS broadcast, /api/bench),
    B (Vite/React scaffold), C (all pages live), D (polish: Plotly code-split via
    `PlotLazy.tsx` + `plotTheme.ts` -> entry bundle 1.3 MB -> 0.2 MB; entrance
    animations; reduced-motion guards; WS retry-countdown LED; responsive schematic),
    E (cutover). v1's 7a/7b/7c features (dual-view, explainability, live Monitor) all
    carried into the console.
  - **Hosted DB CONNECTED (2026-06-13):** `storage/postgres_store.py` (Supabase, behind
    the same Store seam) is live against project `zfqlzrcakoimivvbjwbd` (region
    ap-southeast-1, Session pooler `aws-1-ap-southeast-1.pooler.supabase.com:5432`).
    Activation seam: `get_store` honors `PRISM_STORAGE_BACKEND` env (set in `.env`) over
    `config.storage.backend` (kept `sqlite` so offline/lab/tests stay zero-config). The
    connection URI lives ONLY in `.env` (git-ignored). `/health` reports `storage_backend`.
    Verified end-to-end: live `/api/diagnose` persists to Supabase and reads back via
    `/diagnoses`. NOTE: connect via the SESSION POOLER (IPv4), NOT the direct
    `db.<ref>.supabase.co` host (IPv6-only; will not resolve on an IPv4 network).
  - Verified: 187 unit tests; gates `verify_phase0..7` all PASS; 27/27 CDP browser
    checks (`.tmp_qa/console_phasec_check.py`), desktop + mobile, zero console errors.
  - **FRONTEND RE-PLATFORM (2026-06-15): the React console is SUPERSEDED.** The product is
    now the zero-build static site in `website/` (own design system + canvas chart lib, no
    npm/bundler), served at `/` and `/app`. It is wired to the LIVE API via `website/js/lib/`
    (`api.js`/`ws.js`/`adapt.js`). Pages: landing (model-first "the model calls it, physics
    proves it"), Dashboard (live bench schematic + trend + WS feed), Workbench (live analyze:
    model headline + readable XAI + conditional severity + physics grid), History (table ->
    drill-down on the stored report). Backend report extended with
    `charts.{spectrogram,sk,cepstrum,attribution}` + `severity_detail` (api/report.py).
    **W5 cutover:** `api/main.py` mounts `website/` at `/` LAST (API routes match first);
    config `api.serve_website_at_root: true` (reversible). React console (app/console) ARCHIVED
    -- source kept, no longer served. `tests/verify_phase7.py` rewritten for the static site.
    The model is MANDATORY in any deploy; host decided at deploy time (see memory deployment-plan).
  Run: `python -m api.main` -> http://127.0.0.1:8000 (the static site is at `/`, API docs at `/docs`).

- **Phase 8 — Expert fusion: COMPLETE (analytic gate shipping; learned gate scaffolded).**
  Three CO-EQUAL experts each emit a per-class score vector over `fusion.classes`:
  `intelligence/experts.py` — `PhysicsExpert` (reuses `physics/diagnose.envelope_evidence`,
  no second copy of the physics), `ModelExpert` (served transformer's mean softmax over the
  windows + anomaly/entropy as reliability signals), `DspExpert` (kurtogram-band envelope
  comb energy gated by spectral-kurtosis impulsiveness + cepstral rahmonics + time-domain
  crest/kurtosis — independent of the physics confirmation logic). All run on in-memory
  arrays (`ExpertInput`), so they score ZHT1 and CWRU alike. `intelligence/fusion.py` —
  `reliability_features` (speed/shaft_conf/model_anomaly/model_entropy/sk_peak/iso_zone),
  `analytic_gate` (deterministic cold-start; base trust scaled by each expert's reliability),
  `GateNet` (tiny learned gate) + `fuse` (weighted combine -> `{verdict, confidence, weights,
  experts, dissent, method}`). Physics is co-equal (NO veto); `dissent` always surfaced.
  `model/train_gate.py` — stacked meta-learner, CROSS-CONDITION leave-one-group-out eval.
  Backend: `api/report.py:assemble_web_report` adds `report["fusion"]` (one seam -> /ws +
  history). Frontend: Workbench `#wb-fusion` panel (`website/js/workbench.js:renderFusion`,
  `website/styles/workbench.css`, `adapt.js` passthrough). Config: `config.yaml fusion:`
  block (`gate: analytic` is the shipping default). Tests: `tests/test_experts.py`,
  `tests/test_fusion.py` (17 pass). CAVEAT: the served model is ZHT1-transferred, so the
  learned gate must be trained on ZHT1 fault data (not CWRU) before `gate: learned` is
  switched on — the analytic gate is the default until then.

## Environment

- Windows 11, PowerShell. Python 3.12. Key libs: numpy, scipy, pandas, pyyaml (+ torch, chromadb,
  fastapi etc. in later phases). See `requirements.txt`.
