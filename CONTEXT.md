# PRISM_BEST — project context & handoff

> Single-file context for continuing PRISM_BEST in a fresh chat. Read this +
> `CLAUDE.md` + `docs/PROJECT_GUIDE.md` and you have the whole picture.
> Last updated: 2026-06-09 — cleaned/rewritten. Previous 25600 Hz "defect 1" batch
> was DISCARDED (data deleted); a fresh 51.2 kHz campaign is incoming (see §6).

---

## 0. Kickoff prompt for the new chat (paste this)

> I'm continuing **PRISM_BEST** (repo `M:\PRISM_BEST`). Read `CONTEXT.md`, `CLAUDE.md`,
> and `docs/PROJECT_GUIDE.md` first.
>
> **Where we are:** All 8 phases (0-7) are built and verified. The transformer won the
> CWRU benchmark (0.945 macro-F1) but **Stage-2 ZHT1 transfer is still GATED** — waiting
> on real, physics-labelled lab fault data + a healthy baseline. The frontend is the
> "Blueprint" engineering-drafting theme.
>
> **What's incoming:** a fresh lab data folder with six subfolders — defect 1 and normal,
> each at no-load / one-load / two-load, 51.2 kS/s, 300-3000 rpm sweep (see §6).
> When it lands: register via the manifest, label per `docs/labelling_procedure.md`
> (physics signs off, not the folder name), then — once labels + healthy baseline exist —
> run Stage-2 transfer and freeze the architecture in config.
>
> Also pending (do NOT start without go-ahead): the three-persona **agent council** (§9).

---

## 1. What PRISM_BEST is

A **physics-informed bearing & rotor health-monitoring system** for the **ZHT1 rotor
test bench** (V1 was `M:\PRISM`). Core rule: **physics is ground truth; the ML model
only confirms.** When they disagree, physics wins and the disagreement is **surfaced,
not hidden**. Two delivery modes on one engine: post-run diagnosis (upload a recording ->
report) and live monitoring (watch a folder). Dual-view UI: **Operator** (plain state +
action) and **Expert** (spectra, matched frequencies). Rig scope: bearings + shaft +
rotor disc (no gearbox), built extensible.

**Governing docs:** `docs/PROJECT_GUIDE.md` (authoritative spec), `CLAUDE.md` (always-on
rules), `config/config.yaml` (THE single source of truth — no magic numbers anywhere else).

---

## 2. Phase status — ALL COMPLETE (0-7)

- **P0 Foundation** — repo scaffold, `config/` loader, ingestion (`oros_loader` trusts
  ACTUAL data rows not the header, `cwru_loader`, `resample`, `windowing`), `storage/`
  SQLite interface. `python -m tests.verify_phase0`.
- **P1 Physics engine** — `physics/fault_frequencies.py` (SINGLE SOURCE: BPFO/BPFI/FTF/
  BSF/BDF + harmonics + sidebands), `spectrum.py` (FFT, Hilbert envelope, peaks, 1X),
  `orbit.py`, `iso_levels.py` (ISO 20816, band-limited), `diagnose.py` (orchestrator).
  `verify_phase1`.
- **P2 Data-collection (design)** — `docs/DoE_matrix.md` (balanced, cross-condition),
  `ingestion/manifest.py` (register recordings -> SQLite + CSV mirror, trusts actual rows),
  `docs/labelling_procedure.md` (by-hand FFT-vs-formula labelling; diagnose assists, human
  signs off). `verify_phase2`.
- **P3 ML** — `model/datamodule.py` (CROSS-CONDITION leave-one-group-out split, no window
  leakage), `architectures/{cnn1d,tcn,transformer}` + base contract, `heads.py`
  (class+health+anomaly), `engine.py`, `pretrain_cwru.py` (Stage 1), `transfer_zht1.py`
  (Stage 2, GATED on lab data), `benchmark.py`. CWRU leave-one-load-out benchmark:
  **transformer 0.945 / cnn1d 0.943 / tcn 0.939** macro-F1; saved
  `model/saved/pretrain_best.pt` (transformer, 0.906 held-out). 48 kHz CWRU via
  `data/download_cwru.py`. `verify_phase3`.
