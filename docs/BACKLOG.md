# PRISM_BEST - backlog / deferred items

Things deliberately postponed. Not in scope now; revisit when noted. Do NOT
implement these without explicit go-ahead (phase discipline still applies).

---

## 1. Signal-filtering stage in the pipeline  (MENTOR REQUEST - bookmarked)

**Ask (mentor):** integrate several signal filters into the pipeline, e.g. a
low-pass filter (LPF) to remove high-frequency noise, and likely others
(high-pass to drop DC/drift, notch for line/known interference, band-pass).

**Status:** DEFERRED - "we will think on this at a later stage." Captured here so
it is not lost.

**Where it would live:** a new, config-driven preprocessing step in `ingestion/`
(e.g. `ingestion/filters.py`), applied after `oros_loader` / `resample` and before
`windowing` (model path) and before/within the physics path. All cutoffs, orders,
and which filters are enabled must come from `config/config.yaml` (single source of
truth) - no hardcoded cutoffs.

**IMPORTANT design caveat to remember (so we do not break what works):**
- A naive LPF that "removes high-frequency noise" can also remove the **impact-
  excited structural resonance band (~2.5-5 kHz on CWRU)** that BOTH the envelope
  bearing-fault analysis (`physics/spectrum.envelope_spectrum`, band 1-10 kHz) AND
  the model rely on (Phase 4 XAI showed the model keys on exactly that band).
  An aggressive LPF cutoff below the resonance would destroy bearing-fault
  detectability. Any LPF cutoff must sit ABOVE the resonance/envelope band.
- Anti-aliasing is already handled inside `resample.py` (polyphase). The mentor's
  filtering is a separate, intentional conditioning step, not anti-aliasing.
- Filtering changes the model's input representation, which is a Phase-3 BENCHMARK
  decision ("nothing about the model is assumed"). So filter on/off and cutoffs
  should be treated as benchmarked hyperparameters, then frozen in config - not
  silently bolted on.
- Channel-specific: LPF makes sense for `vel`/ISO and shaft/orbit (`dis`) work;
  the `acc` path needs its HF content preserved for envelope + model.

**Suggested shape when we do it:** `apply_filters(signal, fs, cfg, channel_role)`
reading a `preprocessing.filters` config block like:
```
preprocessing:
  filters:
    acc:  [{type: highpass, cutoff_hz: 5}]                  # drop drift, keep HF
    vel:  [{type: bandpass, band_hz: [10, 1000]}]           # ISO band
    dis:  [{type: lowpass,  cutoff_hz: 500}]                 # orbit/shaft only
```
plus a benchmark comparing filtered vs unfiltered model input.

---

## Other deferred items (tracked elsewhere; listed for one-stop visibility)
- Final **model architecture freeze** (transformer leads on CWRU) - decide on real
  ZHT1 cross-condition data, then set `config.model.architecture`. (Phase 3)
- Real **bearing geometry** replaces the ESTIMATE in `config.bearing`. (guide sec 10)
- Real **lab healthy reading** replaces the placeholder in `data/zht1_raw/`. (Phase 1 note)
- 48 kHz CWRU **IR021** files were flaky to download once (later succeeded); re-check if re-fetching.
- Confirm **OROS sampling rate** (51.2 kHz) and **speeds/loads** for the DoE. (Phase 2)
