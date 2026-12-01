"""
Phase 3C.7: Locked Official-Test Evaluation and Release Candidate Selection.

1. Freezes Stage 1 and Stage 2 candidate configurations BEFORE touching official test sets.
2. Fits v2 candidates strictly on official training partitions (with training-only OOF
   isotonic calibration and threshold tau* selection).
3. Saves frozen v2 candidate bundles under ml/experiments/v2/final_evaluation/candidate_models/
   (never modifying ml/artifacts/*.joblib).
4. Evaluates v1 baselines and v2 candidates once on the untouched official UCI and
   UNSW-NB15 test sets, including paired error/McNemar comparisons, calibration,
   model sizes, and single-flow latencies.
"""

import json
import time
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.preprocessing import LabelEncoder
from sklearn.utils.class_weight import compute_sample_weight
from xgboost import XGBClassifier

from ml.experiments.v2.decision_reliability import (
    apply_binary_calibrator,
    compute_binary_ece,
    fit_binary_calibrator,
    gated_multiclass_predict,
    select_threshold_on_inner,
)
from ml.experiments.v2.feature_ablation import build_feature_configurations
from ml.experiments.v2.hyperparameter_tuning import BASELINE_PARAMS, build_tuned_pipeline
from ml.experiments.v2.manifest import (
    ARTIFACTS_DIR,
    RAW_DIR,
    V2_DIR,
    build_group_cv_splits,
    get_library_versions,
    load_unsw_train_only,
    sha256_file,
)
from ml.experiments.v2.metrics_eval import compute_ece, evaluate_multiclass_predictions
from ml.experiments.v2.run_stage2_experiments import compute_power_class_weights
from ml.experiments.v2.stage1_reliability import (
    POLICY_CONFIGS,
    fit_iforest_and_thresholds,
)


OUT_DIR = V2_DIR / "final_evaluation"
CAND_DIR = OUT_DIR / "candidate_models"
TUNED_PARAMS_PATH = V2_DIR / "hyperparameter_tuning" / "selected_parameters.json"


def _load_unsw_official_test(feature_cols: list[str]) -> pd.DataFrame:
    """Load ONLY the official UNSW-NB15 test partition (82,332 rows) via swap-guard."""
    p1 = RAW_DIR / "UNSW_NB15_training-set.csv"
    p2 = RAW_DIR / "UNSW_NB15_testing-set.csv"
    with open(p1, "rb") as f1, open(p2, "rb") as f2:
        c1, c2 = sum(1 for _ in f1), sum(1 for _ in f2)
    test_path = p1 if c1 < c2 else p2
    df = pd.read_csv(test_path)
    df.columns = df.columns.str.strip()
    if "id" in df.columns:
        df = df.drop(columns=["id"])
    for col in ("proto", "service", "state"):
        df[col] = df[col].astype(str).str.strip().str.lower()
    df["service"] = df["service"].replace("-", "unknown")
    df["attack_cat"] = df["attack_cat"].astype(str).str.strip()
    df["label"] = df["label"].astype(int)
    return df


def _mcnemar_summary(y_true: np.ndarray, pred_a: np.ndarray, pred_b: np.ndarray) -> dict[str, Any]:
    """Compute paired error counts and exact/chi-square McNemar statistic."""
    correct_a = pred_a == y_true
    correct_b = pred_b == y_true
    n_01 = int(np.sum(~correct_a & correct_b))  # A wrong, B right
    n_10 = int(np.sum(correct_a & ~correct_b))  # A right, B wrong
    n_discord = n_01 + n_10
    chi2 = ((abs(n_01 - n_10) - 1) ** 2 / n_discord) if n_discord > 0 else 0.0
    return {
        "errors_a": int(np.sum(~correct_a)),
        "errors_b": int(np.sum(~correct_b)),
        "a_wrong_b_right": n_01,
        "a_right_b_wrong": n_10,
        "mcnemar_chi2_cc": round(float(chi2), 4),
        "note": "Test rows include duplicate/related flows; McNemar assumes independence and is reported alongside raw error counts.",
    }


def _measure_single_row_latency(fn, df_rows: pd.DataFrame, n_samples: int = 200) -> float:
    """Measure average single-row inference latency in milliseconds."""
    n = min(n_samples, len(df_rows))
    t0 = time.perf_counter()
    for i in range(n):
        fn(df_rows.iloc[[i]])
    return round(((time.perf_counter() - t0) / n) * 1000.0, 4)


