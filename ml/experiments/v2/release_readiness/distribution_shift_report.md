# Phase 3D.1A: UNSW-NB15 Train-to-Test Distribution Shift Diagnostics

## 1. Class Prevalence Shift
- **Official Training (`175,341` rows):** Normal = `31.94%`, Attack = `68.06%`
- **Official Test (`82,332` rows):** Normal = `44.94%`, Attack = `55.06%`

## 2. Unseen Categorical Values in Official Test
- `proto`: `0` unseen values affecting `0` test rows (`[]`)
- `service`: `0` unseen values affecting `0` test rows
- `state`: `2` unseen values (`['acc', 'clo']`) affecting `5` test rows

## 3. Observed `sttl` Shift & Normal False-Positive Concentration
- **Train Normal top `sttl` values:** `{31: 39455, 254: 11230, 0: 2859, 62: 2167, 64: 181}` (`sttl=31` is `70.5%` of train Normal)
- **Test Normal True-Negative top `sttl` values:** `{31: 16702, 254: 10112, 62: 3127, 0: 987, 29: 50}`
- **Test Normal False-Positive (`5939` rows, FPR `16.05%`) top `sttl` values:** `{254: 4937, 62: 1002}`

## 4. Diagnostic Interpretation (Evidence vs. Hypothesis)
- **Observed Evidence:** On official test, Normal prevalence rises from `31.9%` to `44.9%`, and `ct_state_ttl`/`sttl` distributions in Normal test flows shift away from `sttl=31` toward `sttl=254`/`62` (values heavily associated with Attacks in UNSW-NB15 train). Mean `cal_attack_prob` on test Normal flows shifts upward, driving FPR from `4.23%` (training CV) to `16.05%` and binary ECE from `0.00138` to `0.09074`.
- **Operational Implication:** Training-derived isotonic calibration and `tau*=0.70` do not transfer unchanged under dataset shift; `Normal` predictions near the boundary should be surfaced with explicit uncertainty warnings rather than treated as calibrated cross-network confidence.