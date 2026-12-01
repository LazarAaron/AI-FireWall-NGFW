# Datasets, model selection and evaluation integrity

[README](../../README.md) · [Architecture](../architecture/SYSTEM_ARCHITECTURE.md)

## Dataset sources

| Stage | Source | Purpose |
|---|---|---|
| 1 | [UCI Internet Firewall Data, ID 542](https://archive.ics.uci.edu/dataset/542/internet+firewall+data) | Historical firewall actions: `allow`, `deny`, `drop`, `reset-both`. Original dataset contains 65,532 records and 12 columns including target. |
| 2 | [UNSW-NB15](https://research.unsw.edu.au/projects/unsw-nb15-dataset) | Normal and nine attack families; standard 175,341-row train and 82,332-row test partitions. |

These are **not merged**. Stage 1 labels mean firewall actions; Stage 2 labels mean attack families, which are different tasks. Dataset use/redistribution must respect source terms.

## Final frozen models

### Stage 1 v2

- Portable CPU XGBoost native JSON policy model, Isolation Forest companion, metadata/feature schema and verified SHA-256 manifest.
- Multiclass policy predictions with SHAP-based factors and an allow-only anomaly-review mechanism calibrated at a conservative 0.5% empirical threshold.
- **Historical audit, not proven predecision policy enforcement:** Stage 1 includes post-NAT/outcome-related fields.

**Frozen official-test summary**: accuracy **0.9989**, macro-F1 **0.9486**, `reset-both` recall **0.7273**. Reported allow anomaly-review alert rate **5.34/1000**. A conservative anomaly flag does not prove maliciousness or detection of previously unseen attacks.

### Stage 2 v2

- Frozen `v2_stage2_B_tuned` LightGBM model using **40 selected features**, with the full **42-feature** API input compatibility layer.
- Calibrated attack score `P(Attack) = 1 - P(Normal)` and **frozen decision threshold 0.70**. The single decision policy avoids contradictory binary-vs-family classifications by construction.
- SHAP contributions and suggested human-reviewed mitigation actions.

**Frozen official-test summary**: accuracy **0.7853**, macro-F1 **0.5449**, attack recall **0.9540**, Normal FPR **0.1605**, binary ECE **0.09074**. Analysis and Backdoor family-level discrimination is weak; the model is not a production-ready high-confidence detector on arbitrary networks.

**Important transfer failure:** training-fold FPR around ~4% was not preserved on the official test split (~16.05%). TTL distribution shift is a documented contributing factor. Never claim validated cross-network generalization.

## Provenance, parity and reproducibility

- Production model assets and manifest reside under `ml/experiments/v2/final_evaluation/` (do not edit SHA-256 digests to conceal changes).
- Use `scripts/check_environment.py` and `scripts/verify_portability.py` to validate dependencies, hashes and representative frozen inference fixtures.
- The latest reported fixture check returned **Stage1=allow** and **Stage2=DoS**, `p_atk=0.9981` on the original Windows development machine. This is a **smoke fixture**, not a new benchmark.
- Preserve underlying frozen official-test metric files (`final_stage1_metrics.json`, `final_stage2_metrics.json`) and research analyses. Do not score synthetic demo traffic as a new official test set.
- v1 `.joblib` models were retained for comparison but may not be portable across OS/python/runtime versions; portable v2 is the recommended deployment path.
- Never retrain or adjust thresholds using the official test split after release.

## Model limitations and interpretation

1. Stage 1 result may be strongly informed by features known **after** the original firewall decision.
2. Outlier flags are *review requests*, not ground truth for malware or zero-day attacks.
3. Stage 2 has material normal-traffic false positives and class-specific weakness.
4. SHAP values summarize how the model used recorded features; they do not establish causation or threat intent.
5. Advisory mitigation text is **not executed**.

See [Known limitations](../release/KNOWN_LIMITATIONS.md).
