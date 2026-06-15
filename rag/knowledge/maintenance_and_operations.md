# Maintenance and Operations

## Condition-Based and Predictive Maintenance

Traditional time-based maintenance replaces or services components at fixed
intervals regardless of their actual condition. This is safe but wasteful: a
bearing that is still healthy at its replacement interval is discarded
unnecessarily, while a bearing that develops a fault early may fail before the
scheduled service.

Condition-based maintenance (CBM) replaces or services a component when its
measured condition indicates it is needed. Vibration monitoring is the primary
CBM technique for rotating machinery bearings. A component is serviced when
its vibration signature shows a confirmed fault or when overall severity reaches
an unacceptable level, not on a fixed calendar.

Predictive maintenance extends CBM by estimating remaining useful life from
condition trends, allowing maintenance to be scheduled at the optimal time before
failure. PRISM supports the trend-over-time view in the Monitor console, which
shows the health index over time and allows the operator to observe whether
condition is stable, slowly degrading, or deteriorating rapidly.

## Recommended Actions by Fault Type and Severity

For a healthy bearing with no fault confirmed and ISO zone A or B, no action is
required. Continue monitoring at the normal interval.

For a healthy bearing in ISO zone C with no fault confirmed, investigate the
source of elevated vibration. Common causes are misalignment, unbalance, or
mechanical looseness. Increase monitoring frequency and plan corrective action.

For a confirmed outer-race fault (BPFO harmonics confirmed), the recommended
actions depend on severity. At early-stage fault with health index above 60 and
ISO zone A or B, increase monitoring frequency and log the finding. At moderate
severity with health index 40 to 60 or ISO zone C, plan bearing replacement at
the next convenient opportunity and monitor closely. At severe fault with health
index below 40 or ISO zone D, consider immediate shutdown and bearing replacement.

For a confirmed inner-race fault (BPFI harmonics with shaft-rate sidebands), the
progression can be faster than outer-race faults because the defect cycles through
the load zone with every shaft revolution. Take the same severity-based actions
as for outer-race but with shorter intervals between monitoring checks.

For a confirmed ball fault (BSF energy confirmed), the signature can be variable
and the fault may progress more slowly or more erratically. Monitor closely and
trend the health index. Ball faults that are confirmed consistently across multiple
recordings warrant planning for replacement.

For a cage fault indicated by FTF energy, the bearing is at risk of sudden failure
from cage fracture. Treat as high urgency regardless of health index.

## Lubrication

Inadequate lubrication is one of the most common causes of premature bearing
failure. The lubricant film between the rolling elements and the raceways prevents
metal-to-metal contact and removes heat. When the film breaks down, surface
fatigue accelerates rapidly.

For grease-lubricated bearings, the grease degrades over time through mechanical
working and oxidation, and its base oil separates. Re-greasing intervals depend
on bearing size, speed, temperature, and contamination exposure. Over-greasing is
also harmful: excess grease causes churning that raises temperature and accelerates
degradation. The correct procedure is to add a small amount of fresh grease while
the machine is running, allowing the excess to purge through a grease relief or
drain plug if fitted.

Contamination of the lubricant with water, dust, or abrasive particles accelerates
wear and fatigue. Seals and shields on the bearing prevent contamination ingress.
The SKF 6203-2RS variant has contact rubber seals on both sides for contamination
protection.

## Bearing Installation and Removal Best Practices

Bearing damage during installation is a common cause of premature failure. The
most important rules are to apply the mounting force only to the ring being fitted
(never transmit force through the rolling elements), to heat the bearing uniformly
if interference fitting onto a shaft (induction heaters are preferred over open
flame), and to verify that the bearing seats cleanly and fully without tilting.

For removal, use a proper puller that applies force to the inner ring rather than
to the shaft end or outer ring.

Handling bearings without gloves introduces contamination from skin oils and
salts. Bearings should be kept in their packaging until immediately before
installation and stored in a clean, dry environment.

## Root-Cause Analysis

When a bearing fails prematurely, the failure mode on the removed bearing reveals
the root cause. Spalling concentrated in one zone of the outer race indicates
normal fatigue from radial loading. Spalling on both the inner and outer race
suggests overloading or misalignment. Corrosion pitting indicates contamination
with water or aggressive chemicals. Fluting (regularly spaced grooves around the
raceway) indicates electrical current passage. Brinelling (local indentations)
indicates static overload or installation damage.

PRISM's diagnosis history provides a record of the condition trend up to failure,
which can be used alongside the physical failure analysis to understand when and
how rapidly the fault developed.

## Trending and Remaining Useful Life

A single diagnosis gives a snapshot of current condition. Trending the health index
and vibration severity over multiple diagnoses gives a rate of degradation. A
bearing whose health index drops from 80 to 70 over one week and from 70 to 55
over the next week is degrading at an accelerating rate and warrants urgent
attention. A bearing whose health index has been stable at 65 for a month may have
reached a plateau and pose less immediate risk.

## Monitoring Interval Guidance

For healthy machines in zone A or B, monthly or quarterly monitoring checks are
typical for non-critical equipment. Critical machines are monitored more
frequently, sometimes continuously.

When a fault is confirmed, monitoring frequency should increase to weekly or daily
to track the rate of progression. As severity approaches zone C or D, continuous
monitoring via the live watcher mode is appropriate.
