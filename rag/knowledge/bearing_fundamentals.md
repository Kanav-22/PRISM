# Bearing Fundamentals

## Rolling-Element Bearing Anatomy

A rolling-element bearing carries load between a rotating shaft and a stationary
housing while keeping friction low. It has four main parts. The inner race (or
inner ring) is pressed onto the shaft and rotates with it. The outer race (or
outer ring) is seated in the housing and stays stationary. Between them sit the
rolling elements, which for a ball bearing are hardened steel balls. The cage
(or separator) holds the balls at equal spacing so they do not collide or bunch
together. Many bearings also have seals or shields on the sides to retain grease
and keep contaminants out.

As the shaft turns, the balls roll along the raceways. Each ball travels around
the bearing at a speed lower than the shaft, because the balls both spin about
their own axis and orbit around the bearing as a group. The geometry of this
motion is what produces the characteristic fault frequencies that diagnosis
relies on.

## Deep-Groove Ball Bearings

The ZHT1 bench uses deep-groove ball bearings, which are the most common bearing
type in rotating machinery. They have a deep raceway groove that lets them carry
both radial load (perpendicular to the shaft) and a moderate amount of axial load
(along the shaft). They are simple, robust, and well-characterized, which makes
them ideal for vibration-based fault studies.

## The Bearing on the ZHT1 Bench: SKF 6203

The bearing monitored on the ZHT1 bench is an SKF 6203 deep-groove ball bearing.
Its boundary dimensions are a 17 mm bore (inner diameter), a 40 mm outer diameter,
and a 12 mm width. For fault-frequency calculation the internal geometry is what
matters:

- Number of balls (Nb): 8
- Ball diameter (Bd): 6.747 mm
- Pitch diameter (Pd): 28.5 mm
- Contact angle: 0 degrees (deep-groove ball bearing under radial load)

These four numbers, together with shaft speed, fully determine the bearing's
characteristic fault frequencies. They are stored in the system configuration as
the single source of truth, so the physics engine, the model's class mapping, and
the advisor all use the same geometry.

## Bearing Geometry Parameters Explained

The number of balls (Nb) is simply how many rolling elements the bearing contains.
It sets how many impacts occur per revolution when a defect is struck.

The ball diameter (Bd) is the diameter of each rolling element.

The pitch diameter (Pd) is the diameter of the circle traced by the centers of the
balls as they orbit. It is approximately the average of the bore and the outer
diameter, though the true raceway pitch differs slightly.

The contact angle is the angle between the line of force through the ball and the
plane perpendicular to the shaft axis. For a deep-groove ball bearing carrying
radial load it is taken as 0 degrees, which makes the cosine term in the
fault-frequency formulas equal to 1.

A useful sanity check follows from the geometry: for a contact angle of 0 degrees,
the outer-race and inner-race fault-frequency multipliers always sum to the number
of balls. For the SKF 6203 with 8 balls, the outer-race multiplier is about 3.05
and the inner-race multiplier is about 4.95, and these sum to 8, which confirms the
ball count is consistent with the computed frequencies.

## Bearing Nomenclature and Part-Number Decoding

The SKF 6203 designation encodes the bearing's basic properties. The first digit,
6, identifies it as a single-row deep-groove ball bearing. The second digit, 2,
indicates the dimension series (the relative size of the cross-section). The last
two digits, 03, encode the bore size: for this series, a bore code of 03 means a
17 mm bore. Suffixes that may appear after the number describe seals and clearance:
for example, 2RS means two contact rubber seals, ZZ means two metal shields, and
C3 means greater-than-standard internal radial clearance. Seal and shield suffixes
do not change the rolling-element geometry, so a 6203-2RS has the same fault
frequencies as an open 6203.

## Materials, Tolerances, and Clearances

Bearing rings and balls are made of hardened bearing steel for fatigue resistance.
Internal radial clearance is the small play between the balls and the raceways
before load is applied; standard clearance is the default, and codes such as C3
denote larger clearance, often chosen when the shaft runs hot and expands. Tighter
tolerance classes give more precise running but cost more. These properties affect
bearing life and the exact vibration signature, but for fault-frequency diagnosis
the controlling parameters remain Nb, Bd, Pd, and contact angle.

## Load Types and Load Zones

Bearings carry radial load (perpendicular to the shaft), axial or thrust load
(along the shaft), or a combination of both. In a radially loaded bearing, the
load is not shared equally by all the balls at once; it concentrates in a load
zone on one side. As a ball rolls through the load zone, any defect it carries is
struck hardest there, which influences how strongly a fault modulates the
vibration signal. Load condition is therefore an important variable, and the ZHT1
campaign deliberately records under no-load and loaded conditions.

## Bearing Life Theory

Bearing life is commonly expressed as L10 life, the number of revolutions (or
hours at a given speed) that 90 percent of a population of identical bearings will
reach before the first signs of fatigue. It is computed from the applied load and
the bearing's dynamic load rating under the ISO 281 standard. Real life depends
heavily on lubrication, contamination, alignment, and temperature, so L10 is a
statistical baseline rather than a guarantee for any single bearing.

## Failure Modes

Bearings fail in several characteristic ways. Spalling is fatigue-driven flaking
of the raceway surface and is the classic end-of-life mode that vibration
monitoring detects early. Brinelling is permanent denting of the raceway from
static overload or impact. Fluting, a washboard pattern of marks, is caused by
electrical current passing through the bearing (electrical erosion). Wear and
corrosion degrade the surfaces gradually. Contamination and loss of lubrication
accelerate all of these. Each defect, once it forms on a raceway or ball, produces
repetitive impacts as the rolling elements pass over it, and the repetition rate
of those impacts is the characteristic fault frequency that identifies which part
of the bearing is damaged.
