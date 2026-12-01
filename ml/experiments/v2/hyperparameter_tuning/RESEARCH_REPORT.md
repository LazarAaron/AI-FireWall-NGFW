# Phase 3C.5: Focused LightGBM Hyperparameter Optimization Report

- **Mode:** `full_5fold_tuning` (`16` B trials, `6` E trials on inner dev split; `5`-fold outer confirmation)

| Candidate | Macro-F1 | Accuracy | Raw FPR | Latency (ms/row) | Size (MB) |
| --- | --- | --- | --- | --- | --- |
| `B_baseline` | 0.6466 ± 0.0021 | 0.8183 | 0.1083 | 0.0410 | 8.46 |
| `B_tuned` | 0.6552 ± 0.0043 | 0.8154 | 0.1197 | 0.0632 | 16.39 |
| `E_baseline` | 0.6208 ± 0.0084 | 0.8135 | 0.1112 | 0.0396 | 8.45 |
| `E_tuned` | 0.6331 ± 0.0104 | 0.8124 | 0.1175 | 0.0425 | 12.79 |