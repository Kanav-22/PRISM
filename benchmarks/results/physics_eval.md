# Physics-expert evaluation (independent, on labelled CWRU)

- 40 CWRU recordings; geometry-derived combs vs envelope spectrum

## Classification metrics

| Metric | Value |
|---|---|
| Accuracy | 0.550 |
| Balanced accuracy | 0.625 |
| Macro-F1 | 0.504 |
| Weighted-F1 | 0.543 |
| Cohen kappa | 0.444 |
| MCC | 0.550 |
| Detection sensitivity (fault recall) | 0.500 |
| Detection specificity (healthy recall) | 1.000 |
| Mean fault-freq localization error | 1.44 Hz |

## Confusion matrix (rows=true, cols=physics)

| true \\ pred | normal | inner_race | outer_race | ball_fault |
|---|---|---|---|---|
| normal | 4 | 0 | 0 | 0 |
| inner_race | 2 | 10 | 0 | 0 |
| outer_race | 4 | 0 | 8 | 0 |
| ball_fault | 12 | 0 | 0 | 0 |

## Per-class
| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| normal | 0.182 | 1.000 | 0.308 | 4 |
| inner_race | 1.000 | 0.833 | 0.909 | 12 |
| outer_race | 1.000 | 0.667 | 0.800 | 12 |
| ball_fault | 0.000 | 0.000 | 0.000 | 12 |