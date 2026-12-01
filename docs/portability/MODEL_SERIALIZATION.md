# Model Serialization & Parity (`Phase 4A`)

## Portable Stage 1 Bundle (`v2_stage1_full_15_portable`)
- `xgb_classifier.json`: Exported via `XGBClassifier.save_model()` with `device="cpu"`.
- `iforest.joblib`: Fitted `IsolationForest` outlier detector (pure CPU scikit-learn).
- `metadata.json`: Preserves exact `feature_names` (15), `class_names` (`['allow', 'deny', 'drop', 'reset-both']`), `if_thresholds` (`0.005`), and `recommended_if_tail`.

## Measured Parity vs. Original `v2_stage1_full_15.joblib` (50 Stage 1 Flows)
- Predicted class agreement: `50 / 50` (`100%`)
- Max probability difference: `0.00e+00`
- Max IsolationForest score difference: `0.00e+00`
- Max SHAP attribution difference: `0.00e+00`

The original `v2_stage1_full_15.joblib` and `v2_stage2_B_tuned.joblib` files and SHA-256 checksums were not modified.
