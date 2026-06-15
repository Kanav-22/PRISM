# Running & testing PRISM_BEST (Phases 0-6)

Run everything from the repo root (`M:\PRISM_BEST`). The Groq advisor reads your key
from `.env` automatically; with no key it falls back to the offline template.

## 1. The all-in-one showcase (see EVERY layer on one recording)
```
python -m scripts.showcase data/cwru/IR007_0.mat     # CWRU inner-race: full closed loop
python -m scripts.showcase data/cwru/OR007@6_0.mat   # outer-race
python -m scripts.showcase data/cwru/B007_0.mat      # ball
python -m scripts.showcase                           # ZHT1 healthy sample (physics + advice)
python -m scripts.showcase data/cwru/IR007_0.mat --shap   # add Kernel-SHAP (slower)
```
Prints: PHYSICS (ground truth) -> MODEL (indicative) -> XAI (attribution / physics-
agreement / counterfactual) -> RAG ADVICE (Groq, cited). On a CWRU fault you should
see "MODEL AGREES WITH PHYSICS" with the matched BPFI/BPFO comb.

## 2. Interactive API (easiest clicky way) - Swagger UI
```
python -m api.main
```
Then open http://127.0.0.1:8000/docs and try:
- `GET /health`
- `POST /diagnose` -> "Try it out" -> upload an OROS .txt (e.g. the file in
  data/zht1_raw/normal/) -> Execute. Returns physics verdict + cited advice.
- `GET /diagnoses/latest`, `GET /diagnoses`
- live mode: `python -m api.watcher` in another terminal, then drop .txt files into
  data/zht1_incoming/ (or POST /upload) - the watcher processes them once.

## 3. Inspect each layer on its own
```
python -m physics.diagnose data/zht1_raw/normal/20260605_142731_2002rpm_Measurement6.txt 2002
python -m physics.fault_frequencies
python -m xai.physics_agreement data/cwru/OR007@6_0.mat
python -m rag.advisor                       # advisor (Groq if key set)
python -m model.benchmark --source cwru     # real all-3 architecture comparison
```

## 4. Objective pass/fail (acceptance gates + unit tests)
```
python -m tests.verify_phase0   # foundation
python -m tests.verify_phase1   # physics engine
python -m tests.verify_phase2   # data-collection system
python -m tests.verify_phase3   # ML scaffold (cross-condition)
python -m tests.verify_phase4   # XAI / physics-agreement
python -m tests.verify_phase5   # RAG advisor
python -m tests.verify_phase6   # API + integration
python -m unittest discover -s tests        # full unit suite (139 tests, offline)
```

## What is authoritative vs indicative
- PHYSICS (diagnose, fault frequencies, ISO, orbit) = GROUND TRUTH.
- The MODEL is CWRU-pretrained and NOT yet transferred to ZHT1, so on rig data its
  class is INDICATIVE only (it will, e.g., call the healthy sample a fault). This is
  expected until lab fault data enables Stage-2 transfer.
- The placeholder healthy recording has high overall vibration (ISO D) - replace it
  with a real lab healthy reading later.

## Notes
- Harmless stderr noise on some commands: chromadb's `absl`/`InitializeLog` lines and
  (now suppressed) a torch TransformerEncoder notice. They do not affect results.
- To switch the advisor between Groq and the offline template, set `rag.llm_backend`
  in config (`groq` or `template`); the key lives only in `.env`.
