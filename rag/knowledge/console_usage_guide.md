# Using PRISM: Console Guide and Interpretation Reference

## Overview of the Console

The PRISM console is a web-based interface served locally by the FastAPI backend.
It has three main pages accessible from the top navigation bar: Dashboard, Analyze,
and History. A fourth page, Twin, provides access to the digital twin simulator.

The console is designed to work without an internet connection once the backend is
running. The RAG advisor requires a Groq API key for the generative step; without
one it falls back to a template-based response that still provides cited advice
from the retrieved knowledge.

## Dashboard Page

The Dashboard is the live monitoring view. It shows the current machine state
as reported by the most recent diagnosis, updated automatically whenever a new
recording is processed by the watcher.

The bench schematic at the top of the page is an SVG diagram of the ZHT1 rig
showing the motor, coupling, bearing pedestals, rotor disc, and sensor locations.
The schematic updates its visual state based on the current diagnosis: bearing
highlights change color to reflect severity, the ISO zone chip updates, and the
rotor disc spins at a speed proportional to the current shaft rpm.

The health ring shows the current health index as a circular arc gauge with the
numeric value in the center. Colors follow the severity mapping: green for healthy,
amber for warning, red for critical.

The live feed shows a scrolling list of recent diagnoses with their timestamps,
verdicts, and severity levels. Each entry is clickable and navigates to the full
diagnosis report in the History page.

The trend chart shows the health index over time as a line chart with fault events
marked. This is the primary tool for observing degradation trends.

## Analyze Page

The Analyze page is for uploading and diagnosing a recording manually. Drag a
recording file onto the upload zone or click to select it. The shaft speed is
parsed automatically from the filename if it follows the standard naming convention;
otherwise enter it manually in the RPM field. Click Run Diagnosis to submit.

The Operator summary shows the verdict, health ring, ISO zone chip, and shaft
speed readout. The advisor panel on the right shows the cited recommendation.
A question input at the bottom of the advisor panel allows follow-up questions
about the current diagnosis.

Clicking Explain requests the XAI analysis. The explainability card shows the
physics-versus-model agreement result, the top frequency bands from occlusion
attribution displayed as chips, and the counterfactual percentage.

The Expert section below the Operator summary shows all diagnostic plots:
baseband FFT with shaft harmonic markers, envelope spectrum with bearing fault
frequency lines colored by family, orbit plot from the displacement channels,
kurtogram, spectral kurtosis, and cepstrum. Each plot is interactive with zoom,
pan, and hover tooltips.

The fault frequency table below the plots lists each bearing fault family, its
theoretical frequency at the current shaft speed, whether a matching peak was
found in the envelope spectrum, and the match tolerance.

## Interpreting a Diagnosis

When reading a diagnosis result, start with the verdict and severity. Healthy with
zone A or B means the machine is in good condition. Any fault confirmation or zone
C and above warrants closer attention.

Next read the ISO zone independently from the bearing verdict. A healthy bearing
can be in zone D due to shaft or structural issues, and an incipient bearing fault
can appear in zone A. Both assessments carry independent information.

If a bearing fault is confirmed, check which family was matched: outer race, inner
race, ball, or cage. Read the fault frequency table to see which harmonics were
found and how close they were to the theoretical values. A tight match across
multiple harmonics is strong evidence. A single harmonic match near the tolerance
limit is weaker.

Check the XAI agreement result. If the model and physics agree, confidence is
higher. If they disagree, note which fault each identified and consider whether
additional recordings would resolve the ambiguity.

Read the advisor recommendation for specific guidance on what to do next. The
citations show which knowledge documents the recommendation came from.

## Known Limitations and Honest Caveats

The bearing geometry in the system configuration reflects the confirmed SKF 6203
part number. If a different bearing is installed, the fault frequencies will be
wrong and faults may not be confirmed even when present.

The model was pretrained on the CWRU dataset and transfer-learned on a limited
ZHT1 dataset with only two fault classes: healthy and outer-race fault. Its
performance on inner-race and ball faults in real ZHT1 conditions relies on CWRU
pretraining and may differ from the CWRU benchmark numbers.

The healthy recordings from the ZHT1 bench show elevated ISO zone levels at high
shaft speeds. The mentor has confirmed this is a known characteristic of the test
bench structure rather than a bearing condition. Diagnoses at high speed should
therefore not be alarmed by zone C or D ISO readings in the absence of a confirmed
bearing fault.

The digital twin generates physically motivated synthetic signals but cannot
reproduce every characteristic of real bearing defects. Simulated results are
useful for testing the pipeline and demonstrating fault detection but should not
be used to calibrate severity thresholds or validate the model.
