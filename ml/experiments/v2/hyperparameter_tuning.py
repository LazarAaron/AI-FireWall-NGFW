"""
Phase 3C.5: Focused LightGBM Hyperparameter Optimization (B_no_tcp_seq_40 & E_realistic_flow_31).

Uses a two-stage leakage-free methodology on the UNSW-NB15 training partition only:
1. Development Search: Bounded reproducible randomized search (16 trials for B,
   6 trials for E) evaluated on a group-aware development validation split inside
   outer fold 0's training set (never touching outer validation or official test).
2. Unbiased Outer 5-Fold Confirmation: Evaluates baseline vs. tuned candidates
   across all 5 StratifiedGroupKFold outer splits, including nested inner-group
   isotonic calibration and threshold selection (tau*).
"""

import argparse
import json
import pickle
import random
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
from sklearn.metrics import brier_score_loss, f1_score, precision_score, recall_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from ml.experiments.v2.decision_reliability import (
    apply_binary_calibrator,
    compute_binary_ece,
    fit_binary_calibrator,
    gated_multiclass_predict,
    select_threshold_on_inner,
)
from ml.experiments.v2.feature_ablation import build_feature_configurations
from ml.experiments.v2.manifest import (
    CATEGORICAL_COLS,
    V2_DIR,
    build_group_cv_splits,
    get_library_versions,
    load_unsw_train_only,
)
from ml.experiments.v2.metrics_eval import evaluate_multiclass_predictions
from ml.experiments.v2.run_stage2_experiments import compute_power_class_weights


OUT_DIR = V2_DIR / "hyperparameter_tuning"

SEARCH_SPACE = {
    "num_leaves": [15, 31, 63],
    "max_depth": [-1, 8, 12],
    "min_child_samples": [20, 50, 100],
    "learning_rate": [0.03, 0.05, 0.08],
    "n_estimators": [200, 300, 400, 500],
    "colsample_bytree": [0.7, 0.85, 1.0],
    "reg_alpha": [0.0, 0.5, 1.0, 2.0],
    "reg_lambda": [0.0, 1.0, 3.0, 5.0],
    "alpha": [0.45, 0.50, 0.55],
}

BASELINE_PARAMS = {
    "num_leaves": 31,
    "max_depth": -1,
    "min_child_samples": 20,
    "learning_rate": 0.08,
    "n_estimators": 250,
    "colsample_bytree": 1.0,
    "reg_alpha": 0.0,
    "reg_lambda": 0.0,
    "alpha": 0.50,
}


def sample_hyperparameters(n_trials: int, seed: int = 42) -> list[dict[str, Any]]:
    """Deterministically sample unique LightGBM hyperparameter configurations."""
    rng = random.Random(seed)
    seen: set[str] = set()
    trials: list[dict[str, Any]] = []
    attempts = 0
    while len(trials) < n_trials and attempts < n_trials * 20:
        attempts += 1
        cfg = {k: rng.choice(v) for k, v in SEARCH_SPACE.items()}
        key = json.dumps(cfg, sort_keys=True)
        if key not in seen:
            seen.add(key)
            trials.append(cfg)
    return trials


