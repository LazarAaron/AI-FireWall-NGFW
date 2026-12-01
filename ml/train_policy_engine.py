"""
Stage 1 Policy Engine & Zero-Day Anomaly Guard Training Script.

Implements Sections 4.1 and 4.3 of SPEC.md:
1. Load stratified train/test splits from Phase 1a (ml/artifacts/uci_train.csv, uci_test.csv).
2. Benchmark 4 models (Decision Tree, Random Forest, XGBoost, LightGBM) under 3 strategies:
   - Default (unweighted)
   - Balanced (class weights)
   - SMOTE + Balanced (imblearn.pipeline.Pipeline inside 5-fold stratified CV)
3. Print a benchmark comparison table (Macro-F1, reset-both recall, PR-AUC).
4. Select the champion model by Macro-F1 and reset-both recall, fit on full train set,
   evaluate on untouched test set, and save to ml/artifacts/stage1_policy_model.joblib.
5. Train an IsolationForest (contamination=0.02) ONLY on 'allow' training rows and save
   to ml/artifacts/stage1_anomaly_guard.joblib.
6. Create and save a SHAP TreeExplainer to ml/artifacts/stage1_shap_explainer.joblib.
7. Save all benchmark and test metrics to ml/artifacts/metrics.json.
"""

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import shap
from imblearn.over_sampling import SMOTE
from imblearn.pipeline import Pipeline as ImbPipeline
from lightgbm import LGBMClassifier
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.metrics import (
    average_precision_score,
    classification_report,
    confusion_matrix,
    f1_score,
    recall_score,
)
from sklearn.model_selection import StratifiedKFold
from sklearn.preprocessing import LabelEncoder, label_binarize
from sklearn.tree import DecisionTreeClassifier
from sklearn.utils.class_weight import compute_sample_weight
from xgboost import XGBClassifier


PROJECT_ROOT = Path(__file__).resolve().parent.parent
ARTIFACTS_DIR = PROJECT_ROOT / "ml" / "artifacts"
TRAIN_PATH = ARTIFACTS_DIR / "uci_train.csv"
TEST_PATH = ARTIFACTS_DIR / "uci_test.csv"
METRICS_PATH = ARTIFACTS_DIR / "metrics.json"


def build_pipeline(model_name: str, strategy: str, k_neighbors: int) -> ImbPipeline:
    """
    Build an imblearn Pipeline for a given model and imbalance strategy.
    Using ImbPipeline guarantees SMOTE runs strictly inside each training fold.
    """
    use_weights = strategy in ("Balanced", "SMOTE + Balanced")
    use_smote = strategy == "SMOTE + Balanced"

    if model_name == "Decision Tree":
        clf = DecisionTreeClassifier(
            class_weight="balanced" if use_weights else None,
            random_state=42,
        )
    elif model_name == "Random Forest":
        clf = RandomForestClassifier(
            n_estimators=100,
            class_weight="balanced" if use_weights else None,
            random_state=42,
            n_jobs=-1,
        )
    elif model_name == "XGBoost":
        # Note: XGBoost handles class imbalance via sample_weight in fit()
        clf = XGBClassifier(
            n_estimators=100,
            learning_rate=0.1,
            max_depth=6,
            random_state=42,
            n_jobs=-1,
            eval_metric="mlogloss",
        )
    elif model_name == "LightGBM":
        clf = LGBMClassifier(
            n_estimators=100,
            learning_rate=0.1,
            class_weight="balanced" if use_weights else None,
            random_state=42,
            n_jobs=-1,
            verbose=-1,
        )
    else:
        raise ValueError(f"Unknown model: {model_name}")

    steps = []
    if use_smote:
        steps.append(("smote", SMOTE(k_neighbors=k_neighbors, random_state=42)))
    steps.append(("clf", clf))

    return ImbPipeline(steps=steps)