- **P4 XAI** — `xai/attribution.py` (freq-band occlusion), `shap_analysis.py`,
  `counterfactual.py`, `physics_agreement.py` (HEADLINE: model label vs independent
  geometry-derived envelope physics -> AGREE / surfaced DISAGREEMENT). Clean AGREE on
  CWRU IR007/OR007. `verify_phase4`.
- **P5 RAG advisor** — `rag/ingest.py` (ChromaDB + built-in MiniLM/ONNX embeddings),
  `rag/advisor.py` (live diagnosis -> retrieve -> cited grounded advice; pluggable
  generator: **groq** live with offline `template` fallback). Knowledge in `rag/knowledge/`.
  `verify_phase5`.
- **P6 API & integration** — `intelligence/` (consensus/progression/severity +
  `PrismIntelligence`), `api/service.py` (`process_recording`), `api/main.py` (FastAPI),
  `api/watcher.py` (sole processor of the watched folder; upload only saves = V1 race fix).
  Storage thread-safe. `verify_phase6`.
- **P7 Web app** — bespoke vanilla SPA served by FastAPI (no Node) + Plotly (CDN).
  Tri-view **Operator / Expert / Monitor**. `verify_phase7`.
  - 7a: upload/diagnose + spectrum/envelope/orbit charts + RAG advice + dual-view.
  - 7b: Explainability card (`/api/explain` -> physics-agreement + attribution +
    counterfactual; `app/static/js/explain.js`).
  - 7c: live Monitor (`monitor.js`: websocket `/ws` live tile+feed, `/diagnoses` history
    + Plotly health trend) + `storage/postgres_store.py` (Supabase backend, behind the seam).
  - 7d: **"Blueprint" engineering-drafting theme** is the default; original "Clinical" look
    kept as a one-click footer fallback (`theme.js`, persisted to localStorage). The
    pre-redesign SPA is preserved verbatim in `_frontend_v1_backup/`.

**Verified:** 139 unit tests pass; `verify_phase0..7` all PASS.

---

## 3. Repo map

```
config/        config.yaml (SINGLE SOURCE OF TRUTH) + __init__.py (load_config, .env loader)
data/          cwru/ (48kHz .mat) | zht1_raw/ (OROS .txt; currently a PLACEHOLDER healthy sample)
               | zht1_processed/ | zht1_incoming/ (watcher folder) | manifest.csv | prism.db
ingestion/     oros_loader, cwru_loader, resample, windowing, manifest
physics/       fault_frequencies (single source), spectrum, orbit, iso_levels, diagnose
model/         datamodule, architectures/{base,cnn1d,tcn,transformer}, heads, engine,
               pretrain_cwru, transfer_zht1, benchmark, saved/pretrain_best.pt
xai/           attribution, shap_analysis, counterfactual, physics_agreement
rag/           knowledge/, ingest, advisor, chroma_db/
intelligence/  consensus, progression, severity, orchestrator
storage/       store.py (Store ABC + SQLiteStore + get_store), postgres_store.py (Supabase),
               schema_postgres.sql
api/           main.py (FastAPI), service.py, report.py (build_web_report/build_explain), watcher.py
app/           index.html + static/{css,js,mock}   <- the website (Blueprint theme)
_frontend_v1_backup/   the pre-redesign "clinical" SPA, kept verbatim as a fallback
docs/          PROJECT_GUIDE.md, DoE_matrix.md, labelling_procedure.md, V1_postmortem.md,
               BACKLOG.md, RUNNING.md
tests/         verify_phase0..7 (gates) + test_*.py (139 unit tests)
scripts/       demo_fault_injection.py, showcase.py (+ reusable defect-analysis scripts)
.env           secrets (GIT-IGNORED): GROQ_API_KEY (set, live), SUPABASE_DB_URL (placeholder)
```

---

## 4. Key decisions & non-obvious facts (do not relitigate without reason)

- **Sampling:** `source_fs` = **51200 Hz** and `model_fs` = **51200 Hz** — the whole ZHT1
  campaign now exports at 51.2 kS/s, so ZHT1 needs **no resampling**. The loader still
  trusts each file's own `Sampling_frequency`, so any legacy 25600 Hz file would still be
  upsampled correctly. (CWRU is 48 kHz -> resamples x16/15 for pretraining.)
- **OROS loader trusts ACTUAL data rows**, never the header `Number_of_points` (V1 observed
  header 11.6M vs actual 974,848). latin-1 encoding; ASCII-only console output everywhere.
