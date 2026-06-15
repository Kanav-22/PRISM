# DoE Matrix — ZHT1 data collection (Phase 2)

> Design of Experiments for collecting the ZHT1 dataset. This document is the
> **plan**; recordings are made in the lab and registered with
> `ingestion/manifest.py`. It encodes the V2 rule that the model is validated
> **across operating conditions, never a random split** — so the design is
> **balanced**: every health state is recorded at every speed and load, which is
> what makes leave-one-speed-out / leave-one-load-out validation possible.

## 1. Objective

Collect a balanced, fully-labelled vibration dataset on the ZHT1 rig so that:
1. the **physics engine** can be confirmed against by-hand FFT analysis on known
   conditions (Phase 1 tool assists; see `docs/labelling_procedure.md`), and
2. the **model** (Phase 3) can be trained on physics-confirmed labels and validated
   on operating conditions it never saw in training.

## 2. Factors and levels

| Factor | Levels | Notes |
|---|---|---|
| **Health state** | `normal`, `inner_race`, `outer_race`, `ball_fault` | The 4 classes in `config.classes.names`. One bearing per state (faults seeded — see section 6). |
| **Speed** | S1, S2, S3 (e.g. 1500, 2002, 2500 rpm) | **CONFIRM WITH MENTOR.** S2 = 2002 rpm matches the current sample. Use 2-3 distinct speeds spanning the operating range. |
| **Load** | L0, L1 (e.g. low / high) | **CONFIRM WITH MENTOR** (loading mechanism + units, e.g. N or applied mass). At least 2 distinct, repeatable load settings. |
| **Replicate** | R1, R2, R3 | 3 repeats per cell: separate mount/run so replicates capture real run-to-run variation, not just re-windowing one recording. |

> Speeds/loads are **open items** (Project Guide section 10) — they do not block the
> design. Fill the exact values once confirmed, then update `config.shaft` and this
> table. The *structure* below does not change.

## 3. The balanced matrix

`4 health states x 3 speeds x 2 loads x 3 replicates = 72 recordings.`

Each cell is one recording (one OROS export). Example layout (S2/2002 rpm shown;
repeat the block for S1 and S3):

| Health \\ (Speed S2, Load) | L0 | L1 |
|---|---|---|
| normal      | R1 R2 R3 | R1 R2 R3 |
| inner_race  | R1 R2 R3 | R1 R2 R3 |
| outer_race  | R1 R2 R3 | R1 R2 R3 |
| ball_fault  | R1 R2 R3 | R1 R2 R3 |

If a 3rd speed is not feasible, the minimum acceptable design is **2 speeds x 2
loads** (still balanced) = `4 x 2 x 2 x 3 = 48 recordings`. Do **not** drop to a
single speed or load — cross-condition validation then becomes impossible.

### Cross-condition splits this enables (Phase 3)
- **Leave-one-speed-out:** train on S1+S2, test on S3 (and rotations).
- **Leave-one-load-out:** train on L0, test on L1 (and vice-versa).
- Never a random window split (V1 post-mortem #5).

## 4. Per-recording protocol

- **Sampling rate:** `config.source.source_fs` (target 51200 Hz — confirm OROS set
  to the agreed rate before the campaign). The loader trusts the file's actual fs,
  but keep it consistent across the campaign.
- **Channels:** acc, vel, dis1, dis2 (+ ext sync) per `config.source.channels`.
- **Duration:** >= 30 s steady-state per recording (the placeholder sample is ~38 s).
  Longer gives finer spectral resolution and more windows; size by *time*, not
  sample count.
- **Warm-up & steady state:** let the rig reach thermal/speed steady state before
  recording; record only steady-state (note any transients in `notes`).
- **Run order:** **randomize** the order of cells across the campaign to avoid
  confounding a factor with time drift (temperature, looseness developing).
- **One change at a time:** when swapping bearings/loads, log it; never change two
  factors silently between recordings.
- **Shaft speed truth:** enter the set RPM manually (no tachometer on OROS); the 1X
  estimate cross-checks it.

## 5. What gets recorded per row (manifest)

Each recording is registered via `python -m ingestion.manifest <file> <health_state>
[rpm] [load] [replicate]`, which writes to SQLite (source of truth) and the CSV
mirror `data/manifest.csv`. Columns (`ingestion.manifest.MANIFEST_COLUMNS`):

`recording_id, session, health_state, speed_rpm, load, replicate, bearing_serial,
oros_file, source_fs, duration_s, n_samples, timestamp, notes`

- `source_fs`, `duration_s`, `n_samples` are read from the FILE (actual rows), never
  typed by hand (loader trusts data, not the header).
- `bearing_serial` + the geometry snapshot (stored in SQLite) tie each recording to
  the bearing it was taken on — critical once the **real geometry** replaces the
  current ESTIMATE.

## 6. Fault seeding (extensible)

Faults are introduced on dedicated bearings (one per fault class), e.g. seeded
defects on the outer race, inner race, and a rolling element. Record the **method,
size, and location** of each seeded defect in `notes` and against the bearing serial
— this is what lets the by-hand labelling tie a measured BPFO/BPFI/BSF peak back to a
physical defect. Keep the procedure documented so additional fault types (or a real
run-to-failure) can be added later without redesigning the matrix.

## 7. Open items (confirm before/at the campaign)

- Exact **speeds** (S1/S2/S3) and **loads** (L0/L1 values + units).
- **Bearing part number / serial / geometry** (replaces the ESTIMATE in
  `config.bearing`) — update config, re-run Phase 1 verify.
- Final **channel routing** sign-off with mentor (kept modular in config).
- Confirmed **OROS sampling rate** (set `source.source_fs` / `resample.model_fs`).
