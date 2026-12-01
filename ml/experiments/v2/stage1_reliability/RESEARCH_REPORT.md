# Phase 3C.6: Stage 1 Policy Realism & Isolation Forest Calibration Report

- **Dataset:** `ml/artifacts/uci_train.csv` (`45,736` rows, `43` `reset-both` rows)
- **Validation:** `5`-fold `StratifiedGroupKFold` grouped by 11 raw UCI features

## Policy Feature Comparison

| Config | Features | Accuracy | Macro-F1 | `reset-both` Recall | ECE |
| --- | --- | --- | --- | --- | --- |
| `A_full_15` | 15 | 0.9987 ± 0.0004 | 0.9320 ± 0.0336 | 0.6806 | 0.00102 |
| `B_no_nat_12` | 12 | 0.9987 ± 0.0005 | 0.9333 ± 0.0455 | 0.6806 | 0.00106 |
| `C_pre_decision_2` | 2 | 0.9597 ± 0.0028 | 0.8189 ± 0.0171 | 0.6028 | 0.00432 |
| `D_flow_observation_9` | 9 | 0.9986 ± 0.0005 | 0.9262 ± 0.0373 | 0.6583 | 0.00100 |