- **Bearing geometry is CONFIRMED** (`config.bearing`, `estimated: false`, dated 2026-06-14).
  The ZHT1 bearing is an **SKF 6203** (Nb=8 Bd=6.747 mm Pd=28.5 mm theta=0 deg, gamma=0.2367);
  see `docs/geometry_confirmation.md`. (History: the 2026-06-09 estimate was a generic SKF
  6204/6205 placeholder; SKF 6203 was confirmed 2026-06-14 and is now the single source of
  truth in config.) CWRU geometry (`config.cwru.bearing`, SKF 6205: Nb=9 Bd=7.94 Pd=39.04) is
  KNOWN and reproduces CWRU's published multipliers exactly.
- **The model is CWRU-pretrained and NOT yet transferred to ZHT1.** On ZHT1 its class is
  **INDICATIVE only** (expected domain gap; the UI labels this honestly). Physics is
  authoritative. Stage-2 transfer + the architecture freeze (`config.model.architecture`
  is still `tbd`) wait for real, labelled ZHT1 fault data + a healthy baseline.
- **Cross-condition validation only** (leave-one-speed/load-out), never random splits.
- **Channel routing:** acc -> model, vel -> ISO, dis1/dis2 -> orbit, sync -> ignore.
- **Build was phase-gated**; multi-agent used for parallel-independent work, inline for
  coherence-critical work (config, contracts, integration). Contract-first.
- **Environment:** Windows 11, PowerShell, Python 3.12; torch 2.6 + CUDA, chromadb, groq,
  shap, sklearn, fastapi/uvicorn/watchdog/httpx, psycopg 3.3.4 all installed.

---

## 5. How to run & verify

```
python -m api.main                 # web app -> http://127.0.0.1:8000  (Swagger at /docs)
python -m scripts.showcase data/cwru/IR007_0.mat   # full pipeline on a CWRU fault
python -m scripts.showcase                          # ZHT1 healthy (placeholder) sample
python -m tests.verify_phase0   ...  python -m tests.verify_phase7    # acceptance gates
python -m unittest discover -s tests                # 139 unit tests (offline)
```
Advisor uses Groq (key in `.env`); falls back to an offline template if absent.
`docs/RUNNING.md` has the full command list.

---

## 6. Incoming lab data — the fresh 51.2 kHz campaign (what to expect & do)

A fresh folder is coming (replaces the discarded 25600 Hz batch). Expected shape:

- **Six subfolders:** `defect 1 (no load)`, `defect 1 (one load)`, `defect 1 (two load)`,
  `normal (no load)`, `normal (one load)`, `normal (two load)`.
- **51.2 kS/s** (51200 Hz) for **all** cases; **300-3000 rpm** sweep (matched speeds across
  normal and defect for honest comparison + cross-condition validation).
