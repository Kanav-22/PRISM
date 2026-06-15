# Standards and Vibration Severity Assessment

## ISO 20816 Overview

ISO 20816 is the international standard for measuring and evaluating mechanical
vibration in machines. It defines how to measure vibration, which quantity to use,
and how to interpret the result in terms of machine condition. For most rotating
machines the relevant quantity is the broadband RMS of the velocity signal,
measured over a defined frequency band.

ISO 20816 replaced the earlier ISO 10816 standard. The two are structurally
identical in their zone definitions and measurement approach. For the ZHT1 rotor
test bench, which is a small laboratory machine, the zone boundaries used in PRISM
are set in the system configuration rather than taken from a specific machine-class
part of the standard, because a laboratory test rig does not map cleanly onto the
industrial machine classes the standard was written for.

## The Four Severity Zones

ISO 20816 divides the vibration severity range into four zones, labelled A through
D, each with a qualitative description of machine condition.

Zone A covers new machines in good condition. Vibration in this zone is typical
immediately after commissioning when the machine has been properly installed and
balanced.

Zone B is acceptable for long-term continuous operation. Most healthy, well-
maintained machines in service operate in zone B. No action is required.

Zone C indicates that the vibration is significant and warrants investigation. A
machine in zone C should be monitored more closely and the cause investigated.
Operation in zone C is acceptable for a limited time but not indefinitely. Remedial
action should be planned.

Zone D is the unacceptable zone. Vibration at this level may cause damage to the
machine. Operation in zone D is not permitted for extended periods and typically
calls for immediate shutdown and investigation.

## How the Measurement Is Made

The velocity signal from the casing-mounted sensor is band-pass filtered to the
measurement band, which for PRISM is 10 to 1000 Hz, and the RMS of the filtered
signal is computed over a sufficiently long time window to give a stable average.
This band-limited RMS is the quantity compared against the zone boundaries.

The 10 Hz lower limit excludes very low-frequency motion such as building
vibration. The 1000 Hz upper limit excludes high-frequency content from bearing
impacts and structural resonances that the standard does not intend to capture in
the overall severity number.

## Zone Boundaries for the ZHT1 Bench

The zone transition values used by PRISM for the ZHT1, stored in the system
configuration, are approximately:

- A to B boundary: 2.8 mm/s RMS
- B to C boundary: 7.1 mm/s RMS
- C to D boundary: 18.0 mm/s RMS

These values are derived from the ISO 10816-1 general guidance for small machines
and are stored as configuration parameters. They can be adjusted by the operator
if the mentor specifies different limits for a particular test condition.

## Why Zone and Bearing Verdict Are Independent

The ISO zone and the bearing fault verdict are two separate assessments computed
from different signals with different methods, and they do not imply each other.

A bearing can be physically healthy, with no fault frequency confirmed in the
envelope spectrum, while the overall velocity is in zone C or D because of
misalignment, unbalance, or a structural resonance of the test bench that drives
up broadband velocity. This is exactly what was observed on the ZHT1 at high
speeds: the mentor confirmed that zone D velocity at 3000 rpm is a known rig
characteristic unrelated to bearing condition.

Conversely, an incipient bearing fault may be clearly visible in the envelope
spectrum, with BPFO harmonics confirmed, while the overall velocity RMS is still
in zone A or B because the impact energy is concentrated in the high-frequency
resonance band and has not yet raised the broadband velocity significantly.

The correct interpretation is therefore to report and act on both assessments
separately. A zone D reading calls for investigation of overall machine condition
regardless of bearing status. A confirmed bearing fault calls for bearing-specific
attention regardless of ISO zone. Both together indicate a machine in serious
trouble.

## ISO 281 and Bearing Life

ISO 281 defines the method for calculating basic bearing life, expressed as L10
life: the number of revolutions (or operating hours at a given speed) that 90
percent of an otherwise identical group of bearings will complete before developing
fatigue damage. The formula relates L10 to the basic dynamic load rating C of the
bearing and the equivalent dynamic bearing load P:

  L10 = (C / P) ^ exponent

where the exponent is 3 for ball bearings. A heavier load reduces life
dramatically: doubling the load reduces life by a factor of 8 for ball bearings.

## ISO 15243 and Failure Mode Classification

ISO 15243 classifies rolling bearing damage into failure modes and sub-modes.
The primary modes include fatigue (sub-surface and surface-origin), wear,
corrosion, electrical erosion, plastic deformation, and fracture.

For vibration-based condition monitoring the most relevant mode is rolling contact
fatigue, which produces spalling of the raceway surface and is the mode that
generates the characteristic fault frequency signatures that PRISM detects.
Electrical erosion (fluting) produces a corrugated washboard pattern and generates
vibration at multiples of the fluting pitch frequency rather than bearing
characteristic frequencies.

## Recommended Actions by Zone

Zone A: no action required. Continue normal monitoring interval.

Zone B: no action required. Machine is operating acceptably.

Zone C: investigate the source of elevated vibration. Increase monitoring
frequency. Plan remedial action. Do not defer indefinitely.

Zone D: take immediate action. Identify and correct the cause. Consider reducing
load or speed or shutting down if the source cannot be identified quickly.

When an ISO zone D reading accompanies a confirmed bearing fault, shutdown and
bearing replacement should be considered urgently, because the combination means
both the bearing and the overall machine condition are in an unacceptable state.
