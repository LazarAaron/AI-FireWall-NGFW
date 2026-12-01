# Phase 3D.1A: Final AI Reliability Audit

- **Frozen Checksums Verified:** `{'v2_stage1_full_15': True, 'v2_stage2_B_tuned': True}`
- **Stage 1 (`v2_stage1_full_15`):** Official test Macro-F1 `0.9486`, `reset-both` recall `0.7273` (8/11), `0.5%` IsolationForest `allow` FPR `0.534%` (`5.34/1,000` flows).
- **Stage 2 (`v2_stage2_B_tuned`):** Official test Macro-F1 `0.5449`, Accuracy `0.7853`, Binary Recall `0.9540`, Normal FPR `0.1605`, Binary ECE `0.09074`, Disagreement `0.0000`.
- **Top Confused Stage 2 Pairs:** See `confusion_analysis.csv` (`Normal -> Fuzzers`, `Exploits -> DoS`, `DoS -> Exploits`, `Fuzzers -> Normal`).
- **Confidence vs Error:** See `confidence_error_analysis.csv`.