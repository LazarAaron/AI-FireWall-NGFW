"""
Phase 3C.3: Unified Stage 2 Decision Reliability, Calibration & Threshold Study.

Compares three decision strategies on identical 5-fold StratifiedGroupKFold
outer splits of the UNSW-NB15 training partition (never touching official test):
  - Strategy A: Independent Binary + Multiclass (preserves disagreement)
  - Strategy B: Hierarchical Binary Gate -> 9-class conditional attack family
  - Strategy C: Unified Multiclass (power_0.50) with P(Attack) = 1 - P(Normal)

Calibration (uncalibrated, sigmoid, isotonic) and threshold selection (0.30..0.90)
are fitted strictly on inner group-aware training splits before evaluating once
on each untouched outer validation fold.
"""

import argparse
import json
import time
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.compose import ColumnTransformer
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
)
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from ml.experiments.v2.manifest import (
    CATEGORICAL_COLS,
    V2_DIR,
    build_group_cv_splits,
    get_library_versions,
    load_unsw_train_only,
)
from ml.experiments.v2.metrics_eval import evaluate_multiclass_predictions
from ml.experiments.v2.run_stage2_experiments import (
    build_stage2_pipeline,
    compute_power_class_weights,
)


OUT_DIR = V2_DIR / "decision_reliability"
THRESHOLDS = [0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.90]


def compute_binary_ece(y_true_bin: np.ndarray, p_pos: np.ndarray, n_bins: int = 10) -> float:
    """Compute 10-bin Expected Calibration Error for binary attack probabilities."""
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    for lo, hi in zip(bins[:-1], bins[1:]):
        mask = (p_pos > lo) & (p_pos <= hi) if lo > 0 else (p_pos >= lo) & (p_pos <= hi)
        if np.any(mask):
            ece += float(mask.mean()) * abs(float(y_true_bin[mask].mean()) - float(p_pos[mask].mean()))
    return round(float(ece), 5)


def fit_binary_calibrator(y_cal: np.ndarray, p_cal: np.ndarray, method: str) -> Any:
    """Fit sigmoid (Platt) or isotonic calibrator strictly on inner calibration data."""
    p_clipped = np.clip(p_cal, 1e-6, 1.0 - 1e-6)
    if method == "uncalibrated":
        return None
    if method == "sigmoid":
        logits = np.log(p_clipped / (1.0 - p_clipped)).reshape(-1, 1)
        lr = LogisticRegression(random_state=42)
        lr.fit(logits, y_cal)
        return lr
    if method == "isotonic":
        iso = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip")
        iso.fit(p_clipped, y_cal)
        return iso
    raise ValueError(f"Unknown calibration method: {method}")


def apply_binary_calibrator(calibrator: Any, p_raw: np.ndarray, method: str) -> np.ndarray:
    """Apply fitted calibrator to raw binary attack probabilities."""
    p_clipped = np.clip(p_raw, 1e-6, 1.0 - 1e-6)
    if method == "uncalibrated" or calibrator is None:
        return p_clipped
    if method == "sigmoid":
        logits = np.log(p_clipped / (1.0 - p_clipped)).reshape(-1, 1)
        return np.clip(calibrator.predict_proba(logits)[:, 1], 0.0, 1.0)
    if method == "isotonic":
        return np.clip(calibrator.predict(p_clipped), 0.0, 1.0)
    raise ValueError(f"Unknown calibration method: {method}")


def select_threshold_on_inner(
    y_true_bin: np.ndarray,
    p_attack: np.ndarray,
    target_fpr: float = 0.05,
) -> float:
    """
    Select threshold on inner validation probabilities aiming for Normal FPR <= target_fpr
    while maximizing binary attack recall (falling back to lowest FPR if target unreachable).
    """
    candidates = [round(0.30 + 0.05 * i, 2) for i in range(14)]  # 0.30 .. 0.95
    best_meeting = None
    best_fallback = None

    for tau in candidates:
        pred = (p_attack >= tau).astype(int)
        normal_mask = y_true_bin == 0
        fpr = float((pred[normal_mask] == 1).mean()) if np.any(normal_mask) else 0.0
        rec = float(recall_score(y_true_bin, pred, zero_division=0))
        if fpr <= target_fpr:
            if best_meeting is None or rec > best_meeting[0]:
                best_meeting = (rec, tau)
        if best_fallback is None or (fpr < best_fallback[0]):
            best_fallback = (fpr, tau)

    if best_meeting is not None:
        return float(best_meeting[1])
    return float(best_fallback[1]) if best_fallback is not None else 0.50


