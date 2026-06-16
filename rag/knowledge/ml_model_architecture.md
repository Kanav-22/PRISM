# The Machine Learning Model

## Role of the Model in PRISM

PRISM uses a machine learning model alongside a physics-based analysis engine.
The two run independently and their results are compared. When they agree,
confidence in the diagnosis is higher. When they disagree, both results are shown
and the disagreement is flagged so the operator can investigate further. Neither
component is treated as infallible.

The physics engine computes fault frequencies from bearing geometry and matches
them against peaks in the measured spectrum. The model learns patterns directly
from vibration waveforms. Each approach has different strengths: the physics engine
is exact and auditable for known fault types, while the model can detect anomalies
that do not match any predefined frequency pattern.

## Input Representation

The model operates on windows of raw accelerometer time-series data. Each window
is a fixed number of samples at the model sampling rate of 51200 Hz. Using raw
waveforms preserves all temporal information and lets the model learn its own
internal representation, including high-frequency resonance patterns relevant to
bearing condition. The window size is a hyperparameter chosen by benchmark; a
window of 16384 samples at 51200 Hz spans about 0.32 seconds.

## Architecture: Why a Transformer Encoder

Three candidate architectures were benchmarked on the CWRU dataset under identical
cross-condition evaluation: a one-dimensional CNN (CNN1D), a Temporal Convolutional
Network (TCN), and a Transformer encoder. All three are registered behind a common
interface so the benchmark can swap them without changing the rest of the training
code.

The transformer achieved the highest mean macro-F1 of 0.945 on the CWRU
leave-one-load-out benchmark, compared to 0.943 for the CNN1D and 0.939 for the
TCN. The margin is small, reflecting that all three architectures are capable for
this task. The benchmark decides, so the transformer was selected and frozen as the
architecture.

The transformer encoder processes the input window through a stem that converts
the raw waveform into a sequence of tokens, then applies multi-head self-attention
layers. Positional encoding preserves the temporal order of the tokens. The stem
geometry caps the token sequence at 256 regardless of window size, keeping
attention computation tractable. The output is passed to three prediction heads.

## The Three Heads

The model has three output heads, each trained with a different target.

The class head produces a probability distribution over the fault classes defined
in the configuration: normal, inner race fault, outer race fault, and ball fault.
This is the primary diagnostic output.

The health head produces a scalar health index between 0 and 100. A value near 100
indicates a healthy bearing. The health index reflects how far the current state
is from the healthy class in the model's learned representation.

The anomaly head is a binary classifier that distinguishes normal from any fault,
regardless of fault type. This is particularly useful for datasets with limited
fault variety, because it frames the task as a detection problem rather than a
four-way classification.

## Two-Stage Training

Training has two stages to bridge the gap between public benchmark data and the
target deployment conditions.

Stage 1 is pretraining on the CWRU dataset. The Case Western Reserve University
bearing dataset is a widely used public benchmark containing accelerometer data
from bearings with seeded defects of four types recorded at four load levels and
a sampling rate of 48 kHz. The CWRU data is resampled to 51200 Hz to match the
model rate, then windowed and split by load level for cross-condition evaluation.
After Stage 1 the transformer reaches a held-out accuracy of about 0.906 and a
macro-F1 of 0.945, and the trained weights are saved as the pretrain checkpoint.

Stage 2 is transfer learning on the ZHT1 lab data. The pretrained encoder weights
are loaded and fine-tuned on the physics-labelled lab recordings. Only recordings
that have passed physics sign-off are used; the training gate checks the manifest
for confirmed labels before lifting. The lab dataset has two classes: healthy and
defective with outer-race fault.

## Cross-Condition Validation

A critical requirement for an honest evaluation is that the model is never tested
on conditions it has seen during training. PRISM uses leave-one-group-out cross-
validation at the recording level. For the CWRU dataset the group is load level:
the model trains on three load levels and is tested on the fourth, cycling through
all four. For the ZHT1 dataset the group is load condition. The reported metrics
come from these held-out conditions only.

## Class Mapping

The four fault classes are defined in the system configuration with consistent
integer indices. Normal is index 0, inner race fault is index 1, outer race fault
is index 2, and ball fault is index 3. The ZHT1 label map translates the manifest
health states to these indices: healthy maps to normal and defective outer-race
maps to outer race.

## Simulated Data Policy

Simulated recordings generated by the digital twin are strictly excluded from
model training. The datamodule checks both the filename pattern and the manifest
notes for simulation markers and drops any matching recordings before building
the training split. This ensures the model trains only on real physical measurements.
