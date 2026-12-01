"""
Stage 2 Moderated Class-Weight Experiment Runner (Phase 3C.1 & 3C.2).

Compares 5 class-weighting strategies strictly on the UNSW-NB15 official training
partition using StratifiedGroupKFold (preventing duplicate feature vectors from
crossing folds):
  - default (unweighted)
  - balanced (1 / n_c)
  - power_0.25, power_0.50, power_0.75 (power-scaled weights per training fold)

Records per-fold metrics, mean/std across folds, dataset SHA-256, machine info,
and saves CSVs, charts, and RESEARCH_REPORT.md inside ml/experiments/v2/.
"""

import argparse
import json
import os
import platform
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
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from ml.experiments.v2.manifest import (
    CATEGORICAL_COLS,
    RAW_DIR,
    V2_DIR,
    build_group_cv_splits,
    get_library_versions,
    load_unsw_train_only,
    record_baseline_manifest,
    sha256_file,
)
from ml.experiments.v2.metrics_eval import evaluate_multiclass_predictions


STRATEGIES: dict[str, float | None] = {
    "default": None,
    "balanced": 1.0,
    "power_0.25": 0.25,
    "power_0.50": 0.50,
    "power_0.75": 0.75,
}


def compute_power_class_weights(y_fold: np.ndarray, alpha: float | None) -> dict[str, float] | None:
    """
    Compute class weights strictly from a single training fold's frequencies:
      w_c = (N / (K * n_c)) ** alpha, normalized so mean weight == 1.0.
    """
    if alpha is None:
        return None
    counts = pd.Series(y_fold).value_counts()
    n_total = float(len(y_fold))
    n_classes = float(len(counts))
    raw_weights = {
        str(cls): ((n_total / (n_classes * float(cnt))) ** alpha)
        for cls, cnt in counts.items()
    }
    mean_w = float(np.mean(list(raw_weights.values())))
    return {cls: round(w / mean_w, 6) for cls, w in raw_weights.items()}


def build_stage2_pipeline(
    numeric_cols: list[str],
    class_weight: dict[str, float] | None,
    n_estimators: int = 250,
    learning_rate: float = 0.08,
    random_state: int = 42,
) -> Pipeline:
    """Create fold-isolated ColumnTransformer + LightGBM pipeline."""
    preprocessor = ColumnTransformer(
        transformers=[
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAL_COLS),
            ("num", "passthrough", numeric_cols),
        ],
        remainder="drop",
    )
    clf = LGBMClassifier(
        n_estimators=n_estimators,
        learning_rate=learning_rate,
        class_weight=class_weight,
        random_state=random_state,
        n_jobs=-1,
        verbose=-1,
    )
    return Pipeline([("preprocessor", preprocessor), ("clf", clf)])


def _get_unsw_train_sha256() -> dict[str, str]:
    p1 = RAW_DIR / "UNSW_NB15_training-set.csv"
    p2 = RAW_DIR / "UNSW_NB15_testing-set.csv"
    with open(p1, "rb") as f1, open(p2, "rb") as f2:
        c1, c2 = sum(1 for _ in f1), sum(1 for _ in f2)
    train_path = p2 if c1 < c2 else p1
    return {"filename": train_path.name, "sha256": sha256_file(train_path)}


