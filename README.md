---
title: PRISM BEST
emoji: 📈
colorFrom: green
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
---

# PRISM_BEST

Physics-informed bearing & rotor health-monitoring system for the **ZHT1 rotor
test bench**. Three **co-equal experts** diagnose every recording -- physics, the
transformer model, and a DSP expert -- and a condition-aware gate weights them into
one fused verdict. When they disagree, the disagreement is **surfaced, never hidden**.

- Authoritative spec: [`docs/PROJECT_GUIDE.md`](docs/PROJECT_GUIDE.md)
- Always-on rules for every contributor/agent: [`CLAUDE.md`](CLAUDE.md)
- Single source of truth for all settings: [`config/config.yaml`](config/config.yaml)

## What this deploy is

A full-stack demo: open the site, sign in, pin your bearing geometry, upload an
OROS `.txt` recording, and get a **fused diagnosis** from three co-equal experts
(physics, the transformer model, and a DSP expert) weighted by a condition-aware
gate — with the envelope spectrum, ISO 20816 severity, a readable XAI "why", the
DSP expert's own call, and a cited RAG advisory. A runtime source switch flips the
live pipeline between the real NVGate rig and a digital twin.

The pipeline (all in-image, no downloads):

- **physics/** — fault-frequency math (one source of truth), FFT / Hilbert
  envelope, orbit, ISO 20816 zones, the diagnose orchestrator.
- **model/** — two-stage transformer (CWRU pretrain -> ZHT1 transfer), shipped as
  ~1.6 MB checkpoints in `model/saved/*.pt`. The model is **mandatory** in any deploy.
- **xai/** — frequency-band attribution, SHAP, counterfactual, and the
  model-vs-physics agreement check (disagreement surfaced, not hidden).
- **intelligence/** — three co-equal experts (`experts.py`) + the reliability-gated
  fusion (`fusion.py`) that weights physics, the model and DSP into a final verdict.
- **rag/** — knowledge base -> ChromaDB vector store (built at image-build time) ->
  grounded, cited advice that consumes the live diagnosis numbers.
- **website/** — zero-build static site (own design system + canvas chart lib, no
  npm/bundler), served at `/` and `/app`, wired to the live API.

## Run locally

```powershell
pip install -r requirements.txt
python -m api.main        # -> http://127.0.0.1:8000  (site at /, API docs at /docs)
```

## Configuration (host secrets, never committed)

Set these as environment variables (locally in a git-ignored `.env`; on a host as
secrets). See [`.env.example`](.env.example):

| Var | Purpose |
|---|---|
| `PRISM_STORAGE_BACKEND` | `postgres` to use the hosted DB; unset = local SQLite |
| `SUPABASE_DB_URL` | Supabase **Session pooler** URI (IPv4), not the direct `db.<ref>` host |
| `PRISM_AUTH_SECRET` | stable 64-hex secret that signs login tokens |
| `GROQ_API_KEY` | optional; advisor falls back to a deterministic template without it |

## Deploy

This repo ships a `Dockerfile` (CPU-only torch, RAG store built at image time) and
is configured for **Hugging Face Spaces (Docker SDK, port 7860)**. Full steps in
[`docs/deployment_runbook.md`](docs/deployment_runbook.md).

## Verify

```powershell
python -m tests.verify_phase7          # gate: site served, diagnose contract, persistence
python -m pytest                       # full unit battery
```
