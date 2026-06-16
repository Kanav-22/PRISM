# Rotor Dynamics and Shaft Analysis

## Why Shaft Analysis Matters Alongside Bearing Diagnostics

A bearing fault and a shaft problem can coexist, and their vibration signatures
overlap in frequency. Unbalance, misalignment, and mechanical looseness all
produce strong tones at shaft harmonics in the baseband spectrum. If these are
mistaken for bearing faults, or if a bearing fault is masked by a dominant shaft
tone, the diagnosis will be wrong. Understanding the shaft signatures and how to
separate them from bearing signatures is therefore essential to trustworthy
diagnostics.

On the ZHT1 bench the scope is bearings, shaft, and rotor disc. There is no
gearbox. The shaft is supported in two bearing pedestals and carries a rotor disc.
Two eddy-current displacement probes measure the shaft motion at the rotor
location, and an accelerometer and velocity sensor measure casing vibration.

## Shaft Orbit and Lissajous Figures

When two displacement probes are mounted at 90 degrees to each other at the same
axial location on the shaft, their signals can be plotted against each other to
produce an orbit, also called a Lissajous figure. The orbit traces the path of the
shaft centerline as it moves in the plane perpendicular to the shaft axis.

A healthy, well-balanced shaft on a lightly loaded bearing produces a roughly
circular or slightly elliptical orbit. The size of the orbit reflects the amplitude
of shaft vibration, and the shape carries diagnostic information about the nature
of the motion.

A pure unbalance force, which rotates with the shaft, drives the shaft centerline
in a circular orbit at shaft frequency. This is called a 1X orbit.

Misalignment adds a strong 2X component, making the orbit figure-of-eight shaped
or banana-shaped depending on the type and severity of the misalignment.

Mechanical looseness can produce a complex, multi-lobed orbit as the shaft rattles
within its clearances, and the spectrum shows many shaft harmonics.

Rub, where the rotating shaft or disc contacts a stationary part, introduces
sub-synchronous and super-synchronous components and produces an orbit that
develops flat spots or loops.

PRISM computes and displays the orbit from the dis1 and dis2 displacement channels.
The orbit plot in the Expert view gives the analyst a direct view of shaft motion
that complements the frequency-domain analysis.

## Displacement Probes and Accelerometers

Eddy-current proximity probes measure the gap between the probe tip and the shaft
surface without contact. They are sensitive at low frequencies, making them the
right tool for shaft orbit and low-frequency rotor dynamics. Their output is a
displacement signal in micrometers or mils.

Accelerometers measure casing acceleration and are sensitive at higher frequencies,
making them the right tool for bearing fault detection, where the relevant content
is in the kilohertz range. The accelerometer output is integrated to velocity for
ISO severity assessment and used directly for envelope analysis.

The two sensor types are therefore complementary. Displacement probes see the
shaft motion that matters for rotor dynamics. Accelerometers see the high-frequency
casing response that matters for bearing faults.

## Unbalance

Unbalance is the most common rotor problem. It occurs when the mass distribution
of the rotor is not symmetric about the shaft axis, so a centrifugal force rotates
with the shaft and drives the shaft in a circular whirl. The vibration signature is
a dominant 1X tone in the baseband spectrum, with amplitude proportional to the
square of shaft speed. The phase of the 1X vibration is stable relative to a
once-per-revolution reference mark, which allows balancing corrections to be
computed.

## Misalignment

Misalignment between the motor shaft and the driven shaft, or between the shaft
and the bearing, forces the shaft to flex or angle at the coupling. The vibration
signature is a strong 2X tone in the baseband spectrum, often accompanied by a 1X
component as well. Angular misalignment tends to produce axial vibration, while
parallel offset misalignment produces radial vibration. The orbit of a misaligned
shaft is typically elongated or figure-of-eight shaped. At 1800 rpm on the ZHT1,
a 2X misalignment tone would appear at 60 Hz.

## Mechanical Looseness

Looseness in bearing fits, foundation bolts, or rotating parts allows the shaft to
rattle or rock within its clearances. The nonlinear impacts of looseness generate
many harmonics of the shaft frequency in the baseband spectrum, sometimes extending
to high order. The orbit becomes complex and multi-lobed. Looseness also modulates
other signals, so its presence can complicate bearing fault detection.

## 1X, 2X, and 3X Harmonic Interpretation

The 1X component (fundamental shaft frequency) is always present to some degree.
A dominant 1X with stable phase is classic unbalance.

A dominant 2X, especially with axial vibration, points to misalignment. A 2X that
appears at high amplitude on the ZHT1 healthy recordings at high speed was
investigated and confirmed by the mentor as a known rig characteristic, likely a
structural resonance near 2X at those speeds.

A dominant 3X or higher harmonics with many sub-harmonics visible suggest
mechanical looseness or rub.

Shaft harmonic tones are detected on the baseband spectrum, not on the envelope
spectrum. The envelope spectrum is band-pass filtered well above the shaft harmonic
range before demodulation, so shaft tones do not appear there. This separation
allows bearing and shaft problems to be diagnosed independently from the same
recording.

## Critical Speeds and Resonance

A critical speed is a shaft speed at which the excitation frequency (usually 1X)
coincides with a natural frequency of the rotor-bearing system. At a critical speed,
vibration amplitude rises sharply and phase shifts by 180 degrees. On a variable-
speed rig like the ZHT1, sweeping through the speed range will pass through any
critical speeds, and the trend of 1X amplitude and phase with speed reveals them.

Structural resonances of the test bench housing also exist. These are fixed
frequencies independent of shaft speed. When a shaft harmonic or a bearing fault
frequency coincides with a structural resonance, the vibration at that frequency
is amplified, which can make a moderate fault appear more severe.

## Separating Shaft and Bearing Signatures

The practical workflow for a combined shaft and bearing diagnosis is to look at
the baseband spectrum first for shaft harmonics, then at the envelope spectrum for
bearing fault frequencies. If the baseband shows a clean 1X with no strong 2X or
higher harmonics, shaft-related problems are unlikely to be significant. If the
envelope spectrum then shows BPFO harmonics confirmed against the geometry-derived
lines, the bearing diagnosis is reliable. If both the baseband and the envelope
show anomalies, both problems may coexist and should be reported independently,
which is exactly how PRISM structures its diagnosis output.
