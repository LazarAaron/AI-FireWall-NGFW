# Stage 2 Class-Weight Optimization Report (UNSW-NB15 Training-Only 5-Fold Group CV)

- **Dataset:** UNSW-NB15 official training partition (`175,341` rows, `101,040` unique feature groups)
- **Validation:** `StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42)` (zero group overlap)
- **Provisional Champion (Training CV Only):** `power_0.50` (Macro-F1 = `0.6447 ± 0.0054`, Normal FPR = `0.1095 ± 0.0026`)

## Strategy Comparison (Mean ± SD Across Folds)

| Strategy | Accuracy | Macro-F1 | Weighted-F1 | Macro Prec | Macro Rec | Normal FPR | OvR PR-AUC | ECE | Train (s) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `default` | 0.7892 ± 0.0075 | 0.5128 ± 0.0099 | 0.7797 ± 0.0059 | 0.5224 | 0.5330 | 0.1066 ± 0.0073 | 0.4566 | 0.0887 | 60.4 |
| `balanced` | 0.7827 ± 0.0022 | 0.6260 ± 0.0062 | 0.8096 ± 0.0017 | 0.6230 | 0.6911 | 0.1393 ± 0.0025 | 0.6771 | 0.0431 | 59.0 |
| `power_0.25` | 0.7807 ± 0.0138 | 0.5312 ± 0.0246 | 0.7811 ± 0.0133 | 0.5290 | 0.5535 | 0.1230 ± 0.0058 | 0.4518 | 0.1023 | 63.0 |
| `power_0.50` | 0.8172 ± 0.0013 | 0.6447 ± 0.0054 | 0.8263 ± 0.0006 | 0.6717 | 0.6571 | 0.1095 ± 0.0026 | 0.6822 | 0.0116 | 60.7 |
| `power_0.75` | 0.8077 ± 0.0018 | 0.6406 ± 0.0060 | 0.8204 ± 0.0014 | 0.6503 | 0.6710 | 0.1245 ± 0.0042 | 0.6813 | 0.0183 | 62.2 |

> **Note:** Historical v1 official-test Macro-F1 (`0.5218`) is not directly comparable to these training-only group-CV scores. The official UNSW-NB15 test partition was not touched.