def run_locked_evaluation() -> dict[str, Any]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    CAND_DIR.mkdir(parents=True, exist_ok=True)

    # Verify v1 baseline hashes first
    bm = json.loads((V2_DIR / "baseline_manifest.json").read_text(encoding="utf-8"))
    for fname, info in bm["v1_artifacts"].items():
        if sha256_file(ARTIFACTS_DIR / fname) != info["sha256"]:
            raise RuntimeError(f"v1 baseline artifact modified: {fname}")

    tuned_params_file = json.loads(TUNED_PARAMS_PATH.read_text(encoding="utf-8"))
    b_tuned_params = tuned_params_file["B_tuned"]
    e_tuned_params = tuned_params_file["E_tuned"]

    # ------------------------------------------------------------------
    # TASK 1: Freeze Evaluation Plan BEFORE touching test sets
    # ------------------------------------------------------------------
    _, all_42_features = load_unsw_train_only()
    s2_configs = build_feature_configurations(all_42_features)

    locked_plan = {
        "phase": "3C.7 Locked Official-Test Evaluation",
        "acceptance_criteria": {
            "stage1": ["Macro-F1", "reset-both recall", "allow anomaly FPR <= 0.6%", "feature realism"],
            "stage2": ["Macro-F1", "Normal FPR <= 5%", "Binary attack recall >= 92%", "Binary ECE", "Analysis/Backdoor/DoS F1", "latency & size"],
        },
        "stage1_candidates": {
            "v1_stage1_baseline": {"artifact": "ml/artifacts/stage1_policy_model.joblib + stage1_anomaly_guard.joblib", "n_features": 15, "if_tail": 0.020},
            "v2_stage1_full_15": {"features": POLICY_CONFIGS["A_full_15"]["features"], "if_tail": 0.005},
            "v2_stage1_no_nat_12": {"features": POLICY_CONFIGS["B_no_nat_12"]["features"], "if_tail": 0.005},
            "v2_stage1_flow_obs_9": {"features": POLICY_CONFIGS["D_flow_observation_9"]["features"], "if_tail": 0.005},
        },
        "stage2_candidates": {
            "v1_stage2_baseline": {"artifact": "ml/artifacts/stage2_binary_model.joblib + stage2_multiclass_model.joblib", "n_features": 42, "policy": "A_independent"},
            "v2_stage2_B_baseline": {"features": s2_configs["B_no_tcp_seq_40"]["retained_features"], "params": BASELINE_PARAMS, "policy": "C_unified_isotonic"},
            "v2_stage2_B_tuned": {"features": s2_configs["B_no_tcp_seq_40"]["retained_features"], "params": b_tuned_params, "policy": "C_unified_isotonic"},
            "v2_stage2_E_tuned": {"features": s2_configs["E_realistic_flow_31"]["retained_features"], "params": e_tuned_params, "policy": "C_unified_isotonic"},
        },
        "library_versions": get_library_versions(),
    }
    (OUT_DIR / "locked_evaluation_plan.json").write_text(json.dumps(locked_plan, indent=2), encoding="utf-8")

    # ------------------------------------------------------------------
    # TASK 3: Refit Selected v2 Candidates on Training Partitions ONLY
    # ------------------------------------------------------------------
    uci_train = pd.read_csv(ARTIFACTS_DIR / "uci_train.csv")
    le_s1 = LabelEncoder()
    y_s1_tr = le_s1.fit_transform(uci_train["action"])
    s1_classes = list(le_s1.classes_)
    s1_weights = compute_sample_weight("balanced", y_s1_tr)

    v2_s1_bundles: dict[str, dict[str, Any]] = {}
    cand_manifest: dict[str, Any] = {}

    for name, cfg_key in (
        ("v2_stage1_full_15", "A_full_15"),
        ("v2_stage1_no_nat_12", "B_no_nat_12"),
        ("v2_stage1_flow_obs_9", "D_flow_observation_9"),
    ):
        feats = POLICY_CONFIGS[cfg_key]["features"]
        clf = XGBClassifier(
            n_estimators=100, learning_rate=0.1, max_depth=6,
            random_state=42, n_jobs=-1, eval_metric="mlogloss",
        )
        clf.fit(uci_train[feats], y_s1_tr, sample_weight=s1_weights)
        X_tr_allow = uci_train.loc[uci_train["action"] == "allow", feats]
        iso, thresh_map = fit_iforest_and_thresholds(X_tr_allow, [0.005, 0.020], random_state=42)

        bundle = {
            "classifier": clf,
            "label_encoder": le_s1,
            "feature_names": feats,
            "class_names": s1_classes,
            "iforest": iso,
            "if_thresholds": thresh_map,
            "recommended_if_tail": 0.005,
        }
        out_path = CAND_DIR / f"{name}.joblib"
        joblib.dump(bundle, out_path)
        v2_s1_bundles[name] = bundle
        cand_manifest[name] = {"path": str(out_path), "size_bytes": out_path.stat().st_size, "sha256": sha256_file(out_path), "n_features": len(feats)}

    # Refit Stage 2 candidates on UNSW-NB15 training partition (175,341 rows)
    unsw_train, _ = load_unsw_train_only()
    group_ids, s2_splits, _ = build_group_cv_splits(unsw_train, all_42_features, n_splits=5, random_state=42)
    s2_classes = sorted(unsw_train["attack_cat"].unique().tolist())
    s2_normal_idx = s2_classes.index("Normal")
    y_s2_mc_tr = unsw_train["attack_cat"].to_numpy()
    y_s2_bin_tr = unsw_train["label"].to_numpy()

    v2_s2_bundles: dict[str, dict[str, Any]] = {}
    for name, cfg_key, params in (
        ("v2_stage2_B_baseline", "B_no_tcp_seq_40", BASELINE_PARAMS),
        ("v2_stage2_B_tuned", "B_no_tcp_seq_40", b_tuned_params),
        ("v2_stage2_E_tuned", "E_realistic_flow_31", e_tuned_params),
    ):
        print(f"[Phase 3C.7] Fitting {name} (training OOF calibration + full train refit)...", flush=True)
        cfg = s2_configs[cfg_key]
        feats = cfg["retained_features"]
        cat_cols = cfg["categorical_features"]
        num_cols = cfg["numeric_features"]
        X_tr_sub = unsw_train[feats]

        # 5-fold group OOF on training data ONLY for isotonic calibrator + tau*
        oof_p_uni = np.zeros(len(unsw_train), dtype=float)
        for tr_idx, va_idx in s2_splits:
            fw = compute_power_class_weights(y_s2_mc_tr[tr_idx], float(params["alpha"]))
            fp = build_tuned_pipeline(cat_cols, num_cols, params, fw, random_state=42)
            fp.fit(X_tr_sub.iloc[tr_idx], y_s2_mc_tr[tr_idx])
            fc = list(fp.named_steps["clf"].classes_)
            fprob = fp.predict_proba(X_tr_sub.iloc[va_idx])
            oof_p_uni[va_idx] = 1.0 - fprob[:, fc.index("Normal")]

        iso_cal = fit_binary_calibrator(y_s2_bin_tr, oof_p_uni, "isotonic")
        oof_p_iso = apply_binary_calibrator(iso_cal, oof_p_uni, "isotonic")
        tau_star = select_threshold_on_inner(y_s2_bin_tr, oof_p_iso, target_fpr=0.05)

        # Final model fit on full 175,341-row training partition
        full_w = compute_power_class_weights(y_s2_mc_tr, float(params["alpha"]))
        final_pipe = build_tuned_pipeline(cat_cols, num_cols, params, full_w, random_state=42)
        final_pipe.fit(X_tr_sub, y_s2_mc_tr)

        bundle = {
            "pipeline": final_pipe,
            "calibrator": iso_cal,
            "threshold": float(tau_star),
            "feature_names": feats,
            "class_names": list(final_pipe.named_steps["clf"].classes_),
            "params": params,
        }
        out_path = CAND_DIR / f"{name}.joblib"
        joblib.dump(bundle, out_path)
        v2_s2_bundles[name] = bundle
        cand_manifest[name] = {
            "path": str(out_path),
            "size_bytes": out_path.stat().st_size,
            "sha256": sha256_file(out_path),
            "n_features": len(feats),
            "frozen_tau_star": float(tau_star),
        }

    (OUT_DIR / "candidate_artifact_manifest.json").write_text(json.dumps(cand_manifest, indent=2), encoding="utf-8")

    # ------------------------------------------------------------------
    # TASK 5 & 6: Locked Official-Test Evaluation (ONCE)
    # ------------------------------------------------------------------
    uci_test = pd.read_csv(ARTIFACTS_DIR / "uci_test.csv")
    y_s1_te_str = uci_test["action"].to_numpy()
    allow_te_mask = y_s1_te_str == "allow"

    s1_results: dict[str, Any] = {}
    s1_preds_map: dict[str, np.ndarray] = {}
    s1_cms: dict[str, Any] = {}
    comparison_rows = []
    per_class_rows = []
    latency_rows = []

    # Evaluate Stage 1 v1 baseline
    v1_s1 = joblib.load(ARTIFACTS_DIR / "stage1_policy_model.joblib")
    v1_if = joblib.load(ARTIFACTS_DIR / "stage1_anomaly_guard.joblib")
    v1_feats = v1_s1["feature_names"]
    v1_pred_idx = v1_s1["pipeline"].predict(uci_test[v1_feats])
    v1_pred_str = v1_s1["label_encoder"].inverse_transform(v1_pred_idx)
    v1_proba = v1_s1["pipeline"].predict_proba(uci_test[v1_feats])
    v1_if_flags = v1_if["model"].predict(uci_test[v1_feats]) == -1
    v1_lat = _measure_single_row_latency(lambda x: v1_s1["pipeline"].predict_proba(x), uci_test[v1_feats])
    s1_preds_map["v1_stage1_baseline"] = v1_pred_str

    v1_rep = classification_report(y_s1_te_str, v1_pred_str, labels=s1_classes, output_dict=True, zero_division=0)
    s1_cms["v1_stage1_baseline"] = confusion_matrix(y_s1_te_str, v1_pred_str, labels=s1_classes).tolist()
    v1_allow_fpr = float(v1_if_flags[allow_te_mask].mean())
    s1_results["v1_stage1_baseline"] = {
        "accuracy": round(float(accuracy_score(y_s1_te_str, v1_pred_str)), 4),
        "macro_f1": round(float(f1_score(y_s1_te_str, v1_pred_str, average="macro", zero_division=0)), 4),
        "weighted_f1": round(float(f1_score(y_s1_te_str, v1_pred_str, average="weighted", zero_division=0)), 4),
        "reset_both_recall": round(float(v1_rep["reset-both"]["recall"]), 4),
        "reset_both_precision": round(float(v1_rep["reset-both"]["precision"]), 4),
        "if_allow_fpr": round(v1_allow_fpr, 5),
        "if_alerts_per_1000_allow": round(v1_allow_fpr * 1000.0, 2),
        "if_non_allow_proxy": round(float(v1_if_flags[~allow_te_mask].mean()), 4),
        "ece_10_bins": compute_ece(le_s1.transform(y_s1_te_str), v1_proba),
        "single_flow_latency_ms": v1_lat,
        "model_size_bytes": (ARTIFACTS_DIR / "stage1_policy_model.joblib").stat().st_size,
    }
    comparison_rows.append({"stage": 1, "candidate": "v1_stage1_baseline", **s1_results["v1_stage1_baseline"]})
    latency_rows.append({"stage": 1, "candidate": "v1_stage1_baseline", "single_flow_latency_ms": v1_lat, "model_size_bytes": s1_results["v1_stage1_baseline"]["model_size_bytes"]})
    for c in s1_classes:
        per_class_rows.append({"stage": 1, "candidate": "v1_stage1_baseline", "class_name": c, "precision": round(v1_rep[c]["precision"], 4), "recall": round(v1_rep[c]["recall"], 4), "f1": round(v1_rep[c]["f1-score"], 4), "support": int(v1_rep[c]["support"])})

    for name, b in v2_s1_bundles.items():
        feats = b["feature_names"]
        clf = b["classifier"]
        pred_idx = clf.predict(uci_test[feats])
        pred_str = b["label_encoder"].inverse_transform(pred_idx)
        proba = clf.predict_proba(uci_test[feats])
        scores = b["iforest"].score_samples(uci_test[feats])
        flags_05 = scores <= b["if_thresholds"][0.005]
        lat = _measure_single_row_latency(lambda x, m=clf: m.predict_proba(x), uci_test[feats])
        s1_preds_map[name] = pred_str

        rep = classification_report(y_s1_te_str, pred_str, labels=s1_classes, output_dict=True, zero_division=0)
        s1_cms[name] = confusion_matrix(y_s1_te_str, pred_str, labels=s1_classes).tolist()
        allow_fpr = float(flags_05[allow_te_mask].mean())
        s1_results[name] = {
            "accuracy": round(float(accuracy_score(y_s1_te_str, pred_str)), 4),
            "macro_f1": round(float(f1_score(y_s1_te_str, pred_str, average="macro", zero_division=0)), 4),
            "weighted_f1": round(float(f1_score(y_s1_te_str, pred_str, average="weighted", zero_division=0)), 4),
            "reset_both_recall": round(float(rep["reset-both"]["recall"]), 4),
            "reset_both_precision": round(float(rep["reset-both"]["precision"]), 4),
            "if_allow_fpr": round(allow_fpr, 5),
            "if_alerts_per_1000_allow": round(allow_fpr * 1000.0, 2),
            "if_non_allow_proxy": round(float(flags_05[~allow_te_mask].mean()), 4),
            "ece_10_bins": compute_ece(le_s1.transform(y_s1_te_str), proba),
            "single_flow_latency_ms": lat,
            "model_size_bytes": cand_manifest[name]["size_bytes"],
        }
        comparison_rows.append({"stage": 1, "candidate": name, **s1_results[name]})
        latency_rows.append({"stage": 1, "candidate": name, "single_flow_latency_ms": lat, "model_size_bytes": cand_manifest[name]["size_bytes"]})
        for c in s1_classes:
            per_class_rows.append({"stage": 1, "candidate": name, "class_name": c, "precision": round(rep[c]["precision"], 4), "recall": round(rep[c]["recall"], 4), "f1": round(rep[c]["f1-score"], 4), "support": int(rep[c]["support"])})

    s1_paired = {
        k: _mcnemar_summary(y_s1_te_str, s1_preds_map["v1_stage1_baseline"], s1_preds_map[k])
        for k in v2_s1_bundles
    }
    (OUT_DIR / "final_stage1_metrics.json").write_text(json.dumps({"results": s1_results, "paired_vs_v1": s1_paired}, indent=2), encoding="utf-8")

    # Evaluate Stage 2 v1 baseline + v2 candidates on official UNSW-NB15 test (82,332 rows)
    unsw_test = _load_unsw_official_test(all_42_features)
    y_s2_mc_te = unsw_test["attack_cat"].to_numpy()
    y_s2_bin_te = unsw_test["label"].to_numpy()

    s2_results: dict[str, Any] = {}
    s2_preds_mc_map: dict[str, np.ndarray] = {}
    s2_preds_bin_map: dict[str, np.ndarray] = {}
    s2_cms: dict[str, Any] = {}
    cal_report: dict[str, Any] = {}

    v1_s2_bin = joblib.load(ARTIFACTS_DIR / "stage2_binary_model.joblib")
    v1_s2_mc = joblib.load(ARTIFACTS_DIR / "stage2_multiclass_model.joblib")
    X_te_42 = unsw_test[all_42_features]
    v1_bin_prob = v1_s2_bin.predict_proba(X_te_42)[:, 1]
    v1_bin_pred = (v1_bin_prob >= 0.50).astype(int)
    v1_mc_pred = v1_s2_mc.predict(X_te_42)
    v1_mc_prob = v1_s2_mc.predict_proba(X_te_42)
    v1_s2_lat = _measure_single_row_latency(lambda x: v1_s2_mc.predict_proba(x), X_te_42)
    s2_preds_mc_map["v1_stage2_baseline"] = v1_mc_pred
    s2_preds_bin_map["v1_stage2_baseline"] = v1_bin_pred

    v1_s2_eval = evaluate_multiclass_predictions(y_s2_mc_te, v1_mc_pred, v1_mc_prob, s2_classes, binary_preds=v1_bin_pred, inference_latency_ms=v1_s2_lat)
    s2_cms["v1_stage2_baseline"] = v1_s2_eval["confusion_matrix"]
    v1_s2_size = (ARTIFACTS_DIR / "stage2_binary_model.joblib").stat().st_size + (ARTIFACTS_DIR / "stage2_multiclass_model.joblib").stat().st_size
    s2_results["v1_stage2_baseline"] = {
        "accuracy": v1_s2_eval["accuracy"],
        "macro_f1": v1_s2_eval["macro_f1"],
        "weighted_f1": v1_s2_eval["weighted_f1"],
        "binary_attack_recall": round(float(recall_score(y_s2_bin_te, v1_bin_pred, zero_division=0)), 4),
        "binary_precision": round(float(precision_score(y_s2_bin_te, v1_bin_pred, zero_division=0)), 4),
        "normal_fpr": round(float((v1_bin_pred[y_s2_bin_te == 0] == 1).mean()), 4),
        "binary_pr_auc": round(float(average_precision_score(y_s2_bin_te, v1_bin_prob)), 4),
        "binary_ece": compute_binary_ece(y_s2_bin_te, v1_bin_prob),
        "brier_score": round(float(brier_score_loss(y_s2_bin_te, v1_bin_prob)), 5),
        "disagreement_rate": v1_s2_eval["binary_multiclass_disagreement_rate"],
        "single_flow_latency_ms": v1_s2_lat,
        "model_size_bytes": v1_s2_size,
    }
    cal_report["v1_stage2_baseline"] = {"binary_ece": s2_results["v1_stage2_baseline"]["binary_ece"], "brier_score": s2_results["v1_stage2_baseline"]["brier_score"]}
    comparison_rows.append({"stage": 2, "candidate": "v1_stage2_baseline", **s2_results["v1_stage2_baseline"]})
    latency_rows.append({"stage": 2, "candidate": "v1_stage2_baseline", "single_flow_latency_ms": v1_s2_lat, "model_size_bytes": v1_s2_size})
    for c, stats in v1_s2_eval["per_class"].items():
        per_class_rows.append({"stage": 2, "candidate": "v1_stage2_baseline", "class_name": c, **stats})

    for name, b in v2_s2_bundles.items():
        feats = b["feature_names"]
        pipe = b["pipeline"]
        X_te_sub = unsw_test[feats]
        raw_prob = pipe.predict_proba(X_te_sub)
        mc_classes_b = list(b["class_names"])
        p_uni_raw = 1.0 - raw_prob[:, mc_classes_b.index("Normal")]
        p_uni_iso = apply_binary_calibrator(b["calibrator"], p_uni_raw, "isotonic")
        tau = b["threshold"]
        pol_pred, pol_proba = gated_multiclass_predict(p_uni_iso, raw_prob, mc_classes_b, tau)
        pol_bin = (p_uni_iso >= tau).astype(int)
        lat = _measure_single_row_latency(lambda x, m=pipe: m.predict_proba(x), X_te_sub)

        s2_preds_mc_map[name] = pol_pred
        s2_preds_bin_map[name] = pol_bin

        ev = evaluate_multiclass_predictions(y_s2_mc_te, pol_pred, pol_proba, mc_classes_b, binary_preds=pol_bin, inference_latency_ms=lat)
        s2_cms[name] = ev["confusion_matrix"]
        s2_results[name] = {
            "accuracy": ev["accuracy"],
            "macro_f1": ev["macro_f1"],
            "weighted_f1": ev["weighted_f1"],
            "binary_attack_recall": round(float(recall_score(y_s2_bin_te, pol_bin, zero_division=0)), 4),
            "binary_precision": round(float(precision_score(y_s2_bin_te, pol_bin, zero_division=0)), 4),
            "normal_fpr": round(float((pol_bin[y_s2_bin_te == 0] == 1).mean()), 4),
            "binary_pr_auc": round(float(average_precision_score(y_s2_bin_te, p_uni_iso)), 4),
            "binary_ece": compute_binary_ece(y_s2_bin_te, p_uni_iso),
            "brier_score": round(float(brier_score_loss(y_s2_bin_te, p_uni_iso)), 5),
            "disagreement_rate": 0.0,
            "frozen_tau_star": tau,
            "single_flow_latency_ms": lat,
            "model_size_bytes": cand_manifest[name]["size_bytes"],
        }
        cal_report[name] = {"binary_ece": s2_results[name]["binary_ece"], "brier_score": s2_results[name]["brier_score"], "frozen_tau_star": tau}
        comparison_rows.append({"stage": 2, "candidate": name, **s2_results[name]})
        latency_rows.append({"stage": 2, "candidate": name, "single_flow_latency_ms": lat, "model_size_bytes": cand_manifest[name]["size_bytes"]})
        for c, stats in ev["per_class"].items():
            per_class_rows.append({"stage": 2, "candidate": name, "class_name": c, **stats})

    s2_paired = {
        k: {
            "multiclass": _mcnemar_summary(y_s2_mc_te, s2_preds_mc_map["v1_stage2_baseline"], s2_preds_mc_map[k]),
            "binary": _mcnemar_summary(y_s2_bin_te, s2_preds_bin_map["v1_stage2_baseline"], s2_preds_bin_map[k]),
        }
        for k in v2_s2_bundles
    }
    (OUT_DIR / "final_stage2_metrics.json").write_text(json.dumps({"results": s2_results, "paired_vs_v1": s2_paired}, indent=2), encoding="utf-8")

    pd.DataFrame(comparison_rows).to_csv(OUT_DIR / "model_comparison.csv", index=False)
    pd.DataFrame(per_class_rows).to_csv(OUT_DIR / "per_class_comparison.csv", index=False)
    pd.DataFrame(latency_rows).to_csv(OUT_DIR / "latency_report.json" if False else OUT_DIR / "latency_report.csv", index=False)
    (OUT_DIR / "latency_report.json").write_text(json.dumps(latency_rows, indent=2), encoding="utf-8")
    (OUT_DIR / "calibration_report.json").write_text(json.dumps(cal_report, indent=2), encoding="utf-8")
    (OUT_DIR / "confusion_matrices.json").write_text(json.dumps({"stage1": s1_cms, "stage2": s2_cms}, indent=2), encoding="utf-8")

    rec_lines = [
        "# Phase 3C.7 Release Candidate Recommendation",
        "",
        "## Stage 1",
        f"- **Policy Model:** `v2_stage1_full_15` (post-firewall audit) / `v2_stage1_flow_obs_9` (observed-flow alternative); Macro-F1 `{s1_results['v2_stage1_full_15']['macro_f1']}` vs `{s1_results['v2_stage1_flow_obs_9']['macro_f1']}`.",
        f"- **Anomaly Guard:** Calibrated `0.5%` IsolationForest review threshold (`{s1_results['v2_stage1_full_15']['if_alerts_per_1000_allow']}` alerts / 1,000 allow flows vs `{s1_results['v1_stage1_baseline']['if_alerts_per_1000_allow']}` in v1).",
        "",
        "## Stage 2",
        f"- **Primary Candidate:** `v2_stage2_B_tuned` (40 features, unified isotonic, `tau*={s2_results['v2_stage2_B_tuned']['frozen_tau_star']}`): Macro-F1 `{s2_results['v2_stage2_B_tuned']['macro_f1']}` vs v1 `{s2_results['v1_stage2_baseline']['macro_f1']}`, Normal FPR `{s2_results['v2_stage2_B_tuned']['normal_fpr']}` vs v1 `{s2_results['v1_stage2_baseline']['normal_fpr']}`, Binary Recall `{s2_results['v2_stage2_B_tuned']['binary_attack_recall']}`.",
        f"- **Restricted-Feature Alternative:** `v2_stage2_E_tuned` (31 realistic flow features): Macro-F1 `{s2_results['v2_stage2_E_tuned']['macro_f1']}`, Normal FPR `{s2_results['v2_stage2_E_tuned']['normal_fpr']}`.",
    ]
    (OUT_DIR / "release_recommendation.md").write_text("\n".join(rec_lines), encoding="utf-8")
    (OUT_DIR / "RESEARCH_REPORT.md").write_text("\n".join(rec_lines), encoding="utf-8")

    return {"stage1": s1_results, "stage2": s2_results, "s1_paired": s1_paired, "s2_paired": s2_paired}


if __name__ == "__main__":
    res = run_locked_evaluation()
    print("=== Stage 1 Locked Official Test ===")
    for k, v in res["stage1"].items():
        print(f"  {k:<22} | Macro-F1={v['macro_f1']:.4f} | RB_Rec={v['reset_both_recall']:.4f} | IF_FPR={v['if_allow_fpr']*100:.2f}% ({v['if_alerts_per_1000_allow']}/1k)")
    print("\n=== Stage 2 Locked Official Test ===")
    for k, v in res["stage2"].items():
        print(f"  {k:<22} | Macro-F1={v['macro_f1']:.4f} | Acc={v['accuracy']:.4f} | FPR={v['normal_fpr']:.4f} | Rec={v['binary_attack_recall']:.4f} | Dis={v['disagreement_rate']:.4f} | ECE={v['binary_ece']:.5f}")
