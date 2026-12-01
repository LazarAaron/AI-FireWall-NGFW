"""
Evaluation Figures & Demo Flow Generator (Phase 1d).

Generates 4 high-resolution (300 DPI) PNG figures in reports/figures/:
1. uci_confusion_matrices.png      — UCI normalized confusion matrix: Default vs. Champion
2. model_macro_f1_comparison.png   — Stage 1 4-model x 3-strategy Macro-F1 bar chart
3. unsw_per_class_recall_heatmap.png — UNSW-NB15 per-class Precision/Recall/F1 heatmap
4. shap_global_importance.png      — Global SHAP feature importance summary (Stage 1)

Also creates data/sample_demo_flows.json with 100 curated unseen test flows
(50 Stage 1 UCI test rows + 50 Stage 2 UNSW-NB15 test rows) for the live simulator.
"""

import json
from pathlib import Path

import joblib
import matplotlib
matplotlib.use("Agg")  # Non-interactive backend for headless PNG export
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
import shap
from sklearn.metrics import confusion_matrix
from xgboost import XGBClassifier


PROJECT_ROOT = Path(__file__).resolve().parent.parent
ARTIFACTS_DIR = PROJECT_ROOT / "ml" / "artifacts"
RAW_DIR = PROJECT_ROOT / "data" / "raw"
FIGURES_DIR = PROJECT_ROOT / "reports" / "figures"
DEMO_FLOWS_PATH = PROJECT_ROOT / "data" / "sample_demo_flows.json"
METRICS_PATH = ARTIFACTS_DIR / "metrics.json"

UCI_RAW_FEATURE_COLS = [
    "source_port",
    "destination_port",
    "nat_source_port",
    "nat_destination_port",
    "bytes",
    "bytes_sent",
    "bytes_received",
    "packets",
    "pkts_sent",
    "pkts_received",
    "elapsed_time_sec",
]


def plot_uci_confusion_matrices(uci_train: pd.DataFrame, uci_test: pd.DataFrame, stage1_bundle: dict) -> None:
    """Plot normalized confusion matrices comparing unweighted Default vs. Stage 1 Champion."""
    feature_cols = stage1_bundle["feature_names"]
    le = stage1_bundle["label_encoder"]
    class_names = list(le.classes_)

    X_train = uci_train[feature_cols]
    y_train = le.transform(uci_train["action"])
    X_test = uci_test[feature_cols]
    y_test = le.transform(uci_test["action"])

    # Fit an unweighted Default XGBoost baseline to illustrate the Accuracy Trap
    baseline_xgb = XGBClassifier(
        n_estimators=100,
        learning_rate=0.1,
        max_depth=6,
        random_state=42,
        n_jobs=-1,
        eval_metric="mlogloss",
    )
    baseline_xgb.fit(X_train, y_train)
    baseline_preds = baseline_xgb.predict(X_test)
    champion_preds = stage1_bundle["pipeline"].predict(X_test)

    cm_before = confusion_matrix(y_test, baseline_preds, normalize="true")
    cm_after = confusion_matrix(y_test, champion_preds, normalize="true")

    fig, axes = plt.subplots(1, 2, figsize=(13, 5.2))
    sns.heatmap(
        cm_before,
        annot=True,
        fmt=".2%",
        cmap="Blues",
        xticklabels=class_names,
        yticklabels=class_names,
        ax=axes[0],
        cbar=False,
    )
    axes[0].set_title("Before Balancing: Default XGBoost\n(Accuracy Trap on reset-both)")
    axes[0].set_xlabel("Predicted Action")
    axes[0].set_ylabel("True Action")

    sns.heatmap(
        cm_after,
        annot=True,
        fmt=".2%",
        cmap="Greens",
        xticklabels=class_names,
        yticklabels=class_names,
        ax=axes[1],
        cbar=False,
    )
    axes[1].set_title(
        f"After Balancing: {stage1_bundle['model_name']} ({stage1_bundle['strategy']})\n"
        "(Stage 1 Production Champion)"
    )
    axes[1].set_xlabel("Predicted Action")
    axes[1].set_ylabel("True Action")

    plt.tight_layout()
    out_path = FIGURES_DIR / "uci_confusion_matrices.png"
    plt.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved -> {out_path}")