def _save_research_artifacts(
    out_dir: Path,
    registry: dict[str, Any],
    fold_rows: list[dict[str, Any]],
    per_class_rows: list[dict[str, Any]],
    summary_rows: list[dict[str, Any]],
) -> None:
    """Save CSVs, charts, and Markdown report strictly inside out_dir (ml/experiments/v2/)."""
    summary_df = pd.DataFrame(summary_rows)
    folds_df = pd.DataFrame(fold_rows)
    per_class_df = pd.DataFrame(per_class_rows)

    summary_df.to_csv(out_dir / "experiment_comparison.csv", index=False)
    folds_df.to_csv(out_dir / "cv_fold_results.csv", index=False)
    per_class_df.to_csv(out_dir / "per_class_comparison.csv", index=False)

    # 1. Macro-F1 comparison chart with fold std error bars
    fig, ax = plt.subplots(figsize=(9, 5))
    x = np.arange(len(summary_df))
    bars = ax.bar(
        x,
        summary_df["macro_f1_mean"],
        yerr=summary_df["macro_f1_std"],
        capsize=5,
        color="#2563eb",
        alpha=0.9,
    )
    ax.set_xticks(x)
    ax.set_xticklabels(summary_df["strategy"])
    ax.set_ylabel("5-Fold Group-CV Macro-F1")
    ax.set_title("Stage 2 LightGBM: Macro-F1 Across Class-Weight Strategies (Mean ± SD)")
    ax.set_ylim(0.0, max(0.85, float(summary_df["macro_f1_mean"].max()) + 0.12))
    for bar, mean_val in zip(bars, summary_df["macro_f1_mean"]):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 0.015,
            f"{mean_val:.4f}",
            ha="center",
            fontsize=9,
        )
    plt.tight_layout()
    plt.savefig(out_dir / "macro_f1_comparison.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    # 2. Normal False-Positive Rate comparison chart
    fig, ax = plt.subplots(figsize=(9, 5))
    bars = ax.bar(
        x,
        summary_df["normal_fpr_mean"] * 100.0,
        yerr=summary_df["normal_fpr_std"] * 100.0,
        capsize=5,
        color="#0d9488",
        alpha=0.9,
    )
    ax.set_xticks(x)
    ax.set_xticklabels(summary_df["strategy"])
    ax.set_ylabel("Normal False-Positive Rate (%)")
    ax.set_title("Stage 2 LightGBM: Normal Traffic False-Positive Rate (Mean ± SD)")
    for bar, val in zip(bars, summary_df["normal_fpr_mean"] * 100.0):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 0.4,
            f"{val:.2f}%",
            ha="center",
            fontsize=9,
        )
    plt.tight_layout()
    plt.savefig(out_dir / "normal_fpr_comparison.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    # 3. Per-class Precision & Recall comparison chart
    classes = sorted(per_class_df["class_name"].unique().tolist())
    strategies = list(summary_df["strategy"])
    fig, axes = plt.subplots(1, 2, figsize=(16, 6), sharey=True)
    for ax_idx, metric_col, title in (
        (0, "precision_mean", "Per-Class Precision (5-Fold Mean)"),
        (1, "recall_mean", "Per-Class Recall (5-Fold Mean)"),
    ):
        piv = per_class_df.pivot(index="class_name", columns="strategy", values=metric_col).loc[
            classes, strategies
        ]
        piv.plot(kind="barh", ax=axes[ax_idx], width=0.8)
        axes[ax_idx].set_title(title)
        axes[ax_idx].set_xlabel(metric_col.replace("_mean", "").capitalize())
        axes[ax_idx].set_xlim(0.0, 1.05)
        axes[ax_idx].legend(title="Strategy", fontsize=8)
    plt.tight_layout()
    plt.savefig(out_dir / "per_class_precision_recall.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    # 4. Markdown research report
    champ = max(
        summary_rows,
        key=lambda r: (r["macro_f1_mean"], -r["normal_fpr_mean"]),
    )
    lines = [
        "# Stage 2 Class-Weight Optimization Report (UNSW-NB15 Training-Only 5-Fold Group CV)",
        "",
        f"- **Dataset:** UNSW-NB15 official training partition (`175,341` rows, `101,040` unique feature groups)",
        f"- **Validation:** `StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42)` (zero group overlap)",
        f"- **Provisional Champion (Training CV Only):** `{champ['strategy']}` "
        f"(Macro-F1 = `{champ['macro_f1_mean']:.4f} ± {champ['macro_f1_std']:.4f}`, "
        f"Normal FPR = `{champ['normal_fpr_mean']:.4f} ± {champ['normal_fpr_std']:.4f}`)",
        "",
        "## Strategy Comparison (Mean ± SD Across Folds)",
        "",
        "| Strategy | Accuracy | Macro-F1 | Weighted-F1 | Macro Prec | Macro Rec | Normal FPR | OvR PR-AUC | ECE | Train (s) |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in summary_rows:
        lines.append(
            f"| `{r['strategy']}` | {r['accuracy_mean']:.4f} ± {r['accuracy_std']:.4f} | "
            f"{r['macro_f1_mean']:.4f} ± {r['macro_f1_std']:.4f} | "
            f"{r['weighted_f1_mean']:.4f} ± {r['weighted_f1_std']:.4f} | "
            f"{r['macro_precision_mean']:.4f} | {r['macro_recall_mean']:.4f} | "
            f"{r['normal_fpr_mean']:.4f} ± {r['normal_fpr_std']:.4f} | "
            f"{r['ovr_pr_auc_mean']:.4f} | {r['ece_mean']:.4f} | {r['total_train_time_sec']:.1f} |"
        )
    lines.extend(
        [
            "",
            "> **Note:** Historical v1 official-test Macro-F1 (`0.5218`) is not directly comparable "
            "to these training-only group-CV scores. The official UNSW-NB15 test partition was not touched.",
        ]
    )
    (out_dir / "RESEARCH_REPORT.md").write_text("\n".join(lines), encoding="utf-8")


def run_experiments(
    smoke_test: bool = False,
    output_dir: Path | None = None,
    strategies_to_run: list[str] | None = None,
) -> dict[str, Any]:
    """Run group-aware CV experiments on UNSW-NB15 training partition and save registry."""
    out_dir = output_dir or V2_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    baseline_manifest = record_baseline_manifest(out_dir / "baseline_manifest.json")
    df, feature_cols = load_unsw_train_only()
    numeric_cols = [c for c in feature_cols if c not in CATEGORICAL_COLS]

    if smoke_test:
        sampled_parts = [
            g.sample(
                n=min(len(g), max(15, int(round(5000 * len(g) / len(df))))),
                random_state=42,
            )
            for _, g in df.groupby("attack_cat")
        ]
        df = pd.concat(sampled_parts, ignore_index=True)
        n_splits = 3
        n_estimators = 20
        selected_strategies = strategies_to_run or ["default", "balanced", "power_0.50"]
    else:
        n_splits = 5
        n_estimators = 250
        selected_strategies = strategies_to_run or list(STRATEGIES.keys())

    _, splits, val_manifest = build_group_cv_splits(
        df, feature_cols, n_splits=n_splits, random_state=42
    )
    val_manifest_path = out_dir / "validation_manifest.json"
    with open(val_manifest_path, "w", encoding="utf-8") as f:
        json.dump(val_manifest, f, indent=2)

    class_names = sorted(df["attack_cat"].unique().tolist())
    y_all = df["attack_cat"].to_numpy()
    X_all = df[feature_cols]

    experiments = []
    fold_rows = []
    per_class_rows = []
    summary_rows = []

    for strat_name in selected_strategies:
        alpha = STRATEGIES[strat_name]
        print(f"[Experiment] Running strategy='{strat_name}' ({n_splits} folds)...", flush=True)
        t_start = time.perf_counter()
        oof_pred = np.empty(len(df), dtype=object)
        oof_proba = np.zeros((len(df), len(class_names)), dtype=float)
        infer_time_total = 0.0
        fold_metrics_list = []
        fold_class_weights = []

        for fold_idx, (tr_idx, va_idx) in enumerate(splits):
            X_tr, X_va = X_all.iloc[tr_idx], X_all.iloc[va_idx]
            y_tr, y_va = y_all[tr_idx], y_all[va_idx]

            fold_weights = compute_power_class_weights(y_tr, alpha)
            fold_class_weights.append({"fold": fold_idx, "weights": fold_weights})

            t_fold = time.perf_counter()
            pipe = build_stage2_pipeline(
                numeric_cols=numeric_cols,
                class_weight=fold_weights,
                n_estimators=n_estimators,
                learning_rate=0.08,
                random_state=42,
            )
            pipe.fit(X_tr, y_tr)
            fold_train_sec = round(time.perf_counter() - t_fold, 3)

            t_inf = time.perf_counter()
            fold_proba_raw = pipe.predict_proba(X_va)
            fold_pred = pipe.predict(X_va)
            fold_infer_sec = time.perf_counter() - t_inf
            infer_time_total += fold_infer_sec

            # Align fold probabilities to global sorted class_names
            fold_proba = np.zeros((len(va_idx), len(class_names)), dtype=float)
            fold_classes = list(pipe.named_steps["clf"].classes_)
            for j, cls_name in enumerate(fold_classes):
                global_j = class_names.index(cls_name)
                fold_proba[:, global_j] = fold_proba_raw[:, j]

            oof_proba[va_idx] = fold_proba
            oof_pred[va_idx] = fold_pred

            fold_latency_ms = (fold_infer_sec / len(va_idx)) * 1000.0
            fm = evaluate_multiclass_predictions(
                y_true=y_va,
                y_pred=fold_pred,
                y_proba=fold_proba,
                class_names=class_names,
                inference_latency_ms=fold_latency_ms,
            )
            fm["fold"] = fold_idx
            fm["train_time_sec"] = fold_train_sec
            fold_metrics_list.append(fm)

            fold_rows.append(
                {
                    "strategy": strat_name,
                    "fold": fold_idx,
                    "accuracy": fm["accuracy"],
                    "macro_f1": fm["macro_f1"],
                    "weighted_f1": fm["weighted_f1"],
                    "macro_precision": fm["macro_precision"],
                    "macro_recall": fm["macro_recall"],
                    "normal_fpr": fm["normal_false_positive_rate"],
                    "ovr_pr_auc": fm["macro_ovr_pr_auc"],
                    "ece": fm["ece_10_bins"],
                    "train_time_sec": fold_train_sec,
                    "latency_ms_per_row": fm["inference_latency_ms_per_row"],
                }
            )

        train_sec = round(time.perf_counter() - t_start, 2)
        latency_ms = (infer_time_total / len(df)) * 1000.0
        oof_metrics = evaluate_multiclass_predictions(
            y_true=y_all,
            y_pred=oof_pred,
            y_proba=oof_proba,
            class_names=class_names,
            inference_latency_ms=latency_ms,
        )

        # Aggregate mean & std across folds
        def _mean_std(key: str) -> tuple[float, float]:
            vals = [m[key] for m in fold_metrics_list]
            return round(float(np.mean(vals)), 4), round(float(np.std(vals, ddof=1)), 4)

        acc_m, acc_s = _mean_std("accuracy")
        mf1_m, mf1_s = _mean_std("macro_f1")
        wf1_m, wf1_s = _mean_std("weighted_f1")
        mprec_m, mprec_s = _mean_std("macro_precision")
        mrec_m, mrec_s = _mean_std("macro_recall")
        fpr_m, fpr_s = _mean_std("normal_false_positive_rate")
        prauc_m, prauc_s = _mean_std("macro_ovr_pr_auc")
        ece_m, ece_s = _mean_std("ece_10_bins")
        lat_m, _ = _mean_std("inference_latency_ms_per_row")

        summary_rows.append(
            {
                "strategy": strat_name,
                "accuracy_mean": acc_m,
                "accuracy_std": acc_s,
                "macro_f1_mean": mf1_m,
                "macro_f1_std": mf1_s,
                "weighted_f1_mean": wf1_m,
                "weighted_f1_std": wf1_s,
                "macro_precision_mean": mprec_m,
                "macro_precision_std": mprec_s,
                "macro_recall_mean": mrec_m,
                "macro_recall_std": mrec_s,
                "normal_fpr_mean": fpr_m,
                "normal_fpr_std": fpr_s,
                "ovr_pr_auc_mean": prauc_m,
                "ovr_pr_auc_std": prauc_s,
                "ece_mean": ece_m,
                "ece_std": ece_s,
                "latency_ms_mean": lat_m,
                "total_train_time_sec": train_sec,
            }
        )

        for cls_name in class_names:
            p_vals = [m["per_class"][cls_name]["precision"] for m in fold_metrics_list]
            r_vals = [m["per_class"][cls_name]["recall"] for m in fold_metrics_list]
            f_vals = [m["per_class"][cls_name]["f1"] for m in fold_metrics_list]
            sup_total = sum(m["per_class"][cls_name]["support"] for m in fold_metrics_list)
            per_class_rows.append(
                {
                    "strategy": strat_name,
                    "class_name": cls_name,
                    "precision_mean": round(float(np.mean(p_vals)), 4),
                    "precision_std": round(float(np.std(p_vals, ddof=1)), 4),
                    "recall_mean": round(float(np.mean(r_vals)), 4),
                    "recall_std": round(float(np.std(r_vals, ddof=1)), 4),
                    "f1_mean": round(float(np.mean(f_vals)), 4),
                    "f1_std": round(float(np.std(f_vals, ddof=1)), 4),
                    "total_support": int(sup_total),
                }
            )

        experiments.append(
            {
                "experiment_id": f"stage2_lgbm_{strat_name}_{'smoke' if smoke_test else 'cv5'}",
                "dataset": "UNSW-NB15_training_only",
                "dataset_file": _get_unsw_train_sha256(),
                "feature_schema": f"{len(feature_cols)} features (3 OHE + {len(numeric_cols)} numeric)",
                "validation_manifest_path": str(val_manifest_path),
                "algorithm": "LGBMClassifier",
                "hyperparameters": {
                    "n_estimators": n_estimators,
                    "learning_rate": 0.08,
                    "n_splits": n_splits,
                },
                "class_weighting": strat_name,
                "fold_class_weights": fold_class_weights,
                "feature_set": "all_42",
                "random_seed": 42,
                "training_time_sec": train_sec,
                "cv_summary": summary_rows[-1],
                "fold_results": fold_metrics_list,
                "validation_metrics": oof_metrics,
                "artifact_paths": [],
                "library_versions": get_library_versions(),
                "machine_info": {
                    "platform": platform.platform(),
                    "processor": platform.processor(),
                    "cpu_count": os.cpu_count(),
                },
            }
        )

    registry = {
        "mode": "smoke_test" if smoke_test else "full_cv",
        "historical_v1_reference_note": (
            "v1 metrics below are historical official-test scores and are NOT directly "
            "comparable to training-only StratifiedGroupKFold CV scores."
        ),
        "historical_v1_multiclass_macro_f1": baseline_manifest.get("historical_v1_metrics", {})
        .get("stage2", {})
        .get("multiclass", {})
        .get("macro_f1"),
        "experiments": experiments,
    }
    registry_path = out_dir / "experiment_registry.json"
    with open(registry_path, "w", encoding="utf-8") as f:
        json.dump(registry, f, indent=2)

    _save_research_artifacts(out_dir, registry, fold_rows, per_class_rows, summary_rows)
    return registry


def main() -> None:
    parser = argparse.ArgumentParser(description="Stage 2 Group-CV Experiment Runner (v2)")
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Run fast smoke test on a 5,000-row stratified subset (3 folds, 20 trees).",
    )
    args = parser.parse_args()

    reg = run_experiments(smoke_test=args.smoke_test)
    print(f"Completed {len(reg['experiments'])} experiments (mode={reg['mode']}):")
    for exp in reg["experiments"]:
        s = exp["cv_summary"]
        print(
            f"  {exp['experiment_id']:<32} | Macro-F1={s['macro_f1_mean']:.4f}±{s['macro_f1_std']:.4f} "
            f"| Acc={s['accuracy_mean']:.4f} | NormalFPR={s['normal_fpr_mean']:.4f} "
            f"| Time={exp['training_time_sec']}s"
        )


if __name__ == "__main__":
    main()