def gated_multiclass_predict(
    p_attack: np.ndarray,
    mc_proba: np.ndarray,
    class_names: list[str],
    threshold: float,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Apply threshold to P(Attack) and select conditional argmax among the 9 attack
    categories when P(Attack) >= threshold. Returns (pred_labels, conditional_proba).
    """
    normal_idx = class_names.index("Normal")
    attack_indices = [i for i in range(len(class_names)) if i != normal_idx]

    attack_sub = mc_proba[:, attack_indices]
    row_sums = np.clip(attack_sub.sum(axis=1, keepdims=True), 1e-12, None)
    cond_attack_proba = attack_sub / row_sums

    # Construct normalized end-to-end probability table consistent with gate decision
    out_proba = np.zeros_like(mc_proba)
    out_proba[:, normal_idx] = 1.0 - p_attack
    for local_j, global_j in enumerate(attack_indices):
        out_proba[:, global_j] = p_attack * cond_attack_proba[:, local_j]

    best_attack_local = np.argmax(cond_attack_proba, axis=1)
    pred_labels = np.empty(len(p_attack), dtype=object)
    for i in range(len(p_attack)):
        if p_attack[i] >= threshold:
            pred_labels[i] = class_names[attack_indices[best_attack_local[i]]]
        else:
            pred_labels[i] = "Normal"
    return pred_labels, out_proba


def decide_operational_action(
    p_attack: float,
    predicted_label: str,
    disagreement: bool = False,
    low_tau: float = 0.30,
    high_tau: float = 0.70,
) -> str:
    """
    Separate operational recommendation from raw ML label:
      - 'review' if binary/multiclass disagree or score is in uncertain band
      - 'allow' if Normal and p_attack < low_tau
      - 'high_priority_alert' if Attack and p_attack >= high_tau
    """
    if disagreement:
        return "review"
    if predicted_label == "Normal" and p_attack < low_tau:
        return "allow"
    if predicted_label != "Normal" and p_attack >= high_tau:
        return "high_priority_alert"
    return "review"


def _build_binary_pipeline(numeric_cols: list[str], n_estimators: int = 200, random_state: int = 42) -> Pipeline:
    preprocessor = ColumnTransformer(
        transformers=[
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAL_COLS),
            ("num", "passthrough", numeric_cols),
        ],
        remainder="drop",
    )
    clf = LGBMClassifier(
        n_estimators=n_estimators,
        learning_rate=0.1,
        class_weight="balanced",
        random_state=random_state,
        n_jobs=-1,
        verbose=-1,
    )
    return Pipeline([("preprocessor", preprocessor), ("clf", clf)])


def _align_proba(raw_proba: np.ndarray, fold_classes: list[str], global_classes: list[str]) -> np.ndarray:
    aligned = np.zeros((len(raw_proba), len(global_classes)), dtype=float)
    for j, cls_name in enumerate(fold_classes):
        aligned[:, global_classes.index(cls_name)] = raw_proba[:, j]
    return aligned


def run_decision_reliability_study(
    smoke_test: bool = False,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Execute nested group-aware calibration, threshold, and strategy study."""
    out_dir = output_dir or OUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    df, feature_cols = load_unsw_train_only()
    numeric_cols = [c for c in feature_cols if c not in CATEGORICAL_COLS]

    if smoke_test:
        sampled = [
            g.sample(n=min(len(g), max(15, int(round(4000 * len(g) / len(df))))), random_state=42)
            for _, g in df.groupby("attack_cat")
        ]
        df = pd.concat(sampled, ignore_index=True)
        n_outer = 3
        bin_trees, mc_trees = 25, 30
    else:
        n_outer = 5
        bin_trees, mc_trees = 200, 250

    group_ids, outer_splits, val_manifest = build_group_cv_splits(
        df, feature_cols, n_splits=n_outer, random_state=42
    )
    class_names = sorted(df["attack_cat"].unique().tolist())
    normal_idx = class_names.index("Normal")
    y_mc_all = df["attack_cat"].to_numpy()
    y_bin_all = df["label"].to_numpy()
    X_all = df[feature_cols]

    # Store outer OOF raw and calibrated predictions
    oof_bin_p = {m: np.zeros(len(df), dtype=float) for m in ("uncalibrated", "sigmoid", "isotonic")}
    oof_uni_p = {m: np.zeros(len(df), dtype=float) for m in ("uncalibrated", "sigmoid", "isotonic")}
    oof_mc_proba = np.zeros((len(df), len(class_names)), dtype=float)
    oof_mc_pred_raw = np.empty(len(df), dtype=object)

    selected_taus: dict[str, list[float]] = {
        "B_uncalibrated": [],
        "B_sigmoid": [],
        "B_isotonic": [],
        "C_uncalibrated": [],
        "C_sigmoid": [],
        "C_isotonic": [],
    }
    fold_records: list[dict[str, Any]] = []

    t_start = time.perf_counter()
    for fold_idx, (tr_idx, va_idx) in enumerate(outer_splits):
        print(f"[Phase 3C.3] Outer Fold {fold_idx + 1}/{n_outer}...", flush=True)
        X_tr_out, X_va_out = X_all.iloc[tr_idx], X_all.iloc[va_idx]
        y_mc_tr_out, y_bin_tr_out = y_mc_all[tr_idx], y_bin_all[tr_idx]
        g_tr_out = group_ids[tr_idx]

        # Inner 3-fold group split strictly inside outer-training fold for calibration + tau*
        inner_sgkf = StratifiedGroupKFold(n_splits=3, shuffle=True, random_state=42 + fold_idx)
        in_tr_rel, in_cal_rel = next(inner_sgkf.split(X_tr_out, y_mc_tr_out, groups=g_tr_out))

        X_in_tr, X_in_cal = X_tr_out.iloc[in_tr_rel], X_tr_out.iloc[in_cal_rel]
        y_mc_in_tr, y_bin_in_tr = y_mc_tr_out[in_tr_rel], y_bin_tr_out[in_tr_rel]
        y_bin_in_cal = y_bin_tr_out[in_cal_rel]

        # Fit inner models
        in_bin = _build_binary_pipeline(numeric_cols, n_estimators=bin_trees, random_state=42)
        in_bin.fit(X_in_tr, y_bin_in_tr)
        p_bin_cal_raw = in_bin.predict_proba(X_in_cal)[:, 1]

        in_w = compute_power_class_weights(y_mc_in_tr, 0.50)
        in_mc = build_stage2_pipeline(numeric_cols, in_w, n_estimators=mc_trees, learning_rate=0.08, random_state=42)
        in_mc.fit(X_in_tr, y_mc_in_tr)
        p_mc_cal_aligned = _align_proba(
            in_mc.predict_proba(X_in_cal), list(in_mc.named_steps["clf"].classes_), class_names
        )
        p_uni_cal_raw = 1.0 - p_mc_cal_aligned[:, normal_idx]

        # Fit calibrators and inner-optimal tau* for Strategy B and Strategy C
        cal_b, cal_c = {}, {}
        tau_b, tau_c = {}, {}
        for m in ("uncalibrated", "sigmoid", "isotonic"):
            cal_b[m] = fit_binary_calibrator(y_bin_in_cal, p_bin_cal_raw, m)
            p_b_cal = apply_binary_calibrator(cal_b[m], p_bin_cal_raw, m)
            tau_b[m] = select_threshold_on_inner(y_bin_in_cal, p_b_cal, target_fpr=0.05)
            selected_taus[f"B_{m}"].append(tau_b[m])

            cal_c[m] = fit_binary_calibrator(y_bin_in_cal, p_uni_cal_raw, m)
            p_c_cal = apply_binary_calibrator(cal_c[m], p_uni_cal_raw, m)
            tau_c[m] = select_threshold_on_inner(y_bin_in_cal, p_c_cal, target_fpr=0.05)
            selected_taus[f"C_{m}"].append(tau_c[m])

        # Refit outer models on full outer-training fold
        out_bin = _build_binary_pipeline(numeric_cols, n_estimators=bin_trees, random_state=42)
        out_bin.fit(X_tr_out, y_bin_tr_out)
        p_bin_va_raw = out_bin.predict_proba(X_va_out)[:, 1]

        out_w = compute_power_class_weights(y_mc_tr_out, 0.50)
        out_mc = build_stage2_pipeline(numeric_cols, out_w, n_estimators=mc_trees, learning_rate=0.08, random_state=42)
        out_mc.fit(X_tr_out, y_mc_tr_out)
        p_mc_va_aligned = _align_proba(
            out_mc.predict_proba(X_va_out), list(out_mc.named_steps["clf"].classes_), class_names
        )
        p_uni_va_raw = 1.0 - p_mc_va_aligned[:, normal_idx]

        oof_mc_proba[va_idx] = p_mc_va_aligned
        oof_mc_pred_raw[va_idx] = out_mc.predict(X_va_out)

        for m in ("uncalibrated", "sigmoid", "isotonic"):
            oof_bin_p[m][va_idx] = apply_binary_calibrator(cal_b[m], p_bin_va_raw, m)
            oof_uni_p[m][va_idx] = apply_binary_calibrator(cal_c[m], p_uni_va_raw, m)

        # Record fold-level summary for Strategy A, Strategy B (tau*), Strategy C (tau*)
        y_mc_va = y_mc_all[va_idx]
        y_bin_va = y_bin_all[va_idx]
        strat_a_bin = (p_bin_va_raw >= 0.50).astype(int)
        strat_a_mc = oof_mc_pred_raw[va_idx]
        dis_a = float((((strat_a_bin == 1) & (strat_a_mc == "Normal")) | ((strat_a_bin == 0) & (strat_a_mc != "Normal"))).mean())
        fold_records.append({
            "fold": fold_idx,
            "strategy": "A_independent",
            "threshold": 0.50,
            "normal_fpr": round(float((strat_a_bin[y_bin_va == 0] == 1).mean()), 4),
            "attack_recall": round(float(recall_score(y_bin_va, strat_a_bin, zero_division=0)), 4),
            "macro_f1": round(float(f1_score(y_mc_va, strat_a_mc, average="macro", zero_division=0)), 4),
            "disagreement_rate": round(dis_a, 4),
        })

        for m in ("uncalibrated", "sigmoid", "isotonic"):
            pb_pred, _ = gated_multiclass_predict(oof_bin_p[m][va_idx], p_mc_va_aligned, class_names, tau_b[m])
            pb_bin = (oof_bin_p[m][va_idx] >= tau_b[m]).astype(int)
            fold_records.append({
                "fold": fold_idx,
                "strategy": f"B_hierarchical_{m}",
                "threshold": tau_b[m],
                "normal_fpr": round(float((pb_bin[y_bin_va == 0] == 1).mean()), 4),
                "attack_recall": round(float(recall_score(y_bin_va, pb_bin, zero_division=0)), 4),
                "macro_f1": round(float(f1_score(y_mc_va, pb_pred, average="macro", zero_division=0)), 4),
                "disagreement_rate": 0.0,
            })

            pc_pred, _ = gated_multiclass_predict(oof_uni_p[m][va_idx], p_mc_va_aligned, class_names, tau_c[m])
            pc_bin = (oof_uni_p[m][va_idx] >= tau_c[m]).astype(int)
            fold_records.append({
                "fold": fold_idx,
                "strategy": f"C_unified_{m}",
                "threshold": tau_c[m],
                "normal_fpr": round(float((pc_bin[y_bin_va == 0] == 1).mean()), 4),
                "attack_recall": round(float(recall_score(y_bin_va, pc_bin, zero_division=0)), 4),
                "macro_f1": round(float(f1_score(y_mc_va, pc_pred, average="macro", zero_division=0)), 4),
                "disagreement_rate": 0.0,
            })

    # ------------------------------------------------------------------
    # Aggregate Calibration, Threshold Sweep, & Strategy Comparison
    # ------------------------------------------------------------------
    cal_rows = []
    for source_name, p_dict in (("B_binary_gate", oof_bin_p), ("C_unified_1_minus_normal", oof_uni_p)):
        for m in ("uncalibrated", "sigmoid", "isotonic"):
            p = p_dict[m]
            pred_05 = (p >= 0.50).astype(int)
            normal_mask = y_bin_all == 0
            cal_rows.append({
                "probability_source": source_name,
                "calibration": m,
                "binary_ece": compute_binary_ece(y_bin_all, p),
                "brier_score": round(float(brier_score_loss(y_bin_all, p)), 5),
                "binary_pr_auc": round(float(average_precision_score(y_bin_all, p)), 4),
                "normal_fpr_at_0.50": round(float((pred_05[normal_mask] == 1).mean()), 4),
                "attack_recall_at_0.50": round(float(recall_score(y_bin_all, pred_05, zero_division=0)), 4),
                "binary_precision_at_0.50": round(float(precision_score(y_bin_all, pred_05, zero_division=0)), 4),
            })

    sweep_rows = []
    for strat_key, p_arr in (
        ("B_uncalibrated", oof_bin_p["uncalibrated"]),
        ("B_isotonic", oof_bin_p["isotonic"]),
        ("C_uncalibrated", oof_uni_p["uncalibrated"]),
        ("C_isotonic", oof_uni_p["isotonic"]),
    ):
        for tau in THRESHOLDS:
            mc_pred, _ = gated_multiclass_predict(p_arr, oof_mc_proba, class_names, tau)
            bin_pred = (p_arr >= tau).astype(int)
            normal_mask = y_bin_all == 0
            uncertain_rate = float(((p_arr >= 0.30) & (p_arr < tau)).mean()) if tau > 0.30 else 0.0
            sweep_rows.append({
                "strategy": strat_key,
                "threshold": tau,
                "normal_fpr": round(float((bin_pred[normal_mask] == 1).mean()), 4),
                "attack_recall": round(float(recall_score(y_bin_all, bin_pred, zero_division=0)), 4),
                "binary_precision": round(float(precision_score(y_bin_all, bin_pred, zero_division=0)), 4),
                "multiclass_macro_f1": round(float(f1_score(y_mc_all, mc_pred, average="macro", zero_division=0)), 4),
                "accuracy": round(float(accuracy_score(y_mc_all, mc_pred)), 4),
                "uncertain_review_rate": round(uncertain_rate, 4),
            })

    # Strategy comparison summary (including inner-selected tau*)
    strategy_rows = []
    # A: Independent
    a_bin = (oof_bin_p["uncalibrated"] >= 0.50).astype(int)
    a_eval = evaluate_multiclass_predictions(y_mc_all, oof_mc_pred_raw, oof_mc_proba, class_names, binary_preds=a_bin)
    strategy_rows.append({
        "strategy": "A_independent",
        "threshold": 0.50,
        "normal_fpr": round(float((a_bin[y_bin_all == 0] == 1).mean()), 4),
        "attack_recall": round(float(recall_score(y_bin_all, a_bin, zero_division=0)), 4),
        "binary_precision": round(float(precision_score(y_bin_all, a_bin, zero_division=0)), 4),
        "multiclass_macro_f1": a_eval["macro_f1"],
        "accuracy": a_eval["accuracy"],
        "disagreement_rate": a_eval["binary_multiclass_disagreement_rate"],
        "binary_ece": compute_binary_ece(y_bin_all, oof_bin_p["uncalibrated"]),
    })

    confusion_matrices = {"A_independent": a_eval["confusion_matrix"]}
    per_class_rows = []
    for cls_name, stats in a_eval["per_class"].items():
        per_class_rows.append({"strategy": "A_independent", "class_name": cls_name, **stats})

    for strat_label, p_arr, tau_list in (
        ("B_hierarchical_uncalibrated_tau_star", oof_bin_p["uncalibrated"], selected_taus["B_uncalibrated"]),
        ("B_hierarchical_isotonic_tau_star", oof_bin_p["isotonic"], selected_taus["B_isotonic"]),
        ("C_unified_uncalibrated_tau_star", oof_uni_p["uncalibrated"], selected_taus["C_uncalibrated"]),
        ("C_unified_isotonic_tau_star", oof_uni_p["isotonic"], selected_taus["C_isotonic"]),
        ("C_unified_uncalibrated_0.50", oof_uni_p["uncalibrated"], [0.50] * n_outer),
    ):
        # Apply each fold's inner-selected tau* to its own outer validation slice
        mc_pred_all = np.empty(len(df), dtype=object)
        proba_all = np.zeros_like(oof_mc_proba)
        bin_pred_all = np.zeros(len(df), dtype=int)
        for fold_idx, (_, va_idx) in enumerate(outer_splits):
            tau_f = tau_list[fold_idx]
            fp, fprob = gated_multiclass_predict(p_arr[va_idx], oof_mc_proba[va_idx], class_names, tau_f)
            mc_pred_all[va_idx] = fp
            proba_all[va_idx] = fprob
            bin_pred_all[va_idx] = (p_arr[va_idx] >= tau_f).astype(int)

        ev = evaluate_multiclass_predictions(y_mc_all, mc_pred_all, proba_all, class_names, binary_preds=bin_pred_all)
        mean_tau = round(float(np.mean(tau_list)), 3)
        strategy_rows.append({
            "strategy": strat_label,
            "threshold": mean_tau,
            "normal_fpr": round(float((bin_pred_all[y_bin_all == 0] == 1).mean()), 4),
            "attack_recall": round(float(recall_score(y_bin_all, bin_pred_all, zero_division=0)), 4),
            "binary_precision": round(float(precision_score(y_bin_all, bin_pred_all, zero_division=0)), 4),
            "multiclass_macro_f1": ev["macro_f1"],
            "accuracy": ev["accuracy"],
            "disagreement_rate": 0.0,
            "binary_ece": compute_binary_ece(y_bin_all, p_arr),
        })
        confusion_matrices[strat_label] = ev["confusion_matrix"]
        for cls_name, stats in ev["per_class"].items():
            per_class_rows.append({"strategy": strat_label, "class_name": cls_name, **stats})

    # Save CSVs and JSON metadata
    pd.DataFrame(strategy_rows).to_csv(out_dir / "strategy_comparison.csv", index=False)
    pd.DataFrame(sweep_rows).to_csv(out_dir / "threshold_sweep.csv", index=False)
    pd.DataFrame(cal_rows).to_csv(out_dir / "calibration_comparison.csv", index=False)
    pd.DataFrame(per_class_rows).to_csv(out_dir / "per_class_comparison.csv", index=False)
    pd.DataFrame(fold_records).to_csv(out_dir / "fold_results.csv", index=False)
    with open(out_dir / "confusion_matrices.json", "w", encoding="utf-8") as f:
        json.dump({"class_names": class_names, "matrices": confusion_matrices}, f, indent=2)

    # Plots: Binary PR Curves & Normal FPR vs Attack Recall
    fig, ax = plt.subplots(figsize=(8, 5.5))
    for label, p_arr in (
        ("Strategy B Binary (Uncalibrated)", oof_bin_p["uncalibrated"]),
        ("Strategy B Binary (Isotonic)", oof_bin_p["isotonic"]),
        ("Strategy C Unified 1-P(Normal) (Uncalibrated)", oof_uni_p["uncalibrated"]),
        ("Strategy C Unified 1-P(Normal) (Isotonic)", oof_uni_p["isotonic"]),
    ):
        prec, rec, _ = precision_recall_curve(y_bin_all, p_arr)
        ap = average_precision_score(y_bin_all, p_arr)
        ax.plot(rec, prec, label=f"{label} (AP={ap:.4f})")
    ax.set_xlabel("Binary Attack Recall")
    ax.set_ylabel("Binary Attack Precision")
    ax.set_title("Stage 2 Binary Precision-Recall Curves (5-Fold Group OOF)")
    ax.legend(loc="lower left", fontsize=8)
    plt.tight_layout()
    plt.savefig(out_dir / "binary_pr_curves.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    sweep_df = pd.DataFrame(sweep_rows)
    fig, ax = plt.subplots(figsize=(8, 5.5))
    for strat_key in ("B_uncalibrated", "B_isotonic", "C_uncalibrated", "C_isotonic"):
        sub = sweep_df[sweep_df["strategy"] == strat_key]
        ax.plot(sub["normal_fpr"] * 100.0, sub["attack_recall"] * 100.0, marker="o", label=strat_key)
    ax.axvline(5.0, color="#dc2626", linestyle="--", linewidth=1, label="5% Normal FPR Target")
    ax.set_xlabel("Normal False-Positive Rate (%)")
    ax.set_ylabel("Binary Attack Recall (%)")
    ax.set_title("Normal FPR vs. Binary Attack Recall Across Thresholds (0.30–0.90)")
    ax.legend(loc="lower right", fontsize=8)
    plt.tight_layout()
    plt.savefig(out_dir / "normal_fpr_vs_recall.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    total_sec = round(time.perf_counter() - t_start, 2)
    metadata = {
        "mode": "smoke_test" if smoke_test else "full_nested_group_cv",
        "outer_folds": n_outer,
        "runtime_sec": total_sec,
        "selected_inner_thresholds": selected_taus,
        "validation_manifest": val_manifest,
        "library_versions": get_library_versions(),
    }
    with open(out_dir / "experiment_metadata.json", "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)

    # Markdown research report
    strat_df = pd.DataFrame(strategy_rows)
    lines = [
        "# Phase 3C.3: Unified Stage 2 Decision Reliability Report",
        "",
        f"- **Mode:** `{metadata['mode']}` (`{n_outer}` outer group-aware folds, inner 3-fold group split for calibration & threshold `tau*`)",
        f"- **Runtime:** `{total_sec}s`",
        "",
        "## Strategy Comparison",
        "",
        "| Strategy | Mean τ | Normal FPR | Attack Recall | Binary Prec | Macro-F1 | Accuracy | Disagreement | Binary ECE |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for _, r in strat_df.iterrows():
        lines.append(
            f"| `{r['strategy']}` | {r['threshold']} | {r['normal_fpr']:.4f} | {r['attack_recall']:.4f} | "
            f"{r['binary_precision']:.4f} | {r['multiclass_macro_f1']:.4f} | {r['accuracy']:.4f} | "
            f"{r['disagreement_rate']:.4f} | {r['binary_ece']:.5f} |"
        )
    (out_dir / "RESEARCH_REPORT.md").write_text("\n".join(lines), encoding="utf-8")

    return {"strategies": strategy_rows, "calibration": cal_rows, "sweep": sweep_rows, "metadata": metadata}


def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 3C.3 Stage 2 Decision Reliability Study")
    parser.add_argument("--smoke-test", action="store_true")
    args = parser.parse_args()
    res = run_decision_reliability_study(smoke_test=args.smoke_test)
    for row in res["strategies"]:
        print(
            f"  {row['strategy']:<38} | tau={row['threshold']} | FPR={row['normal_fpr']:.4f} "
            f"| Rec={row['attack_recall']:.4f} | Macro-F1={row['multiclass_macro_f1']:.4f} "
            f"| Dis={row['disagreement_rate']:.4f} | ECE={row['binary_ece']:.5f}"
        )


if __name__ == "__main__":
    main()