def plot_macro_f1_comparison(metrics: dict) -> None:
    """Plot grouped bar chart of 5-fold CV Macro-F1 across 4 models and 3 strategies."""
    cv_df = pd.DataFrame(metrics["stage1"]["cv_benchmark"])

    fig, ax = plt.subplots(figsize=(10.5, 5.5))
    sns.barplot(
        data=cv_df,
        x="model",
        y="macro_f1",
        hue="strategy",
        palette="viridis",
        ax=ax,
    )
    ax.set_title("Stage 1 Policy Engine: 5-Fold CV Macro-F1 by Model & Imbalance Strategy")
    ax.set_xlabel("Model Architecture")
    ax.set_ylabel("Macro-F1 Score")
    ax.set_ylim(0.70, 1.00)
    ax.legend(title="Imbalance Strategy", loc="lower right")

    for container in ax.containers:
        ax.bar_label(container, fmt="%.3f", fontsize=8, padding=2)

    plt.tight_layout()
    out_path = FIGURES_DIR / "model_macro_f1_comparison.png"
    plt.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved -> {out_path}")


def plot_unsw_recall_heatmap(metrics: dict) -> None:
    """Plot per-class Precision, Recall, and F1-Score heatmap for UNSW-NB15."""
    report = metrics["stage2"]["multiclass"]["classification_report"]
    classes = metrics["stage2"]["multiclass"]["classes"]

    rows = []
    for cls_name in classes:
        cls_metrics = report[cls_name]
        rows.append(
            {
                "Attack Family": cls_name,
                "Precision": cls_metrics["precision"],
                "Recall": cls_metrics["recall"],
                "F1-Score": cls_metrics["f1-score"],
            }
        )
    heatmap_df = pd.DataFrame(rows).set_index("Attack Family")

    fig, ax = plt.subplots(figsize=(8, 6.2))
    sns.heatmap(
        heatmap_df,
        annot=True,
        fmt=".3f",
        cmap="YlGnBu",
        vmin=0.0,
        vmax=1.0,
        linewidths=0.5,
        ax=ax,
    )
    ax.set_title("Stage 2 UNSW-NB15 Multi-Class Performance (Per-Class Recall Focus)")
    ax.set_ylabel("Attack Category")

    plt.tight_layout()
    out_path = FIGURES_DIR / "unsw_per_class_recall_heatmap.png"
    plt.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved -> {out_path}")


def plot_global_shap_importance(uci_test: pd.DataFrame, stage1_bundle: dict, explainer: shap.TreeExplainer) -> None:
    """Plot global mean |SHAP| feature importance across Stage 1 test flows."""
    feature_cols = stage1_bundle["feature_names"]
    class_names = list(stage1_bundle["label_encoder"].classes_)

    # Sample up to 1,000 test rows (always keeping all reset-both test rows)
    reset_rows = uci_test[uci_test["action"] == "reset-both"]
    other_rows = uci_test[uci_test["action"] != "reset-both"].sample(
        n=min(989, len(uci_test[uci_test["action"] != "reset-both"])),
        random_state=42,
    )
    sample_df = pd.concat([reset_rows, other_rows], ignore_index=True)
    X_sample = sample_df[feature_cols]

    shap_values = explainer.shap_values(X_sample)

    # Handle both list-of-arrays (N, F) and 3D ndarray (N, F, C)
    if isinstance(shap_values, list):
        # Mean absolute SHAP value across all samples and all classes
        mean_abs_shap = np.mean([np.abs(sv).mean(axis=0) for sv in shap_values], axis=0)
    elif shap_values.ndim == 3:
        mean_abs_shap = np.abs(shap_values).mean(axis=(0, 2))
    else:
        mean_abs_shap = np.abs(shap_values).mean(axis=0)

    importance_df = pd.DataFrame(
        {"Feature": feature_cols, "Mean |SHAP Value|": mean_abs_shap}
    ).sort_values("Mean |SHAP Value|", ascending=True)

    fig, ax = plt.subplots(figsize=(9.5, 6))
    ax.barh(importance_df["Feature"], importance_df["Mean |SHAP Value|"], color="#2563eb")
    ax.set_title(
        f"Stage 1 Global SHAP Feature Importance ({', '.join(class_names)})"
    )
    ax.set_xlabel("Mean |SHAP Value| (Impact on Policy Prediction)")
    ax.set_ylabel("Flow Feature")

    plt.tight_layout()
    out_path = FIGURES_DIR / "shap_global_importance.png"
    plt.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved -> {out_path}")


