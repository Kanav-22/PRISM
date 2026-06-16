# V1 post-mortem — problems we must not repeat

> Lifted from `PROJECT_GUIDE.md` section 8 as a standalone reference. V1 (the
> `M:\PRISM` folder) worked end-to-end but was built **ML-first**, with physics,
> XAI, and RAG bolted on to justify a black box. V2 (PRISM_BEST) inverts the
> authority: **physics is ground truth; the model confirms.**

## Architectural / strategic
1. **ML-first, everything bolted on.** -> V2: physics is ground truth; model confirms.
2. **No data strategy.** One healthy recording was treated as a dataset. -> V2: DoE
   matrix + manifest designed before collection (see `DoE_matrix.md`).
3. **Decorative RAG/XAI.** They didn't connect to physics or each other. -> V2: XAI
   proves physics-agreement; RAG consumes real diagnostic numbers and cites sources.
4. **No system identity.** Tried to be everything. -> V2: one engine, two explicit
   modes (post-run / live), dual-view UI.
5. **Inflated accuracy from random splits.** 99.93% on a random CWRU split says
   nothing about a real rig. -> V2: cross-condition validation only.
6. **Duplicated physics formulas.** -> V2: one `physics/fault_frequencies.py`,
   imported everywhere.
7. **BSF convention confusion** (ball *spin* vs *defect* = 2x spin). -> V2: compute
   and label both BSF and BDF.
8. **Bearing geometry hardcoded/estimated, scattered.** -> V2: one config block,
   marked ESTIMATED until the technician confirms the serial number.

## Technical (fixes carried into V2 from day one)
9. **OROS parsing:** latin-1 encoding, `END_DATA` rows breaking pandas, header
   pre-writing a fake sample count, regex-separator mis-parses. -> Fix: latin-1 +
   StringIO buffer + `sep="\t"` + `engine="c"`; **count actual rows** (Phase 0
   `oros_loader.py`; observed header claimed 11,643,136 vs 974,848 actual).
10. **Windows console Unicode crashes** on arrow/multiply/squared chars. -> ASCII-only
    console output (`->`, `x`, `deg`, `^2`); files read latin-1 but display is sanitized.
11. **Module path errors** running the API. -> Run from repo root; every package has
    `__init__.py`.
12. **Upload race condition:** watcher and upload endpoint both processed the same file
    -> "Failed to fetch". -> Fix (Phase 6): upload only *saves* to the watched folder;
    the watcher is the only processor.
13. **Sampling handled ad hoc** (forced 25600->12000 to fit a fixed model). -> V2:
    config-driven `model_fs`; upsample CWRU instead (`resample.py`).
14. **ONNX/deployment rabbit hole.** -> Deferred; not in scope until the very end.
