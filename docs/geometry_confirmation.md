# Bearing geometry confirmation — SKF 6203

**Date of confirmation:** 2026-06-14 (config updated 2026-06-14)
**Method:** confirmed part number SKF 6203. Deep-groove ball bearing.
`config.bearing.estimated` is `false`.

## Dimensions

| Parameter | Previous (SKF 6001, 2026-06-12) | Confirmed (SKF 6203, 2026-06-14) |
|---|---|---|
| Part number | SKF 6001 | SKF 6203 |
| Nb (balls) | 8 | 8 |
| Bd (ball dia.) | 4.7625 mm (3/16 in) | 6.747 mm |
| Pd (pitch dia.) | 20.0 mm | 28.5 mm = (17+40)/2 |
| Contact angle | 0 deg | 0 deg |
| Bore / OD / width | 12 / 28 / 8 mm | 17 / 40 / 12 mm |
| gamma = Bd/Pd | 0.2381 | 0.2367 |

## Fault-frequency orders (multiples of shaft speed fr)

From `python -m physics.fault_frequencies` (single source of truth):

| Line | Order (x fr) | At 1500 rpm (fr=25 Hz) | At 2002 rpm (fr=33.367 Hz) |
|---|---|---|---|
| FTF  | 0.3816x | 9.54 Hz   | 12.729 Hz |
| BSF  | 1.9939x | 49.85 Hz  | 66.530 Hz |
| BPFO | 3.0530x | 76.33 Hz  | 101.857 Hz |
| BDF  | 3.9876x | 99.69 Hz  | 133.059 Hz |
| BPFI | 4.9470x | 123.67 Hz | 165.008 Hz |

Sanity: BPFO + BPFI = Nb x fr exactly; FTF = BPFO/Nb; BDF/BSF = 2.000. All hold.

## Near-integer collision analysis

SKF 6203 fault orders are all near-integer — the same structural issue as SKF 6001,
and slightly worse for BSF/BDF:

| Line | Order | Nearest shaft harmonic | Separation |
|---|---|---|---|
| BSF  | 1.9939x | 2X | 0.31% |
| BPFO | 3.0530x | 3X | 1.77% |
| BDF  | 3.9876x | 4X | 0.31% |
| BPFI | 4.9470x | 5X | 1.06% |

With `physics.match_tolerance_pct: 2.0`, integer shaft harmonics (misalignment /
looseness comb) fall inside tolerance of every bearing order. Shaft-comb precedence
(`shaft_comb_precedence: true`) is therefore critical: a peak closer to an exact
integer shaft multiple than to the bearing line is claimed by the shaft comb and
cannot match a bearing order. BSF/BDF at 0.31% from integers means the precedence
logic must fire on almost any peak near 2X or 4X.

## Verification results (2026-06-13 — previously with SKF 6001; re-run recommended)

- `python -m physics.fault_frequencies` — orders printed above.
- `python -m scripts.demo_fault_injection` — 4/4 PASS with confirmed geometry.
- `python -m unittest discover tests` — 187/187 OK.
- `python -m tests.verify_phase1` — PASSES (shaft-comb precedence applied).

Re-run all verification gates after the SKF 6203 update:
  `python -m tests.verify_phase0` through `python -m tests.verify_phase7`

## Moment-of-truth diagnoses (zht1_2026 campaign, 1500 rpm, no load)

### defective_1500r_noload2.txt

- **Verdict:** outer_race; severity warning; health index 50/100; ISO zone B (5.6 mm/s).
- **BPFO match: YES.** Envelope peak at **77.12 Hz = 3.083x** (+1.04% from SKF 6203
  theory 76.326 Hz at fr=25.013 Hz), distinct from the shaft 3X at 74.93 Hz
  (2.77% from BPFO -> outside shaft-comb tolerance -> bearing match kept).
- BPFO family confirmed with harmonics [1..5]; envelope amplitudes 3-4x the healthy file.

### healthy_1500r_noload1.txt

- **Verdict:** normal — zero false positives with shaft-comb precedence active.
- Every peak near bearing orders (75.15 Hz = 3.005x) is an exact shaft harmonic
  (0.148% from 3X, 1.54% from BPFO -> shaft claims it).

## Campaign summary (final zht1_2026, 59 files, SKF 6001 era — re-run with 6203)

Results below were obtained with the SKF 6001 geometry. The physics engine
auto-recomputes from config, so re-running the sweep with SKF 6203 config will
give updated Hz values. The precedence + modulation-depth chain is unchanged.

- **Healthy 30/30 clean** — zero false positives.
- **Defective 14/29 confirm BPFO** across 300-3000 rpm (noload + load1).
- Open lab question: load2 defective series (0/9) — load-path masking suspected.

## Geometry history

| Date | Part number | Nb | Bd (mm) | Pd (mm) | gamma | Source |
|---|---|---|---|---|---|---|
| 2026-06-09 | 6204/6205 (estimated) | 8 | 8.0 | 38.0 | 0.2105 | generic estimate |
| 2026-06-12 | SKF 6001 | 8 | 4.7625 | 20.0 | 0.2381 | physical measurement + coin reference |
| 2026-06-14 | SKF 6203 | 8 | 6.747 | 28.5 | 0.2367 | confirmed part number |

Diagnoses recorded before 2026-06-14 were computed with the SKF 6001 geometry.
They are NOT mutated; 2026-06-14 is the geometry cutover to SKF 6203.
