# PRISM: System Overview and Philosophy

## What PRISM Is

PRISM is a physics-informed bearing and rotor health-monitoring system built for
the ZHT1 rotor test bench. It analyzes vibration recordings from rotating machinery
and produces a diagnosis: whether a bearing fault is present, what type, how severe,
and what action to take. It operates in two modes on a single engine: post-run
diagnosis (a recording is uploaded and a report is produced) and live monitoring
(a folder is watched and each new recording is diagnosed automatically as it arrives).

## Core Philosophy: Physics Is Ground Truth; The Model Confirms

The defining principle of PRISM is that physics is the authority and the machine
learning model only confirms. The diagnosis is anchored in deterministic physics:
characteristic bearing fault frequencies are computed from bearing geometry and
shaft speed, then matched against peaks in the measured vibration spectrum. The
ML model provides a second, independent opinion. When the model and the physics
disagree, physics wins, and the disagreement is surfaced to the user rather than
hidden. This is a deliberate safety choice. A black-box model that silently
overrides a physical measurement cannot be trusted in a maintenance decision that
might shut down a machine. By keeping physics authoritative and making every
model-physics disagreement visible, PRISM remains auditable and defensible.

## End-to-End Pipeline

A recording flows through the system in a fixed sequence:

1. Ingestion. An OROS .txt vibration recording is loaded. The loader trusts the
   actual data rows in the file, not the header's claimed sample count, because
   DAQ headers routinely overstate the point count.

2. Physics diagnosis. The signal is resampled to the model rate, then the physics
   engine computes the baseband FFT and the Hilbert envelope spectrum, detects
   prominent peaks, generates the theoretical fault-frequency lines from bearing
   geometry, and matches peaks to lines. A bearing fault family is confirmed only
   when a harmonic series is present (the fundamental plus at least one higher
   harmonic), which guards against coincidental single-peak matches.

3. Model confirmation. A transformer encoder, pretrained on the CWRU bearing
   dataset and transfer-learned on lab data, provides an indicative class
   prediction. This is explicitly labelled "indicative only" everywhere it appears.

4. Explainability (XAI). The system checks whether the model agrees with the
   independent physics evidence, and surfaces the result as AGREE or DISAGREE,
   along with which frequency bands drove the model's decision.

5. RAG advisor. The live diagnosis numbers are fed into a retrieval-augmented
   generation advisor that produces cited, grounded, machine-specific advice.

6. Storage and console. Results are persisted and shown in the web console across
   the Dashboard, Analyze, and History views.

## The ZHT1 Rotor Test Bench

The ZHT1 is the physical rig that PRISM monitors. It is a rotor test bench whose
scope is bearings, shaft, and a rotor disc, with no gearbox. A motor drives a shaft
through a coupling. The shaft is supported by bearing pedestals and carries a rotor
disc. Vibration is measured by an accelerometer and a velocity sensor, and shaft
motion is measured by a pair of eddy-current displacement probes. Recordings are
taken across a sweep of speeds (300 to 3000 rpm) and several load conditions,
which lets the system be validated across operating conditions rather than on a
single condition.

## How a Diagnosis Is Produced and Surfaced

Every diagnosis carries a verdict (healthy, warning, or critical), a health index
(0 to 100), a severity level, an ISO 20816 vibration zone (A through D), the shaft
speed and 1X frequency, the list of matched and unmatched fault families, and cited
advice. The physics verdict is primary. The model's class prediction and the XAI
agreement result are shown alongside, never in place of, the physics result.

## The Disagreement-Surfacing Principle

When the model predicts one fault class but the independent geometry-derived physics
evidence points elsewhere, PRISM does not quietly pick one. It displays both and
flags the disagreement explicitly. The physics evidence comes from energy at the
geometry-derived fault frequencies in the envelope spectrum, computed entirely
independently of the model, so the agreement check is genuinely non-circular. This
makes the system honest about its own uncertainty, which is the behavior a domain
expert expects from a trustworthy diagnostic tool.

## Config as the Single Source of Truth

All operational values live in one configuration file: sampling rates, bearing
geometry, fault classes, severity thresholds, channel routing, and file paths.
No magic numbers are hardcoded anywhere else in the codebase. There is also one
single source for the fault-frequency mathematics, which every other component
imports rather than re-deriving. This discipline means the entire behavior of the
system can be changed and audited from one place, and it guarantees that the
physics, the model, the XAI layer, and the advisor all speak about the same
bearing with the same numbers.
