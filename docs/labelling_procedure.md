# By-hand labelling procedure (Phase 2)

> The **authoritative** way each recorded session gets its label. **Physics is
> ground truth**: the label is decided by matching measured FFT peaks against the
> theoretical fault frequencies derived from bearing geometry — by hand, with the
> Phase-1 engine assisting. The human signs off; the tool does not get the final
> word. When the tool and the by-hand reading disagree, the disagreement is
> surfaced and resolved, not hidden.

This procedure closes the loop the whole project depends on: the model (Phase 3) is
trained on these physics-confirmed labels, so XAI's "model agrees with physics"
(Phase 4) is a real, independent check — the labels were never produced by the model.

## Inputs per session
- The OROS `.txt` recording (registered in the manifest).
- The **set RPM** (manual; no tachometer on OROS).
- The **bearing geometry** (`config.bearing` — currently ESTIMATED).

## Step 1 — Shaft speed (1X)
- Use the set RPM: `fr = RPM / 60` (Hz).
- Cross-check with the spectrum: the 1X peak should sit at ~`fr`. If the measured
  1X differs from the set RPM by more than a couple percent, investigate before
  proceeding (wrong RPM logged, belt slip, etc.).

## Step 2 — Theoretical fault frequencies (single source of truth)
Compute from geometry using `physics/fault_frequencies.py` (never re-derive by hand
from memory — import the one source):

```
python -m physics.fault_frequencies      # prints FTF/BPFO/BPFI/BSF/BDF at config rpm
```

Formulas (gamma = (Bd/Pd)*cos(theta)):
- `FTF  = (fr/2)(1 - gamma)`
- `BPFO = (Nb*fr/2)(1 - gamma)`
- `BPFI = (Nb*fr/2)(1 + gamma)`
- `BSF  = (Pd*fr/(2*Bd))(1 - gamma^2)`  (ball spin)
- `BDF  = 2*BSF`                          (ball defect — mentor's (Dp/d) form)

Sanity: `BPFO + BPFI = Nb*fr` and `FTF = BPFO/Nb`.

Also note the families to look for (not just fundamentals):
- Harmonics x1..x5 of each fault frequency.
- Sidebands: `BPFI +/- fr` (inner race), `BSF/BDF +/- FTF` (ball).

## Step 3 — Measured spectra
- **Baseband FFT** of `acc` -> shaft 1X/2X/3X and broadband content.
- **Hilbert envelope spectrum** of `acc` (band-pass ~1-10 kHz then demodulate) ->
  this is where bearing fault tones appear cleanly at BPFO/BPFI/BSF + harmonics.
  Bearing faults are impacts that modulate a structural resonance; the envelope
  recovers the impact rate.

## Step 4 — Match peaks to theory (the decision)
For each candidate fault family, mark a peak as a match if it lies within
`config.physics.match_tolerance_pct` of a theoretical line.

**Confirm a bearing fault only on a HARMONIC SERIES**, not a single coincidental
peak: require the fundamental (x1) **and** at least one higher harmonic to match
(sidebands strengthen the case). This is exactly the rule the engine applies, so the
by-hand call and the tool agree by construction on the criterion.

Map the confirmed family to the label:
- BPFO -> `outer_race`   |   BPFI -> `inner_race`   |   BSF/BDF -> `ball_fault`
- No bearing family confirmed -> `normal` (bearing healthy).

## Step 5 — Shaft & overall checks (context, not bearing label)
- `vel` -> ISO 20816 zone (band-limited RMS). High zone with no bearing match points
  to a **shaft** issue, not a bearing fault.
- `dis1/dis2` orbit -> imbalance (1X dominant, circular) or misalignment (2X, ellipse).
- These refine the report and the `notes`; they do not change the bearing class.

## Step 6 — Use the engine as the assistant, then sign off
Run the orchestrator and read its evidence:

```
python -m physics.diagnose <recording.txt> <rpm>
```

It prints the matched theoretical lines (with % deviation), confirmed families, ISO
zone, and orbit findings. **The analyst verifies** that:
1. the matched lines are a genuine harmonic series (not noise hitting one line),
2. the verdict matches the seeded/known condition for that session (Phase 2 cells
   have known ground truth), and
3. any disagreement between the tool and the by-hand reading is recorded and resolved
   (physics wins).

## Step 7 — Record the label
Register (or update) the recording with the agreed label and the supporting evidence:

```
python -m ingestion.manifest <recording.txt> <health_state> <rpm> <load> <replicate>
```

Put the matched frequencies / % deviations / ISO zone in `notes` so the label is
**traceable** — every label can be re-derived from the evidence later.

## Worked example (validated)
The fault-injection demo (`python -m scripts.demo_fault_injection`) is a controlled
instance of this procedure: an outer-race recording shows BPFO x1..x5 matched within
~0.03%, BPFI/BSF only as incidental sidebands -> label `outer_race`. That is the
shape of evidence a real seeded-fault session should produce.

## Checklist (one per recording)
- [ ] RPM logged; 1X peak agrees with RPM/60
- [ ] Theoretical FTF/BPFO/BPFI/BSF/BDF computed from geometry
- [ ] Envelope spectrum inspected; peaks read off
- [ ] Fault family confirmed on a harmonic series (or confirmed healthy)
- [ ] ISO zone + orbit noted (shaft context)
- [ ] Tool vs by-hand agreement checked; disagreements resolved (physics wins)
- [ ] Label + evidence written to the manifest `notes`