- **OROS `.txt` TIME SERIES** exports (frequency exports not needed — lossy, can't envelope).
  Channels acc/vel/dis1/dis2 as routed in config.
- **Bearing:** estimated SKF **6204 or 6205** (user, 2026-06-09), exact part to be confirmed
  in a couple of days — that confirmation is the key unlock for any bearing-fault math.

**When it lands:**
1. Drop it under `data/zht1_raw/` (its own session subfolder). It can REPLACE the current
   `normal/` placeholder once a real healthy reading exists.
2. Register every recording via `ingestion/manifest.py` (-> SQLite source of truth + CSV).
3. Label by hand per `docs/labelling_procedure.md` — **physics signs off, not the folder
   name** (the folder says "defect 1"; the verdict is whatever the FFT-vs-formula evidence
   says, with the real geometry once confirmed).
4. Once physics-confirmed labels + the healthy baseline exist: run Stage-2 transfer
   (`model/transfer_zht1.py`) and **freeze** `config.model.architecture` (currently `tbd`).

**Lesson carried from the discarded batch (methodology only, data gone):** a folder labelled
"defective" is not a verdict. Decide the label from the physics — a spectrum dominated by a
COMPLETE integer shaft-harmonic comb (1x,2x,4x...) is a shaft/structural condition
(misalignment/looseness), NOT a single rolling-element bearing fault (whose orders are
non-integer). Real geometry is what separates a cage/FTF line from an oil-whirl hump.

---

## 7. API contract (target this for any frontend change)

FastAPI (`api/main.py`), same-origin (serves the React console + API). Endpoints:
- `GET  /`               -> serves the React console (`app/console/dist`, Phase E
  cutover); `/assets/*` = console bundles, `/console` = same shell, `/static/landing/*`
  = landing assets, `/landing` = marketing page. Legacy SPA archived to `app/_legacy/`.
- `GET  /health`         -> `{status, model_pretrained, advisor_backend, classes}`.
- `GET  /config`         -> `{source_fs, model_fs, classes, routing, bearing_estimated}`.
- `POST /api/diagnose`   (multipart `file`, optional `?manual_rpm=`) -> web report:
  `{file, verdict, severity, health_index, shaft{...}, geometry, iso{...}, summary,
  findings[], operator{...}, matched[...], fault_families{}, charts{spectrum, envelope
  (+fault_lines), orbit|null}, advice{text,citations[],backend}}`
- `POST /api/explain`    (multipart `file`) -> `{available, predicted, confidence, probs,
  physics_family, agree, physics_energy, overlay[], model_top_freqs[], counterfactual{...}, note}`
- `POST /upload`         -> live mode: ONLY saves the file to the watched folder (the watcher
  is the sole processor — V1 race fix). Does not process synchronously.
- `GET  /diagnoses` , `GET /diagnoses/latest` -> history rows from storage.
- `WS   /ws`             -> on connect sends `{event:'latest', report}`; broadcasts
  `{event:'diagnosis', report}` when new diagnoses are processed.

---

## 8. Supabase / hosting (decision deferred; code ready)

`storage/postgres_store.py` (`PostgresStore`) mirrors `SQLiteStore` behind the same `Store`
interface; `get_store()` returns it when `config.storage.backend == 'postgres'` and reads
the connection string from **`SUPABASE_DB_URL`** in `.env`. Schema in
`storage/schema_postgres.sql` (also created idempotently on connect). `psycopg[binary]`
installed. **Local stays on SQLite (`data/prism.db`); switching to Supabase is config + a
connection string.**

The user created a new Supabase project named `PRISM_BEST`. To wire (when going hosted):
ensure it's active -> apply the schema -> put the URI into `.env` as `SUPABASE_DB_URL=...`
-> set `config.storage.backend: postgres` -> round-trip test via `get_store()`.

**Do we even need a DB?** The DAQ produces raw recordings (filesystem, never a relational DB).
A DB stores structured diagnosis HISTORY / trends. So: **local/lab -> SQLite is enough**;
**hosted live-demo-only -> no DB**; **hosted with persistent history/trends/multi-user ->
yes, Supabase** (PaaS filesystems are ephemeral and wipe a SQLite file on redeploy). Scope
decision for the user.

---

## 9. Pending / not started (do NOT begin without go-ahead)

- **Stage-2 ZHT1 transfer + architecture freeze** — GATED on the incoming labelled fault
  data + healthy baseline (§6).
- **Confirm real bearing part/serial** (6204 vs 6205) -> plug exact geometry into
  `config.bearing`, flip `estimated: false`.
- **Agent council** — a three-persona council (industry veteran / AI+SWE engineer / tech
  enthusiast) to debate the project's value, implementation, and voids, reaching a concrete
  agreed position: (a) what's genuinely strong, (b) top 2-3 real risks/gaps, (c) one concrete
  next-step recommendation. Run via Workflow or sequential Agents, each persona briefed with
  this file. (Was charted last session; never run.)
- **Mentor request — signal-filter stage** (LPF for HF noise + HPF/notch/bandpass) in
  `ingestion/`. CAVEAT: any LPF cutoff must stay ABOVE the ~2.5-5 kHz impact-resonance band
  or it destroys bearing-fault detectability (envelope + model both rely on that band).
- **Deploy target** when going live: Vercel (frontend) + Render (API), with the Supabase
  decision in §8. (Tracked in `docs/BACKLOG.md`.)

---

## 10. Rules to keep (from CLAUDE.md)

One config file is the single source of truth (no magic numbers). One source of truth for
fault frequencies (`physics/fault_frequencies.py`). Physics is ground truth; disagreements
surfaced. Validate across operating conditions, never random. ASCII-only console output.
Loaders trust actual data, not headers. Build in phase order; website is last. Nothing about
the model is assumed — decided by benchmark, frozen in config. Phase-gating: build only the
authorized phase, stop at the boundary, wait for go-ahead.
