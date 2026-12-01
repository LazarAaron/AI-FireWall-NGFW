# Phase 3C.3: Unified Stage 2 Decision Reliability Report

- **Mode:** `full_nested_group_cv` (`5` outer group-aware folds, inner 3-fold group split for calibration & threshold `tau*`)
- **Runtime:** `172.79s`

## Strategy Comparison

| Strategy | Mean τ | Normal FPR | Attack Recall | Binary Prec | Macro-F1 | Accuracy | Disagreement | Binary ECE |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `A_independent` | 0.5 | 0.0472 | 0.9508 | 0.9772 | 0.6446 | 0.8172 | 0.0464 | 0.02152 |
| `B_hierarchical_uncalibrated_tau_star` | 0.54 | 0.0399 | 0.9428 | 0.9805 | 0.6289 | 0.8114 | 0.0000 | 0.02152 |
| `B_hierarchical_isotonic_tau_star` | 0.7 | 0.0362 | 0.9376 | 0.9822 | 0.6258 | 0.8093 | 0.0000 | 0.00210 |
| `C_unified_uncalibrated_tau_star` | 0.77 | 0.0436 | 0.9481 | 0.9789 | 0.6338 | 0.8145 | 0.0000 | 0.01269 |
| `C_unified_isotonic_tau_star` | 0.69 | 0.0414 | 0.9459 | 0.9799 | 0.6330 | 0.8138 | 0.0000 | 0.00295 |
| `C_unified_uncalibrated_0.50` | 0.5 | 0.1132 | 0.9865 | 0.9489 | 0.6454 | 0.8168 | 0.0000 | 0.01269 |