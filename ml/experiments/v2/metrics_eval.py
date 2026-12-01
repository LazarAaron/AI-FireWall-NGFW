"""
Reusable Evaluation Metrics Module for Stage 2 Experiments (Phase 3C.1).

Computes Accuracy, Macro-F1, Weighted-F1, per-class Precision/Recall/F1,
confusion matrix, Normal FPR, Binary PR-AUC, Multiclass OvR PR-AUC,
top-1 Expected Calibration Error (ECE), binary/multiclass disagreement rate,
and inference latency. Handles undefined precision/recall safely (zero_division=0).
"""

from typing import Any

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    classification_report,
    confusion_matrix,
    f1_score,
)
from sklearn.preprocessing import label_binarize


FOCUS_MINORITY_CLASSES = ("Analysis", "Backdoor", "DoS", "Fuzzers", "Shellcode", "Worms")


def compute_ece(y_true_idx: np.ndarray, probas: np.ndarray, n_bins: int = 10) -> float:
    """Compute 10-bin top-1 Expected Calibration Error (ECE)."""
    confidences = probas.max(axis=1)
    predictions = probas.argmax(axis=1)
    correct = (predictions == y_true_idx).astype(float)

    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    for lo, hi in zip(bins[:-1], bins[1:]):
        mask = (confidences > lo) & (confidences <= hi) if lo > 0 else (confidences >= lo) & (confidences <= hi)
        if np.any(mask):
            ece += float(mask.mean()) * abs(float(correct[mask].mean()) - float(confidences[mask].mean()))
    return round(float(ece), 5)


def evaluate_multiclass_predictions(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_proba: np.ndarray,
    class_names: list[str],
    binary_preds: np.ndarray | None = None,
    inference_latency_ms: float | None = None,
    model_size_bytes: int | None = None,
) -> dict[str, Any]:
    """Compute full multiclass evaluation dictionary with explicit zero-division handling."""
    acc = float(accuracy_score(y_true, y_pred))
    macro_f1 = float(f1_score(y_true, y_pred, average="macro", zero_division=0))
    weighted_f1 = float(f1_score(y_true, y_pred, average="weighted", zero_division=0))

    report = classification_report(
        y_true,
        y_pred,
        labels=class_names,
        output_dict=True,
        zero_division=0,
    )
    per_class = {
        cls_name: {
            "precision": round(float(report[cls_name]["precision"]), 4),
            "recall": round(float(report[cls_name]["recall"]), 4),
            "f1": round(float(report[cls_name]["f1-score"]), 4),
            "support": int(report[cls_name]["support"]),
        }
        for cls_name in class_names
    }

    cm = confusion_matrix(y_true, y_pred, labels=class_names).tolist()

    # Normal false-positive rate (fraction of true Normal predicted as any Attack)
    normal_mask = y_true == "Normal"
    normal_fpr = (
        float((y_pred[normal_mask] != "Normal").mean()) if np.any(normal_mask) else 0.0
    )

    # One-vs-Rest PR-AUC per class and macro average
    class_to_idx = {c: i for i, c in enumerate(class_names)}
    y_true_idx = np.array([class_to_idx[val] for val in y_true], dtype=int)
    y_bin_mat = label_binarize(y_true_idx, classes=list(range(len(class_names))))

    ovr_pr_auc: dict[str, float] = {}
    for i, cls_name in enumerate(class_names):
        if y_bin_mat[:, i].sum() > 0:
            ovr_pr_auc[cls_name] = round(
                float(average_precision_score(y_bin_mat[:, i], y_proba[:, i])), 4
            )
        else:
            ovr_pr_auc[cls_name] = 0.0
    macro_ovr_pr_auc = round(float(np.mean(list(ovr_pr_auc.values()))), 4)

    # Derived binary attack probability = 1 - P(Normal)
    normal_idx = class_to_idx.get("Normal")
    binary_pr_auc = None
    if normal_idx is not None:
        y_is_attack = (y_true != "Normal").astype(int)
        p_attack = 1.0 - y_proba[:, normal_idx]
        if y_is_attack.sum() > 0 and (1 - y_is_attack).sum() > 0:
            binary_pr_auc = round(float(average_precision_score(y_is_attack, p_attack)), 4)

    ece = compute_ece(y_true_idx, y_proba, n_bins=10)

    disagreement_rate = None
    if binary_preds is not None:
        disagreed = ((binary_preds == 1) & (y_pred == "Normal")) | (
            (binary_preds == 0) & (y_pred != "Normal")
        )
        disagreement_rate = round(float(disagreed.mean()), 4)

    focus_summary = {
        cls_name: per_class[cls_name]
        for cls_name in FOCUS_MINORITY_CLASSES
        if cls_name in per_class
    }

    return {
        "accuracy": round(acc, 4),
        "macro_f1": round(macro_f1, 4),
        "weighted_f1": round(weighted_f1, 4),
        "macro_precision": round(float(report["macro avg"]["precision"]), 4),
        "macro_recall": round(float(report["macro avg"]["recall"]), 4),
        "normal_false_positive_rate": round(normal_fpr, 4),
        "macro_ovr_pr_auc": macro_ovr_pr_auc,
        "binary_pr_auc_from_normal": binary_pr_auc,
        "ece_10_bins": ece,
        "binary_multiclass_disagreement_rate": disagreement_rate,
        "inference_latency_ms_per_row": (
            round(float(inference_latency_ms), 4) if inference_latency_ms is not None else None
        ),
        "model_size_bytes": model_size_bytes,
        "focus_minority_classes": focus_summary,
        "per_class": per_class,
        "ovr_pr_auc_per_class": ovr_pr_auc,
        "class_names": class_names,
        "confusion_matrix": cm,
    }