def evaluate_cv(
    X: pd.DataFrame,
    y: np.ndarray,
    model_name: str,
    strategy: str,
    reset_both_idx: int,
    n_classes: int,
    k_neighbors: int,
) -> dict:
    """Run 5-fold stratified CV and return Macro-F1, reset-both recall, and Macro PR-AUC."""
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    oof_preds = np.zeros(len(y), dtype=int)
    oof_probas = np.zeros((len(y), n_classes), dtype=float)

    for train_idx, val_idx in skf.split(X, y):
        X_tr, X_val = X.iloc[train_idx], X.iloc[val_idx]
        y_tr = y[train_idx]

        pipe = build_pipeline(model_name, strategy, k_neighbors)

        # Pass balanced sample weights for XGBoost when using Balanced without SMOTE
        if model_name == "XGBoost" and strategy == "Balanced":
            weights = compute_sample_weight("balanced", y_tr)
            pipe.fit(X_tr, y_tr, clf__sample_weight=weights)
        else:
            pipe.fit(X_tr, y_tr)

        oof_preds[val_idx] = pipe.predict(X_val)
        oof_probas[val_idx] = pipe.predict_proba(X_val)

    macro_f1 = float(f1_score(y, oof_preds, average="macro"))
    reset_recall = float(
        recall_score(y, oof_preds, labels=[reset_both_idx], average=None)[0]
    )
    y_bin = label_binarize(y, classes=list(range(n_classes)))
    pr_auc = float(average_precision_score(y_bin, oof_probas, average="macro"))

    return {
        "model": model_name,
        "strategy": strategy,
        "macro_f1": round(macro_f1, 4),
        "reset_both_recall": round(reset_recall, 4),
        "pr_auc": round(pr_auc, 4),
    }