def build_demo_flows(uci_test: pd.DataFrame) -> None:
    """Create data/sample_demo_flows.json with 100 unseen test rows (50 Stage 1 + 50 Stage 2)."""
    # --- 50 Stage 1 rows from uci_test.csv ---
    s1_quotas = {"allow": 25, "deny": 10, "drop": 10, "reset-both": 5}
    s1_records = []
    for label, count in s1_quotas.items():
        subset = uci_test[uci_test["action"] == label].sample(
            n=min(count, len(uci_test[uci_test["action"] == label])),
            random_state=42,
        )
        for _, row in subset.iterrows():
            payload = {col: int(row[col]) for col in UCI_RAW_FEATURE_COLS}
            s1_records.append(
                {
                    "stage": 1,
                    "source_dataset": "UCI_Firewall",
                    "ground_truth": str(row["action"]),
                    "features": payload,
                }
            )

    # --- 50 Stage 2 rows from true UNSW-NB15 test partition ---
    train_raw = pd.read_csv(RAW_DIR / "UNSW_NB15_training-set.csv")
    test_raw = pd.read_csv(RAW_DIR / "UNSW_NB15_testing-set.csv")
    if len(train_raw) < len(test_raw):
        test_raw = train_raw  # Apply same swap-guard so we strictly sample test rows

    test_raw.columns = test_raw.columns.str.strip()
    if "id" in test_raw.columns:
        test_raw = test_raw.drop(columns=["id"])
    for col in ["proto", "service", "state"]:
        test_raw[col] = test_raw[col].astype(str).str.strip().str.lower()
    test_raw["service"] = test_raw["service"].replace("-", "unknown")
    test_raw["attack_cat"] = test_raw["attack_cat"].astype(str).str.strip()

    unsw_feature_cols = [c for c in test_raw.columns if c not in ("label", "attack_cat")]

    s2_quotas = {
        "Normal": 20,
        "Exploits": 6,
        "DoS": 5,
        "Generic": 5,
        "Reconnaissance": 4,
        "Fuzzers": 4,
        "Backdoor": 2,
        "Analysis": 2,
        "Shellcode": 1,
        "Worms": 1,
    }
    s2_records = []
    for cat, count in s2_quotas.items():
        cat_df = test_raw[test_raw["attack_cat"] == cat]
        sampled = cat_df.sample(n=min(count, len(cat_df)), random_state=42)
        for _, row in sampled.iterrows():
            payload = {}
            for col in unsw_feature_cols:
                val = row[col]
                if col in ("proto", "service", "state"):
                    payload[col] = str(val)
                elif pd.api.types.is_integer_dtype(test_raw[col]):
                    payload[col] = int(val)
                else:
                    payload[col] = float(val)
            s2_records.append(
                {
                    "stage": 2,
                    "source_dataset": "UNSW_NB15",
                    "ground_truth": str(row["attack_cat"]),
                    "is_attack": int(row["label"]),
                    "features": payload,
                }
            )

    # Combine and deterministically shuffle all 100 unseen test flows
    all_flows = s1_records + s2_records
    rng = np.random.default_rng(seed=42)
    indices = rng.permutation(len(all_flows))
    shuffled_flows = [all_flows[i] for i in indices]

    DEMO_FLOWS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(DEMO_FLOWS_PATH, "w", encoding="utf-8") as f:
        json.dump(shuffled_flows, f, indent=2)

    print(
        f"Saved {len(shuffled_flows)} unseen demo flows "
        f"({len(s1_records)} Stage 1 + {len(s2_records)} Stage 2) -> {DEMO_FLOWS_PATH}"
    )


def main() -> None:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    uci_train = pd.read_csv(ARTIFACTS_DIR / "uci_train.csv")
    uci_test = pd.read_csv(ARTIFACTS_DIR / "uci_test.csv")
    stage1_bundle = joblib.load(ARTIFACTS_DIR / "stage1_policy_model.joblib")
    explainer = joblib.load(ARTIFACTS_DIR / "stage1_shap_explainer.joblib")

    with open(METRICS_PATH, "r", encoding="utf-8") as f:
        metrics = json.load(f)

    plot_uci_confusion_matrices(uci_train, uci_test, stage1_bundle)
    plot_macro_f1_comparison(metrics)
    plot_unsw_recall_heatmap(metrics)
    plot_global_shap_importance(uci_test, stage1_bundle, explainer)
    build_demo_flows(uci_test)


if __name__ == "__main__":
    main()
