# Phase 3C.4: Stage 2 Feature Ablation & Generalization Report

- **Mode:** `full_5fold_ablation` (`5` group-aware folds grouped by complete 42-feature vector)
- **Total Runtime:** `687.8s`

## Raw Multiclass Ablation (`power_0.50`)

| Config | Features | Accuracy | Macro-F1 | Normal FPR | Latency (ms/row) | Size (MB) |
| --- | --- | --- | --- | --- | --- | --- |
| `A_full_42` | 42 | 0.8172 ± 0.0013 | 0.6447 ± 0.0054 | 0.1095 | 0.0399 | 8.46 |
| `B_no_tcp_seq_40` | 40 | 0.8183 ± 0.0012 | 0.6466 ± 0.0021 | 0.1083 | 0.0421 | 8.46 |
| `C_no_ttl_39` | 39 | 0.8154 ± 0.0010 | 0.6311 ± 0.0077 | 0.1098 | 0.0420 | 8.46 |
| `D_no_seq_no_ttl_37` | 37 | 0.8165 ± 0.0017 | 0.6381 ± 0.0079 | 0.1087 | 0.0425 | 8.46 |
| `E_realistic_flow_31` | 31 | 0.8135 ± 0.0017 | 0.6208 ± 0.0084 | 0.1112 | 0.0403 | 8.45 |