def main() -> None:
    if not TRAIN_PATH.exists() or not TEST_PATH.exists():
        raise FileNotFoundError(
            "Processed UCI splits not found. Run `python ml/preprocess_uci.py` first."
        )

    # 1. Load stratified train/test splits
    train_df = pd.read_csv(TRAIN_PATH)
    test_df = pd.read_csv(TEST_PATH)

    feature_cols = [c for c in train_df.columns if c != "action"]
    X_train = train_df[feature_cols]
    X_test = test_df[feature_cols]

    # Encode string labels ('allow', 'deny', 'drop', 'reset-both') to integers
    le = LabelEncoder()
    y_train = le.fit_transform(train_df["action"])
    y_test = le.transform(test_df["action"])
    class_names = list(le.classes_)
    reset_both_idx = class_names.index("reset-both")

    # Safely set SMOTE k_neighbors based on the smallest class count inside a 5-fold train split
    min_class_count = int(pd.Series(y_train).value_counts().min())
    min_fold_count = int(min_class_count * 4 / 5)
    safe_k = max(1, min(3, min_fold_count - 1))
    print(f"Loaded UCI splits: train={len(X_train):,}, test={len(X_test):,}")
    print(f"Classes: {class_names} | Safe SMOTE k_neighbors={safe_k}\n")

    # 2. Benchmark 4 models x 3 strategies using 5-fold stratified CV
    models = ["Decision Tree", "Random Forest", "XGBoost", "LightGBM"]
    strategies = ["Default", "Balanced", "SMOTE + Balanced"]
    benchmark_results = []

    print("=== Stage 1: 5-Fold Stratified CV Benchmark ===")
    for model_name in models:
        for strategy in strategies:
            print(f"  -> Running {model_name:<14} | Strategy: {strategy} ...", flush=True)
            res = evaluate_cv(
                X_train,
                y_train,
                model_name,
                strategy,
                reset_both_idx,
                len(class_names),
                safe_k,
            )
            benchmark_results.append(res)

    # 3. Print formatted benchmark table
    print("\n=== Benchmark Results (5-Fold Stratified CV) ===")
    header = f"{'Model':<16} | {'Strategy':<18} | {'Macro-F1':>8} | {'reset-both Recall':>17} | {'PR-AUC':>8}"
    print(header)
    print("-" * len(header))
    for row in benchmark_results:
        print(
            f"{row['model']:<16} | {row['strategy']:<18} | "
            f"{row['macro_f1']:>8.4f} | {row['reset_both_recall']:>17.4f} | {row['pr_auc']:>8.4f}"
        )

    # 4. Pick champion by combined Macro-F1 and reset-both recall
    champion = max(
        benchmark_results,
        key=lambda r: 0.5 * r["macro_f1"] + 0.5 * r["reset_both_recall"],
    )
    print(
        f"\nChampion Selected: {champion['model']} ({champion['strategy']}) "
        f"[Macro-F1={champion['macro_f1']:.4f}, reset-both Recall={champion['reset_both_recall']:.4f}]"
    )

    # Fit champion on full training set
    champion_pipe = build_pipeline(champion["model"], champion["strategy"], safe_k)
    if champion["model"] == "XGBoost" and champion["strategy"] == "Balanced":
        weights = compute_sample_weight("balanced", y_train)
        champion_pipe.fit(X_train, y_train, clf__sample_weight=weights)
    else:
        champion_pipe.fit(X_train, y_train)

    # Evaluate on untouched holdout test set
    test_preds = champion_pipe.predict(X_test)
    test_probas = champion_pipe.predict_proba(X_test)
    test_macro_f1 = float(f1_score(y_test, test_preds, average="macro"))
    test_reset_recall = float(
        recall_score(y_test, test_preds, labels=[reset_both_idx], average=None)[0]
    )
    y_test_bin = label_binarize(y_test, classes=list(range(len(class_names))))
    test_pr_auc = float(average_precision_score(y_test_bin, test_probas, average="macro"))
    cm = confusion_matrix(y_test, test_preds).tolist()

    print("\n=== Champion Evaluation on Untouched Test Set ===")
    print(classification_report(y_test, test_preds, target_names=class_names, digits=4))
    print(f"Test Macro-F1:          {test_macro_f1:.4f}")
    print(f"Test reset-both Recall: {test_reset_recall:.4f}")
    print(f"Test Macro PR-AUC:      {test_pr_auc:.4f}")

    # Save champion model bundle
    policy_model_path = ARTIFACTS_DIR / "stage1_policy_model.joblib"
    joblib.dump(
        {
            "pipeline": champion_pipe,
            "classifier": champion_pipe.named_steps["clf"],
            "label_encoder": le,
            "feature_names": feature_cols,
            "model_name": champion["model"],
            "strategy": champion["strategy"],
        },
        policy_model_path,
    )
    print(f"\nSaved Stage 1 champion model -> {policy_model_path}")

    # 5. Train IsolationForest ONLY on verified 'allow' training rows
    print("Training IsolationForest (contamination=0.02) on 'allow' rows...", flush=True)
    allow_mask = train_df["action"] == "allow"
    X_train_allow = X_train.loc[allow_mask]

    iso_forest = IsolationForest(
        contamination=0.02,
        random_state=42,
        n_jobs=-1,
    )
    iso_forest.fit(X_train_allow)

    # Store decision_function range on normal training flows for score normalization
    allow_scores = iso_forest.decision_function(X_train_allow)
    anomaly_guard_path = ARTIFACTS_DIR / "stage1_anomaly_guard.joblib"
    joblib.dump(
        {
            "model": iso_forest,
            "feature_names": feature_cols,
            "score_min": float(np.percentile(allow_scores, 1)),
            "score_max": float(np.percentile(allow_scores, 99)),
        },
        anomaly_guard_path,
    )
    print(f"Saved IsolationForest anomaly guard -> {anomaly_guard_path}")

    # 6. Create and save SHAP TreeExplainer for the champion's tree classifier
    print("Building SHAP TreeExplainer for Stage 1 champion...", flush=True)
    champion_clf = champion_pipe.named_steps["clf"]
    explainer = shap.TreeExplainer(champion_clf)
    explainer_path = ARTIFACTS_DIR / "stage1_shap_explainer.joblib"
    joblib.dump(explainer, explainer_path)
    print(f"Saved SHAP TreeExplainer -> {explainer_path}")

    # 7. Save all metrics to ml/artifacts/metrics.json
    existing_metrics = {}
    if METRICS_PATH.exists():
        with open(METRICS_PATH, "r", encoding="utf-8") as f:
            existing_metrics = json.load(f)

    existing_metrics["stage1"] = {
        "cv_benchmark": benchmark_results,
        "champion": {
            "model": champion["model"],
            "strategy": champion["strategy"],
            "cv_macro_f1": champion["macro_f1"],
            "cv_reset_both_recall": champion["reset_both_recall"],
            "cv_pr_auc": champion["pr_auc"],
        },
        "test_evaluation": {
            "macro_f1": round(test_macro_f1, 4),
            "reset_both_recall": round(test_reset_recall, 4),
            "pr_auc": round(test_pr_auc, 4),
            "class_names": class_names,
            "confusion_matrix": cm,
        },
        "isolation_forest": {
            "contamination": 0.02,
            "trained_on_allow_rows": int(allow_mask.sum()),
        },
    }

    with open(METRICS_PATH, "w", encoding="utf-8") as f:
        json.dump(existing_metrics, f, indent=2)
    print(f"Saved metrics -> {METRICS_PATH}")


if __name__ == "__main__":
    main()
