# XAI faithfulness evaluation (CWRU-pretrained transformer)

- 11 labelled CWRU recordings; occlusion bands=64, top-k=6

## Aggregate metrics

| Metric | Value | Reading |
|---|---|---|
| Model accuracy (eval set) | 1.000 | sanity |
| **Physics-agreement rate** | 0.545 | model class vs independent geometry physics |
| Comprehensiveness | 0.836 | prob drop when top-k bands removed (higher=better) |
| Sufficiency | 0.087 | prob drop keeping only top-k (lower=better) |
| Deletion AUC (ordered) | 0.160 | lower=faithful |
| Deletion AUC (random) | 0.697 | baseline |
| Faithfulness gap (random-ordered) | 0.538 | >0 = ranking is faithful |
| Stability (Spearman under noise) | 0.970 | 1.0=identical explanation |
| Sparsity (top-k importance mass) | 0.966 | concentrated attribution |
| Mean top attended freq | 2561 Hz | impact-excited resonance band |

## Per-recording

| File | True | Pred | Physics | Agree | Comp | Suff | delAUC ord/rnd | Stab |
|---|---|---|---|---|---|---|---|---|
| Normal_0.mat | normal | normal | normal | True | 0.995 | -0.003 | 0.01/0.54 | 1.00 |
| Normal_1.mat | normal | normal | normal | True | 0.996 | -0.000 | 0.03/0.92 | 1.00 |
| IR007_0.mat | inner_race | inner_race | inner_race | True | 0.025 | 0.987 | 0.92/0.92 | 0.98 |
| IR014_1.mat | inner_race | inner_race | normal | False | 0.990 | 0.001 | 0.07/0.78 | 0.99 |
| IR021_0.mat | inner_race | inner_race | inner_race | True | 0.996 | -0.002 | 0.02/1.00 | 0.92 |
| OR007@6_0.mat | outer_race | outer_race | outer_race | True | 0.230 | -0.000 | 0.61/0.67 | 0.93 |
| OR014@6_1.mat | outer_race | outer_race | normal | False | 0.971 | -0.015 | 0.02/0.62 | 0.98 |
| OR021@6_0.mat | outer_race | outer_race | outer_race | True | 0.995 | -0.002 | 0.01/0.38 | 0.98 |
| B007_0.mat | ball_fault | ball_fault | normal | False | 0.996 | -0.002 | 0.02/0.47 | 0.94 |
| B014_1.mat | ball_fault | ball_fault | normal | False | 0.999 | -0.000 | 0.02/0.40 | 0.96 |
| B021_0.mat | ball_fault | ball_fault | normal | False | 0.999 | -0.000 | 0.02/0.98 | 0.99 |