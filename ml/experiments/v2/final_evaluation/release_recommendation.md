# Phase 3C.7 Release Candidate Recommendation

## Stage 1
- **Policy Model:** `v2_stage1_full_15` (post-firewall audit) / `v2_stage1_flow_obs_9` (observed-flow alternative); Macro-F1 `0.9486` vs `0.925`.
- **Anomaly Guard:** Calibrated `0.5%` IsolationForest review threshold (`5.34` alerts / 1,000 allow flows vs `20.03` in v1).

## Stage 2
- **Primary Candidate:** `v2_stage2_B_tuned` (40 features, unified isotonic, `tau*=0.7`): Macro-F1 `0.5449` vs v1 `0.5218`, Normal FPR `0.1605` vs v1 `0.1651`, Binary Recall `0.954`.
- **Restricted-Feature Alternative:** `v2_stage2_E_tuned` (31 realistic flow features): Macro-F1 `0.5271`, Normal FPR `0.1395`.