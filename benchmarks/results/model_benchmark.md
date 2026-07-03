# Model benchmark - cross-condition (leave-one-load-out) CWRU

- **Protocol**: leave-one-load-out over loads ['0', '1', '2', '3'] (no operating condition seen in training; no window leakage)
- **Data**: 2139 windows of 16384 samples @ resampled fs; classes ['normal', 'inner_race', 'outer_race', 'ball_fault']
- **Deep**: raw waveform; **Classical**: 37-d hand-crafted bearing features (same windows)
- **Predictions pooled across all held-out folds**, then scored.

## Headline table (sorted by mean held-out macro-F1)

| Model | Family | Acc | Bal.Acc | Macro-F1 | Wtd-F1 | Kappa | MCC | ROC-AUC | LogLoss | Train s | Infer ms/1k | Params |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cnn1d | deep | 0.949 | 0.957 | 0.958 | 0.949 | 0.929 | 0.929 | 0.993 | 0.220 | 74.0 | 256.71 | 144598 |
| transformer | deep | 0.944 | 0.953 | 0.954 | 0.944 | 0.922 | 0.922 | 0.995 | 0.135 | 144.8 | 428.79 | 415494 |
| xgboost | classical | 0.947 | 0.955 | 0.934 | 0.947 | 0.927 | 0.928 | 0.996 | 0.203 | 86.0 | 20.59 | - |
| extra_trees | classical | 0.951 | 0.958 | 0.938 | 0.951 | 0.932 | 0.935 | 0.998 | 0.175 | 82.1 | 743.70 | - |
| random_forest | classical | 0.949 | 0.955 | 0.935 | 0.949 | 0.929 | 0.931 | 0.997 | 0.192 | 83.4 | 691.66 | - |
| gradient_boosting | classical | 0.948 | 0.933 | 0.934 | 0.947 | 0.927 | 0.928 | 0.985 | 0.344 | 145.0 | 26.87 | - |
| mlp_sklearn | classical | 0.884 | 0.878 | 0.868 | 0.882 | 0.839 | 0.844 | 0.985 | 0.551 | 142.6 | 24.33 | - |
| knn | classical | 0.845 | 0.870 | 0.850 | 0.845 | 0.786 | 0.789 | 0.949 | 2.550 | 77.6 | 2441.87 | - |
| logistic_reg | classical | 0.858 | 0.850 | 0.850 | 0.858 | 0.803 | 0.804 | 0.975 | 0.434 | 78.1 | 5.05 | - |
| svm_rbf | classical | 0.885 | 0.854 | 0.855 | 0.883 | 0.840 | 0.843 | 0.990 | 0.314 | 79.0 | 118.86 | - |
| tcn | deep | 0.849 | 0.851 | 0.841 | 0.849 | 0.791 | 0.791 | 0.979 | 0.429 | 269.0 | 613.52 | 143926 |
| dummy_mostfreq | classical | 0.292 | 0.242 | 0.148 | 0.178 | -0.014 | -0.024 | 0.494 | 25.512 | 77.6 | 2.72 | - |

## Per-class F1 (pooled)

| Model | normal | inner_race | outer_race | ball_fault |
|---|---|---|---|---|
| cnn1d | 1.000 | 0.987 | 0.927 | 0.917 |
| transformer | 1.000 | 0.969 | 0.937 | 0.909 |
| xgboost | 0.871 | 0.919 | 0.981 | 0.965 |
| extra_trees | 0.873 | 0.912 | 0.995 | 0.970 |
| random_forest | 0.868 | 0.912 | 0.991 | 0.969 |
| gradient_boosting | 0.871 | 0.910 | 0.989 | 0.965 |
| mlp_sklearn | 0.799 | 0.842 | 0.936 | 0.895 |
| knn | 0.874 | 0.832 | 0.884 | 0.809 |
| logistic_reg | 0.807 | 0.860 | 0.876 | 0.855 |
| svm_rbf | 0.712 | 0.867 | 0.911 | 0.929 |
| tcn | 0.798 | 0.902 | 0.837 | 0.827 |
| dummy_mostfreq | 0.000 | 0.148 | 0.445 | 0.000 |