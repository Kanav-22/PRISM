# Fault Types and Fault Frequencies

## Why Bearings Have Characteristic Fault Frequencies

When a defect forms on a bearing surface, the rolling elements strike it
repetitively as they pass over it. The rate of these impacts depends only on the
bearing geometry and the shaft speed, so each type of defect produces its own
characteristic repetition frequency. Detecting energy at one of these frequencies,
and especially a harmonic series of it, is direct physical evidence of where the
damage is. This is the foundation of bearing fault diagnosis and the reason
PRISM treats the physics as ground truth.

There are four characteristic frequencies, one for each part of the bearing that
can be damaged.

## The Four Characteristic Frequencies

BPFO, the Ball Pass Frequency of the Outer race, is the rate at which balls pass
a single point on the stationary outer race. A defect on the outer race is struck
at this frequency. Because the outer race is stationary and the load zone is
fixed, an outer-race fault tends to produce a clean, steady series of harmonics
without strong sidebands.

BPFI, the Ball Pass Frequency of the Inner race, is the rate at which balls pass
a point on the rotating inner race. A defect on the inner race is struck at this
frequency. Because the inner race rotates with the shaft, the defect moves in and
out of the load zone once per revolution, so the impacts are amplitude-modulated
at the shaft rate. This produces sidebands spaced at the shaft frequency around
the BPFI peak and its harmonics, which is a distinguishing signature of inner-race
faults.

BSF, the Ball Spin Frequency, is the rate at which a single ball rotates about its
own axis. A defect on a ball strikes the inner and outer races alternately, so the
vibration often shows energy at twice the BSF. Ball-spin energy is also modulated
by the cage rate, producing sidebands at FTF.

FTF, the Fundamental Train Frequency, is the rate at which the cage (and therefore
the whole set of balls as a group) orbits the bearing. It is always less than the
shaft frequency, typically around 0.4 times shaft speed. A cage fault or severe
looseness can show up at FTF.

## The Fault-Frequency Formulas

Let fr be the shaft rotational frequency in Hz (equal to rpm divided by 60), Nb the
number of balls, Bd the ball diameter, Pd the pitch diameter, and alpha the contact
angle. The four frequencies are:

  BPFO = (Nb / 2) * fr * (1 - (Bd / Pd) * cos(alpha))

  BPFI = (Nb / 2) * fr * (1 + (Bd / Pd) * cos(alpha))

  FTF  = (fr / 2) * (1 - (Bd / Pd) * cos(alpha))

  BSF  = (Pd / (2 * Bd)) * fr * (1 - ((Bd / Pd) * cos(alpha))^2)

Each frequency is proportional to shaft speed, so all of them scale linearly with
rpm. The ratio of a fault frequency to shaft frequency is called its order, and the
orders depend only on geometry, not on speed. Working in orders is convenient
because the same multiplier applies at every speed.

## The SKF 6203 Orders

For the SKF 6203 on the ZHT1 bench (Nb = 8, Bd = 6.747 mm, Pd = 28.5 mm,
contact angle 0 degrees), the orders are approximately:

- BPFO: 3.05 times shaft speed
- BPFI: 4.95 times shaft speed
- FTF:  0.38 times shaft speed
- BSF:  1.99 times shaft speed

As a check, BPFO plus BPFI is about 8.0, which equals the number of balls, as it
must for a zero-degree contact angle.

## SKF 6203 Frequencies at Real Speeds

Multiplying the orders by shaft frequency gives the absolute frequencies. At
1500 rpm, shaft frequency is 25 Hz:

- BPFO: about 76.3 Hz
- BPFI: about 123.7 Hz
- FTF:  about 9.5 Hz
- BSF:  about 49.8 Hz

At 1800 rpm, shaft frequency is 30 Hz:

- BPFO: about 91.5 Hz
- BPFI: about 148.5 Hz
- FTF:  about 11.4 Hz
- BSF:  about 59.7 Hz

At 3000 rpm, shaft frequency is 50 Hz:

- BPFO: about 152.5 Hz
- BPFI: about 247.5 Hz
- FTF:  about 19.0 Hz
- BSF:  about 99.5 Hz

## Outer-Race vs Inner-Race vs Ball vs Cage Signatures

An outer-race fault shows a clean harmonic series at BPFO (1x, 2x, 3x and so on)
with little modulation, because the defect sits in a fixed position relative to
the load zone.

An inner-race fault shows harmonics at BPFI with sidebands spaced at the shaft
frequency on either side, because the defect rotates through the load zone once
per revolution and the impact strength is modulated at shaft rate.

A ball fault shows energy at BSF, frequently strongest at 2x BSF because the ball
strikes both races per rotation, with sidebands at the cage frequency FTF.

A cage fault is rarer and shows low-frequency content near FTF, often as
modulation of the other fault frequencies rather than a strong standalone peak.

## Harmonics and Sidebands

A genuine bearing fault rarely shows only a single peak. The repetitive impacts
are sharp, so their energy spreads into a series of harmonics at integer multiples
of the fault frequency. Modulation by the shaft rate (for inner-race faults) or the
cage rate (for ball faults) adds sidebands at regular spacings around each
harmonic. The presence of a harmonic series, and of physically sensible sidebands,
is much stronger evidence than a lone peak.

## Confirmation Criteria and Why a Harmonic Series Matters

PRISM confirms a bearing fault family only when a harmonic series is present: the
fundamental fault frequency plus at least one higher harmonic, each matched within
a small tolerance. A single isolated peak near a fault frequency could be a
coincidence, a shaft harmonic, or a structural resonance. Requiring multiple
harmonics in the correct ratio dramatically reduces false confirmations. Matching
is done on the envelope spectrum for bearing tones and on the baseband spectrum for
shaft tones, with a tolerance band of a few percent to allow for slip.

## Fault Severity Progression

Bearing faults progress through recognizable stages. In the earliest stage, very
high-frequency stress waves appear well above the audible range, detectable by
specialized techniques but not yet by ordinary spectra. As the defect grows,
bearing natural frequencies in the few-kilohertz range begin to ring, and the
envelope spectrum starts to show the fault frequency and its harmonics. In the
advanced stage, the fault frequencies and sidebands are clearly visible in the
spectrum and overall vibration rises. In the final stage, the discrete fault
frequencies can actually broaden and diminish as the defect spreads and the
bearing approaches failure, while broadband noise and overall level climb sharply.
Reading where a bearing sits on this progression is central to estimating how
much useful life remains.

## Multiple and Compound Faults

A bearing can develop more than one defect, or a bearing fault can coexist with a
shaft problem such as unbalance or misalignment. In these cases several families
of frequencies appear at once: shaft harmonics for the rotor problem and bearing
fault frequencies for the bearing defect. Diagnosing compound faults means
separating these families, which is exactly why the system computes shaft tones on
the baseband spectrum and bearing tones on the envelope spectrum, and why it
reports each family independently rather than forcing a single verdict.