def build_tuned_pipeline(
    cat_cols: list[str],
    num_cols: list[str],
    params: dict[str, Any],
    class_weight: dict[str, float] | None,
    random_state: int = 42,
) -> Pipeline:
    """Build fold-isolated ColumnTransformer + parameterized LGBMClassifier."""
    transformers = []
    if cat_cols:
        transformers.append(
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), cat_cols)
        )
    transformers.append(("num", "passthrough", num_cols))
    preprocessor = ColumnTransformer(transformers=transformers, remainder="drop")
    clf = LGBMClassifier(
        num_leaves=int(params["num_leaves"]),
        max_depth=int(params["max_depth"]),
        min_child_samples=int(params["min_child_samples"]),
        learning_rate=float(params["learning_rate"]),
        n_estimators=int(params["n_estimators"]),
        colsample_bytree=float(params["colsample_bytree"]),
        reg_alpha=float(params["reg_alpha"]),
        reg_lambda=float(params["reg_lambda"]),
        class_weight=class_weight,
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


def _run_dev_search(
    X_dev_tr: pd.DataFrame,
    y_dev_tr: np.ndarray,
    X_dev_va: pd.DataFrame,
    y_dev_va: np.ndarray,
    cat_cols: list[str],
    num_cols: list[str],
    class_names: list[str],
    trials: list[dict[str, Any]],
    config_name: str,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Run bounded development search strictly on dev_train -> dev_val."""
    records = []
    best_score = -1.0
    best_params = dict(trials[0])

    for idx, params in enumerate(trials):
        t0 = time.perf_counter()
        weights = compute_power_class_weights(y_dev_tr, float(params["alpha"]))
        pipe = build_tuned_pipeline(cat_cols, num_cols, params, weights, random_state=42)
        pipe.fit(X_dev_tr, y_dev_tr)
        train_sec = round(time.perf_counter() - t0, 2)

        pred = pipe.predict(X_dev_va)
        proba = _align_proba(pipe.predict_proba(X_dev_va), list(pipe.named_steps["clf"].classes_), class_names)
        ev = evaluate_multiclass_predictions(y_dev_va, pred, proba, class_names)

        rec = {
            "config": config_name,
            "trial": idx,
            **params,
            "dev_macro_f1": ev["macro_f1"],
            "dev_accuracy": ev["accuracy"],
            "dev_normal_fpr": ev["normal_false_positive_rate"],
            "dev_analysis_f1": ev["per_class"]["Analysis"]["f1"],
            "dev_backdoor_f1": ev["per_class"]["Backdoor"]["f1"],
            "dev_train_sec": train_sec,
        }
        records.append(rec)
        if ev["macro_f1"] > best_score:
            best_score = ev["macro_f1"]
            best_params = dict(params)
        print(
            f"  [{config_name}] trial {idx + 1}/{len(trials)}: "
            f"dev_MacroF1={ev['macro_f1']:.4f}, dev_FPR={ev['normal_false_positive_rate']:.4f} ({train_sec}s)",
            flush=True,
        )

    return best_params, records


def _evaluate_outer_5fold(
    label: str,
    df: pd.DataFrame,
    feats: list[str],
    cat_cols: list[str],
    num_cols: list[str],
    params: dict[str, Any],
    group_ids: np.ndarray,
    outer_splits: list[tuple[np.ndarray, np.ndarray]],
    class_names: list[str],
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    """Evaluate a parameter set across all outer folds (raw + nested isotonic policy)."""
    X_sub = df[feats]
    y_mc_all = df["attack_cat"].to_numpy()
    y_bin_all = df["label"].to_numpy()
    normal_idx = class_names.index("Normal")

    oof_pred = np.empty(len(df), dtype=object)
    oof_proba = np.zeros((len(df), len(class_names)), dtype=float)
    oof_uni_cal = np.zeros(len(df), dtype=float)
    oof_pol_pred = np.empty(len(df), dtype=object)
    oof_pol_bin = np.zeros(len(df), dtype=int)

    fold_taus = []
    fold_metrics = []
    fold_rows = []
    model_sizes = []
    infer_total = 0.0
    t_all = time.perf_counter()

    for fold_idx, (tr_idx, va_idx) in enumerate(outer_splits):
        X_tr_out, X_va_out = X_sub.iloc[tr_idx], X_sub.iloc[va_idx]
        y_mc_tr_out, y_va_mc = y_mc_all[tr_idx], y_mc_all[va_idx]
        y_bin_tr_out = y_bin_all[tr_idx]
        g_tr_out = group_ids[tr_idx]

        # Inner 3-fold group split for isotonic calibration & threshold tau*
        inner_sgkf = StratifiedGroupKFold(n_splits=3, shuffle=True, random_state=42 + fold_idx)
        in_tr_rel, in_cal_rel = next(inner_sgkf.split(X_tr_out, y_mc_tr_out, groups=g_tr_out))
        X_in_tr, X_in_cal = X_tr_out.iloc[in_tr_rel], X_tr_out.iloc[in_cal_rel]
        y_mc_in_tr = y_mc_tr_out[in_tr_rel]
        y_bin_in_cal = y_bin_tr_out[in_cal_rel]

        in_w = compute_power_class_weights(y_mc_in_tr, float(params["alpha"]))
        in_pipe = build_tuned_pipeline(cat_cols, num_cols, params, in_w, random_state=42)
        in_pipe.fit(X_in_tr, y_mc_in_tr)
        p_in_cal = _align_proba(in_pipe.predict_proba(X_in_cal), list(in_pipe.named_steps["clf"].classes_), class_names)
        p_uni_in_cal = 1.0 - p_in_cal[:, normal_idx]

        iso_cal = fit_binary_calibrator(y_bin_in_cal, p_uni_in_cal, "isotonic")
        p_uni_in_iso = apply_binary_calibrator(iso_cal, p_uni_in_cal, "isotonic")
        tau_star = select_threshold_on_inner(y_bin_in_cal, p_uni_in_iso, target_fpr=0.05)
        fold_taus.append(tau_star)

        # Outer fit
        out_w = compute_power_class_weights(y_mc_tr_out, float(params["alpha"]))
        t_fit = time.perf_counter()
        out_pipe = build_tuned_pipeline(cat_cols, num_cols, params, out_w, random_state=42)
        out_pipe.fit(X_tr_out, y_mc_tr_out)
        fit_sec = round(time.perf_counter() - t_fit, 2)
        model_sizes.append(len(pickle.dumps(out_pipe)))

        t_inf = time.perf_counter()
        raw_va_proba = out_pipe.predict_proba(X_va_out)
        fold_pred = out_pipe.predict(X_va_out)
        inf_sec = time.perf_counter() - t_inf
        infer_total += inf_sec

        va_proba = _align_proba(raw_va_proba, list(out_pipe.named_steps["clf"].classes_), class_names)
        oof_proba[va_idx] = va_proba
        oof_pred[va_idx] = fold_pred

        p_uni_va_iso = apply_binary_calibrator(iso_cal, 1.0 - va_proba[:, normal_idx], "isotonic")
        oof_uni_cal[va_idx] = p_uni_va_iso
        pol_pred, _ = gated_multiclass_predict(p_uni_va_iso, va_proba, class_names, tau_star)
        oof_pol_pred[va_idx] = pol_pred
        oof_pol_bin[va_idx] = (p_uni_va_iso >= tau_star).astype(int)

        lat_ms = (inf_sec / len(va_idx)) * 1000.0
        fm = evaluate_multiclass_predictions(y_va_mc, fold_pred, va_proba, class_names, inference_latency_ms=lat_ms)
        fold_metrics.append(fm)
        fold_rows.append({
            "candidate": label,
            "fold": fold_idx,
            "accuracy": fm["accuracy"],
            "macro_f1": fm["macro_f1"],
            "weighted_f1": fm["weighted_f1"],
            "normal_fpr": fm["normal_false_positive_rate"],
            "tau_star": tau_star,
            "train_sec": fit_sec,
            "latency_ms_per_row": fm["inference_latency_ms_per_row"],
        })

    total_sec = round(time.perf_counter() - t_all, 2)
    lat_mean = (infer_total / len(df)) * 1000.0
    oof_eval = evaluate_multiclass_predictions(
        y_mc_all, oof_pred, oof_proba, class_names,
        inference_latency_ms=lat_mean, model_size_bytes=int(np.mean(model_sizes)),
    )
    pol_eval = evaluate_multiclass_predictions(
        y_mc_all, oof_pol_pred, oof_proba, class_names, binary_preds=oof_pol_bin
    )

    mf1_vals = [m["macro_f1"] for m in fold_metrics]
    acc_vals = [m["accuracy"] for m in fold_metrics]
    fpr_vals = [m["normal_false_positive_rate"] for m in fold_metrics]

    cand_row = {
        "candidate": label,
        "n_features": len(feats),
        "accuracy_mean": round(float(np.mean(acc_vals)), 4),
        "accuracy_std": round(float(np.std(acc_vals, ddof=1)), 4),
        "macro_f1_mean": round(float(np.mean(mf1_vals)), 4),
        "macro_f1_std": round(float(np.std(mf1_vals, ddof=1)), 4),
        "weighted_f1": oof_eval["weighted_f1"],
        "normal_fpr_mean": round(float(np.mean(fpr_vals)), 4),
        "latency_ms_per_row": round(lat_mean, 4),
        "model_size_bytes": int(np.mean(model_sizes)),
        "total_train_sec": total_sec,
    }
    pol_row = {
        "candidate": label,
        "n_features": len(feats),
        "mean_tau_star": round(float(np.mean(fold_taus)), 3),
        "normal_fpr": round(float((oof_pol_bin[y_bin_all == 0] == 1).mean()), 4),
        "binary_attack_recall": round(float(recall_score(y_bin_all, oof_pol_bin, zero_division=0)), 4),
        "binary_precision": round(float(precision_score(y_bin_all, oof_pol_bin, zero_division=0)), 4),
        "multiclass_macro_f1": pol_eval["macro_f1"],
        "accuracy": pol_eval["accuracy"],
        "binary_ece": compute_binary_ece(y_bin_all, oof_uni_cal),
        "brier_score": round(float(brier_score_loss(y_bin_all, oof_uni_cal)), 5),
        "abstain_review_rate": round(float(((oof_uni_cal >= 0.30) & (oof_uni_cal < np.mean(fold_taus))).mean()), 4),
    }
    per_class_rows = [
        {"candidate": label, "class_name": cls_name, **stats}
        for cls_name, stats in oof_eval["per_class"].items()
    ]
    return cand_row, pol_row, per_class_rows, fold_rows


def run_tuning_study(
    smoke_test: bool = False,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Execute bounded LightGBM tuning on B_no_tcp_seq_40 and E_realistic_flow_31."""
    out_dir = output_dir or OUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    df, all_features = load_unsw_train_only()
    if smoke_test:
        sampled = [
            g.sample(n=min(len(g), max(15, int(round(4000 * len(g) / len(df))))), random_state=42)
            for _, g in df.groupby("attack_cat")
        ]
        df = pd.concat(sampled, ignore_index=True)
        n_splits, n_trials_b, n_trials_e = 3, 2, 2
    else:
        n_splits, n_trials_b, n_trials_e = 5, 16, 6

    configs = build_feature_configurations(all_features)
    group_ids, outer_splits, val_manifest = build_group_cv_splits(
        df, all_features, n_splits=n_splits, random_state=42
    )
    class_names = sorted(df["attack_cat"].unique().tolist())

    # Development search split strictly inside outer fold 0's training set
    tr0_idx, _ = outer_splits[0]
    dev_sgkf = StratifiedGroupKFold(n_splits=4, shuffle=True, random_state=42)
    dev_tr_rel, dev_va_rel = next(dev_sgkf.split(df.iloc[tr0_idx], df["attack_cat"].iloc[tr0_idx], groups=group_ids[tr0_idx]))
    dev_tr_idx = tr0_idx[dev_tr_rel]
    dev_va_idx = tr0_idx[dev_va_rel]

    b_cfg = configs["B_no_tcp_seq_40"]
    e_cfg = configs["E_realistic_flow_31"]

    b_trials = sample_hyperparameters(n_trials_b, seed=42)
    if smoke_test:
        for t in b_trials:
            t["n_estimators"] = 25

    with open(out_dir / "search_config.json", "w", encoding="utf-8") as f:
        json.dump({"search_space": SEARCH_SPACE, "n_trials_b": n_trials_b, "n_trials_e": n_trials_e, "seed": 42}, f, indent=2)

    print("[Phase 3C.5] Running B_no_tcp_seq_40 development search...", flush=True)
    b_best_params, b_trial_rows = _run_dev_search(
        df[b_cfg["retained_features"]].iloc[dev_tr_idx],
        df["attack_cat"].iloc[dev_tr_idx].to_numpy(),
        df[b_cfg["retained_features"]].iloc[dev_va_idx],
        df["attack_cat"].iloc[dev_va_idx].to_numpy(),
        b_cfg["categorical_features"],
        b_cfg["numeric_features"],
        class_names,
        b_trials,
        "B_no_tcp_seq_40",
    )

    # Secondary E search seeded with B's best + bounded local samples
    e_trials = [dict(b_best_params)] + sample_hyperparameters(max(1, n_trials_e - 1), seed=99)
    if smoke_test:
        for t in e_trials:
            t["n_estimators"] = 25

    print("[Phase 3C.5] Running E_realistic_flow_31 development search...", flush=True)
    e_best_params, e_trial_rows = _run_dev_search(
        df[e_cfg["retained_features"]].iloc[dev_tr_idx],
        df["attack_cat"].iloc[dev_tr_idx].to_numpy(),
        df[e_cfg["retained_features"]].iloc[dev_va_idx],
        df["attack_cat"].iloc[dev_va_idx].to_numpy(),
        e_cfg["categorical_features"],
        e_cfg["numeric_features"],
        class_names,
        e_trials,
        "E_realistic_flow_31",
    )

    pd.DataFrame(b_trial_rows + e_trial_rows).to_csv(out_dir / "trial_results.csv", index=False)
    with open(out_dir / "selected_parameters.json", "w", encoding="utf-8") as f:
        json.dump({"B_tuned": b_best_params, "E_tuned": e_best_params, "baseline": BASELINE_PARAMS}, f, indent=2)

    # Outer 5-fold confirmation: Baseline vs Tuned for B and E
    base_params = dict(BASELINE_PARAMS)
    if smoke_test:
        base_params["n_estimators"] = 25

    cand_rows, pol_rows, per_cls_rows, fold_rows = [], [], [], []
    for label, cfg, params in (
        ("B_baseline", b_cfg, base_params),
        ("B_tuned", b_cfg, b_best_params),
        ("E_baseline", e_cfg, base_params),
        ("E_tuned", e_cfg, e_best_params),
    ):
        print(f"[Phase 3C.5] Outer {n_splits}-fold confirmation: {label}...", flush=True)
        c_row, p_row, pc_rows, f_rows = _evaluate_outer_5fold(
            label, df, cfg["retained_features"], cfg["categorical_features"], cfg["numeric_features"],
            params, group_ids, outer_splits, class_names,
        )
        cand_rows.append(c_row)
        pol_rows.append(p_row)
        per_cls_rows.extend(pc_rows)
        fold_rows.extend(f_rows)

    cand_df = pd.DataFrame(cand_rows)
    cand_df.to_csv(out_dir / "candidate_comparison.csv", index=False)
    pd.DataFrame(pol_rows).to_csv(out_dir / "decision_policy_comparison.csv", index=False)
    pd.DataFrame(per_cls_rows).to_csv(out_dir / "per_class_comparison.csv", index=False)
    pd.DataFrame(fold_rows).to_csv(out_dir / "fold_results.csv", index=False)

    # Chart
    fig, ax = plt.subplots(figsize=(8.5, 5))
    x = np.arange(len(cand_df))
    bars = ax.bar(x, cand_df["macro_f1_mean"], yerr=cand_df["macro_f1_std"], capsize=5, color=["#64748b", "#2563eb", "#94a3b8", "#0d9488"])
    ax.set_xticks(x)
    ax.set_xticklabels(cand_df["candidate"])
    ax.set_ylabel("Outer Group-CV Macro-F1")
    ax.set_title("Phase 3C.5: Baseline vs. Tuned LightGBM (Mean ± SD)")
    for b, val in zip(bars, cand_df["macro_f1_mean"]):
        ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.01, f"{val:.4f}", ha="center", fontsize=9)
    plt.tight_layout()
    plt.savefig(out_dir / "tuning_comparison_chart.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    metadata = {
        "mode": "smoke_test" if smoke_test else "full_5fold_tuning",
        "validation_manifest": val_manifest,
        "library_versions": get_library_versions(),
    }
    with open(out_dir / "experiment_metadata.json", "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)

    lines = [
        "# Phase 3C.5: Focused LightGBM Hyperparameter Optimization Report",
        "",
        f"- **Mode:** `{metadata['mode']}` (`{n_trials_b}` B trials, `{n_trials_e}` E trials on inner dev split; `{n_splits}`-fold outer confirmation)",
        "",
        "| Candidate | Macro-F1 | Accuracy | Raw FPR | Latency (ms/row) | Size (MB) |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for _, r in cand_df.iterrows():
        lines.append(
            f"| `{r['candidate']}` | {r['macro_f1_mean']:.4f} ± {r['macro_f1_std']:.4f} | "
            f"{r['accuracy_mean']:.4f} | {r['normal_fpr_mean']:.4f} | {r['latency_ms_per_row']:.4f} | "
            f"{r['model_size_bytes']/(1024*1024):.2f} |"
        )
    (out_dir / "RESEARCH_REPORT.md").write_text("\n".join(lines), encoding="utf-8")

    return {"candidates": cand_rows, "policy": pol_rows, "selected": {"B": b_best_params, "E": e_best_params}}


def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 3C.5 LightGBM Hyperparameter Optimization")
    parser.add_argument("--smoke-test", action="store_true")
    args = parser.parse_args()
    res = run_tuning_study(smoke_test=args.smoke_test)
    for row in res["candidates"]:
        print(f"  {row['candidate']:<12} | Macro-F1={row['macro_f1_mean']:.4f}±{row['macro_f1_std']:.4f} | Acc={row['accuracy_mean']:.4f}")


if __name__ == "__main__":
    main()
