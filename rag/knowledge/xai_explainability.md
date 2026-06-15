# Explainability and the XAI Layer

## Why Explainability Matters in Diagnostic Systems

A diagnostic system that produces a verdict without explanation is difficult to
trust and act on. A maintenance engineer who sees "bearing fault detected" but
cannot verify why the system reached that conclusion has no basis for deciding
whether to shut down the machine, schedule a repair, or investigate further.
Explainability closes this gap by showing which evidence drove the diagnosis,
allowing a domain expert to agree, disagree, or flag the result for further review.

PRISM provides four complementary explainability outputs: frequency-band occlusion
attribution, SHAP analysis over frequency bands, counterfactual analysis, and a
model-versus-physics agreement check. Together they show what the model attended
to, which frequency regions were most important, what the signal would need to
look like to change the verdict, and whether the model and the independent physics
analysis point to the same conclusion.

## Frequency-Band Occlusion Attribution

Occlusion attribution answers the question: which frequency bands drove the model's
prediction? The method works by systematically zeroing out or masking one frequency
band at a time in the input spectrum and measuring how much the model's confidence
in its predicted class changes. A band whose removal causes a large drop in
confidence was important to the prediction. A band whose removal has little effect
was not.

The output is a bar chart or ranked list of frequency bands ordered by their
importance to the current prediction. On the CWRU dataset the transformer
consistently identifies the 2.5 to 5 kHz impact-excited resonance band as the
most important region for bearing fault detection, which aligns with what envelope
analysis also targets.

## SHAP Analysis

SHAP (SHapley Additive exPlanations) is a game-theoretic framework for attributing
a model's prediction to its input features. In PRISM the features are frequency
bands derived from the input waveform. Each band receives a SHAP value that
represents how much it contributed to pushing the prediction toward or away from
the predicted class, relative to the average prediction over the dataset.

Positive SHAP values indicate that the energy in that band made the model more
confident in the predicted class. Negative values indicate that the band content
pushed the prediction away from that class. The sum of all SHAP values equals the
difference between the actual model output and the average output, making the
attribution additive and complete.

PRISM uses Kernel SHAP, a model-agnostic implementation that treats the model as
a black box and estimates SHAP values by sampling perturbations of the input.

## Counterfactual Analysis

A counterfactual asks: what is the smallest change to the input that would flip the
model's prediction to a different class, specifically to healthy? The counterfactual
analysis in PRISM uses a gradient-based search that perturbs the input waveform in
the direction that most efficiently moves the model's output toward the healthy
class, subject to a constraint that the change remains small in a defined sense.

The result is expressed as the relative L2 change required: a small percentage
means the current signal is close to what the model considers healthy, suggesting
an incipient or marginal fault. A large percentage means the signal is far from
healthy, consistent with a well-developed fault. This gives an intuitive sense of
fault severity from the model's perspective, complementing the health index.

## Model-versus-Physics Agreement Check

The agreement check compares the model's predicted fault class with the independent
evidence from the physics engine's envelope spectrum analysis. The physics evidence
is computed from the geometry-derived fault-frequency combs applied to the envelope
spectrum, entirely independently of the model, so the comparison is non-circular.

The result is displayed as AGREE or DISAGREE. An AGREE result means the model's
top predicted class corresponds to the same bearing condition that the physics
engine identified from the envelope spectrum. A DISAGREE result means they point
to different conditions, and both findings are shown so the operator can decide
which to act on or whether to investigate further.

On the CWRU dataset the agreement check produces clean AGREE results on
well-developed inner-race and outer-race faults where the envelope spectrum shows
clear harmonic series. It surfaces honest DISAGREE on the ball-fault condition,
where the envelope evidence is weaker and the model may be responding to content
that the physics engine cannot confirm from the envelope alone.

## How the XAI Outputs Are Used Together

The four XAI outputs are designed to be read together. Occlusion attribution and
SHAP identify which frequency regions matter. The counterfactual quantifies how
far the current state is from healthy. The agreement check connects the model's
learned representation back to the physically interpretable fault frequencies.

A typical interpretation workflow in the Expert view would be: check the agreement
result first to see whether the model and physics are aligned, then look at the
attribution to confirm the model is attending to the resonance band rather than
noise, then read the counterfactual percentage as a rough severity indicator.

## Limitations of the XAI Layer

Occlusion attribution and SHAP are post-hoc explanations of a trained model. They
describe what the model did, not why the fault produces the pattern it does. They
are sensitive to the training distribution and may not generalize to conditions
very different from the training data.

Counterfactual analysis finds the smallest input change that flips the prediction,
but the perturbed signal may not correspond to any physically realizable bearing
condition. The counterfactual percentage is a relative measure of model confidence
margin, not a direct measurement of fault severity.

The agreement check is informative but not definitive. A DISAGREE result does not
necessarily mean one of the two is wrong; it may mean the fault is in a transition
state, or that the recording conditions make one analysis less reliable than usual.
All four outputs are evidence to inform a human decision, not automated verdicts.
