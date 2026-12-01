"""
Phase 3C.6: Stage 1 Policy Realism & Isolation Forest False-Positive Calibration.

Evaluates strictly on ml/artifacts/uci_train.csv (45,736 rows) using 5-fold
StratifiedGroupKFold (never touching uci_test.csv or production .joblib artifacts):
1. Feature availability audit (pre-decision, flow-observation, post-decision).
2. Policy classifier comparison across 4 feature sets (A_full_15, B_no_nat_12,
   C_pre_decision_2, D_flow_observation_9).
3. Isolation Forest quantile threshold calibration (0.2%, 0.5%, 1.0%, 2.0% tails)
   fitted strictly on 'allow' rows in each training fold.
4. Decision-rule comparison (supervised alone vs. 2.0% override vs. calibrated
   0.5% admin-review tier).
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
from sklearn.ensemble import IsolationForest
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    recall_score,
)
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.preprocessing import LabelEncoder
from sklearn.utils.class_weight import compute_sample_weight
from xgboost import XGBClassifier

from ml.experiments.v2.manifest import ARTIFACTS_DIR, V2_DIR, get_library_versions, sha256_file
from ml.experiments.v2.metrics_eval import compute_ece


OUT_DIR = V2_DIR / "stage1_reliability"
UCI_TRAIN_PATH = ARTIFACTS_DIR / "uci_train.csv"

UCI_RAW_11 = [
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

STAGE1_FEATURE_AUDIT = {
    "source_port": ("A_pre_decision", "Originating client port; known on first packet before firewall decision."),
    "destination_port": ("A_pre_decision", "Target service port; known on first packet before firewall decision."),
    "bytes_sent": ("B_flow_observation", "Outbound bytes transmitted by client during flow observation."),
    "pkts_sent": ("B_flow_observation", "Outbound packets sent by client during flow observation."),
    "elapsed_time_sec": ("B_flow_observation", "Session duration; known only during/after flow observation."),
    "bytes": ("B_flow_observation", "Bidirectional byte total (equals bytes_sent if inbound is blocked)."),
    "packets": ("B_flow_observation", "Bidirectional packet total (equals pkts_sent if inbound is blocked)."),
    "Bytes_Per_Packet": ("B_flow_observation", "bytes / (packets + 1e-6); flow packet density."),
    "Packets_Per_Sec": ("B_flow_observation", "packets / (elapsed_time_sec + 1e-3); flow burst velocity."),
    "nat_source_port": ("C_action_dependent", "Post-NAT source port; 0 in 99.9% deny / 100% drop (firewall outcome)."),
    "nat_destination_port": ("C_action_dependent", "Post-NAT destination port; 0 when blocked before NAT."),
    "NAT_Mismatch": ("C_action_dependent", "Derived from nat_destination_port == 0 or != destination_port."),
    "bytes_received": ("C_action_dependent", "Inbound reply bytes; 0 when firewall drops/denies before handshake."),
    "pkts_received": ("C_action_dependent", "Inbound reply packets; 0 when firewall blocks session."),
    "Byte_Ratio": ("C_action_dependent", "bytes_sent / (bytes_received + 1); directly inflated when bytes_received == 0."),
}

POLICY_CONFIGS: dict[str, dict[str, Any]] = {
    "A_full_15": {
        "features": list(STAGE1_FEATURE_AUDIT.keys()),
        "removed": [],
    },
    "B_no_nat_12": {
        "features": [
            c for c in STAGE1_FEATURE_AUDIT
            if c not in ("nat_source_port", "nat_destination_port", "NAT_Mismatch")
        ],
        "removed": ["nat_source_port", "nat_destination_port", "NAT_Mismatch"],
    },
    "C_pre_decision_2": {
        "features": ["source_port", "destination_port"],
        "removed": [c for c in STAGE1_FEATURE_AUDIT if c not in ("source_port", "destination_port")],
    },
    "D_flow_observation_9": {
        "features": [
            "source_port",
            "destination_port",
            "bytes",
            "bytes_sent",
            "packets",
            "pkts_sent",
            "elapsed_time_sec",
            "Bytes_Per_Packet",
            "Packets_Per_Sec",
        ],
        "removed": [
            "nat_source_port",
            "nat_destination_port",
            "NAT_Mismatch",
            "bytes_received",
            "pkts_received",
            "Byte_Ratio",
        ],
    },
}

TAIL_TARGETS = [0.002, 0.005, 0.010, 0.020]  # 0.2%, 0.5%, 1.0%, 2.0%


def build_uci_group_splits(
    df: pd.DataFrame,
    n_splits: int = 5,
    random_state: int = 42,
) -> tuple[np.ndarray, list[tuple[np.ndarray, np.ndarray]]]:
    """Group by complete 11 raw UCI features and stratify by action."""
    group_ids = pd.util.hash_pandas_object(df[UCI_RAW_11], index=False).to_numpy()
    sgkf = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=random_state)
    splits = list(sgkf.split(df[UCI_RAW_11], df["action"], groups=group_ids))
    return group_ids, splits


def fit_iforest_and_thresholds(
    X_train_allow: pd.DataFrame,
    tail_rates: list[float] = TAIL_TARGETS,
    random_state: int = 42,
) -> tuple[IsolationForest, dict[float, float]]:
    """
    Fit IsolationForest ONLY on 'allow' training rows and compute empirical
    score_samples quantile thresholds for each target tail FPR.
    """
    iso = IsolationForest(
        n_estimators=100,
        contamination=0.02,
        random_state=random_state,
        n_jobs=-1,
    )
    iso.fit(X_train_allow)
    train_scores = iso.score_samples(X_train_allow)
    thresholds = {
        rate: float(np.quantile(train_scores, rate))
        for rate in tail_rates
    }
    return iso, thresholds


def run_stage1_reliability_study(
    smoke_test: bool = False,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Run Stage 1 policy realism and IsolationForest calibration on uci_train.csv only."""
    out_dir = output_dir or OUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(UCI_TRAIN_PATH)
    if smoke_test:
        # Preserve all reset-both rows + stratified sample of other classes
        rb = df[df["action"] == "reset-both"]
        other = pd.concat(
            [
                g.sample(n=min(len(g), 1500), random_state=42)
                for cls_n, g in df[df["action"] != "reset-both"].groupby("action")
            ],
            ignore_index=True,
        )
        df = pd.concat([rb, other], ignore_index=True)
        n_splits = 3
        n_estimators = 25
    else:
        n_splits = 5
        n_estimators = 100

    group_ids, splits = build_uci_group_splits(df, n_splits=n_splits, random_state=42)
    le = LabelEncoder()
    y_all = le.fit_transform(df["action"])
    class_names = list(le.classes_)
    allow_idx = class_names.index("allow")
    reset_idx = class_names.index("reset-both")

    # Feature availability markdown
    audit_lines = [
        "# Stage 1 UCI Feature Availability Audit",
        "",
        "| Feature | Availability Category | Operational Meaning |",
        "| --- | --- | --- |",
    ]
    for feat, (cat, desc) in STAGE1_FEATURE_AUDIT.items():
        audit_lines.append(f"| `{feat}` | `{cat}` | {desc} |")
    (out_dir / "feature_availability_report.md").write_text("\n".join(audit_lines), encoding="utf-8")

    policy_summary = []
    per_class_rows = []
    fold_rows = []
    confusion_matrices = {}

    # Track full-feature OOF supervised predictions for Task 5 decision rules
    oof_full_pred_str = np.empty(len(df), dtype=object)

    t_start = time.perf_counter()
    for cfg_name, cfg in POLICY_CONFIGS.items():
        feats = cfg["features"]
        X_sub = df[feats]
        print(f"[Stage 1] Running {cfg_name} ({len(feats)} features, {n_splits} folds)...", flush=True)

        oof_pred = np.zeros(len(df), dtype=int)
        oof_proba = np.zeros((len(df), len(class_names)), dtype=float)
        fold_mf1, fold_acc, fold_rb_rec = [], [], []
        infer_total = 0.0
        t_cfg = time.perf_counter()

        for fold_idx, (tr_idx, va_idx) in enumerate(splits):
            X_tr, X_va = X_sub.iloc[tr_idx], X_sub.iloc[va_idx]
            y_tr, y_va = y_all[tr_idx], y_all[va_idx]

            weights = compute_sample_weight("balanced", y_tr)
            clf = XGBClassifier(
                n_estimators=n_estimators,
                learning_rate=0.1,
                max_depth=6,
                random_state=42,
                n_jobs=-1,
                eval_metric="mlogloss",
            )
            clf.fit(X_tr, y_tr, sample_weight=weights)

            t_inf = time.perf_counter()
            va_proba = clf.predict_proba(X_va)
            va_pred = clf.predict(X_va)
            infer_total += time.perf_counter() - t_inf

            oof_proba[va_idx] = va_proba
            oof_pred[va_idx] = va_pred

            mf1 = float(f1_score(y_va, va_pred, average="macro", zero_division=0))
            acc = float(accuracy_score(y_va, va_pred))
            rb_rec = float(recall_score(y_va, va_pred, labels=[reset_idx], average=None, zero_division=0)[0])
            fold_mf1.append(mf1)
            fold_acc.append(acc)
            fold_rb_rec.append(rb_rec)

            fold_rows.append({
                "config": cfg_name,
                "fold": fold_idx,
                "accuracy": round(acc, 4),
                "macro_f1": round(mf1, 4),
                "reset_both_recall": round(rb_rec, 4),
                "reset_both_support": int((y_va == reset_idx).sum()),
            })

        if cfg_name == "A_full_15":
            oof_full_pred_str = le.inverse_transform(oof_pred)

        rep = classification_report(y_all, oof_pred, target_names=class_names, output_dict=True, zero_division=0)
        cm = confusion_matrix(y_all, oof_pred).tolist()
        confusion_matrices[cfg_name] = cm

        for cls_name in class_names:
            per_class_rows.append({
                "config": cfg_name,
                "class_name": cls_name,
                "precision": round(float(rep[cls_name]["precision"]), 4),
                "recall": round(float(rep[cls_name]["recall"]), 4),
                "f1": round(float(rep[cls_name]["f1-score"]), 4),
                "support": int(rep[cls_name]["support"]),
            })

        policy_summary.append({
            "config": cfg_name,
            "n_features": len(feats),
            "removed_features": ", ".join(cfg["removed"]) if cfg["removed"] else "None",
            "accuracy_mean": round(float(np.mean(fold_acc)), 4),
            "accuracy_std": round(float(np.std(fold_acc, ddof=1)), 4),
            "macro_f1_mean": round(float(np.mean(fold_mf1)), 4),
            "macro_f1_std": round(float(np.std(fold_mf1, ddof=1)), 4),
            "reset_both_recall_mean": round(float(np.mean(fold_rb_rec)), 4),
            "reset_both_precision": round(float(rep["reset-both"]["precision"]), 4),
            "ece_10_bins": compute_ece(y_all, oof_proba, n_bins=10),
            "latency_ms_per_row": round((infer_total / len(df)) * 1000.0, 4),
            "train_time_sec": round(time.perf_counter() - t_cfg, 2),
        })

    # ------------------------------------------------------------------
    # Task 4: Isolation Forest False-Positive Calibration (Full 15 & No-NAT 12)
    # ------------------------------------------------------------------
    anomaly_rows = []
    oof_if_scores_full = np.zeros(len(df), dtype=float)
    oof_if_flags_full: dict[float, np.ndarray] = {r: np.zeros(len(df), dtype=bool) for r in TAIL_TARGETS}

    for if_cfg in ("A_full_15", "B_no_nat_12"):
        feats = POLICY_CONFIGS[if_cfg]["features"]
        X_sub = df[feats]
        fold_fprs: dict[float, list[float]] = {r: [] for r in TAIL_TARGETS}
        fold_nonallow_flags: dict[float, list[float]] = {r: [] for r in TAIL_TARGETS}

        for tr_idx, va_idx in splits:
            tr_allow_mask = df["action"].iloc[tr_idx].to_numpy() == "allow"
            X_tr_allow = X_sub.iloc[tr_idx].loc[tr_allow_mask]

            iso, thresh_map = fit_iforest_and_thresholds(X_tr_allow, TAIL_TARGETS, random_state=42)
            va_scores = iso.score_samples(X_sub.iloc[va_idx])
            va_actions = df["action"].iloc[va_idx].to_numpy()
            va_allow = va_actions == "allow"
            va_nonallow = ~va_allow

            if if_cfg == "A_full_15":
                oof_if_scores_full[va_idx] = va_scores

            for rate, tau in thresh_map.items():
                flagged = va_scores <= tau
                if if_cfg == "A_full_15":
                    oof_if_flags_full[rate][va_idx] = flagged
                fold_fprs[rate].append(float(flagged[va_allow].mean()) if np.any(va_allow) else 0.0)
                fold_nonallow_flags[rate].append(float(flagged[va_nonallow].mean()) if np.any(va_nonallow) else 0.0)

        for rate in TAIL_TARGETS:
            fpr_m = float(np.mean(fold_fprs[rate]))
            fpr_s = float(np.std(fold_fprs[rate], ddof=1))
            nonallow_m = float(np.mean(fold_nonallow_flags[rate]))
            anomaly_rows.append({
                "feature_set": if_cfg,
                "target_tail_rate": rate,
                "allow_fpr_mean": round(fpr_m, 5),
                "allow_fpr_std": round(fpr_s, 5),
                "alerts_per_1000_allow": round(fpr_m * 1000.0, 2),
                "non_allow_proxy_flag_rate": round(nonallow_m, 4),
            })

    # Task 5: Decision Rules Comparison on Full 15 OOF predictions
    true_actions = df["action"].to_numpy()
    allow_true = true_actions == "allow"
    pred_allow = oof_full_pred_str == "allow"
    rule_rows = [
        {
            "rule": "A_supervised_only",
            "quarantine_or_review_rate_on_allow": 0.0,
            "alerts_per_1000_allow": 0.0,
            "recommended_tier_for_flagged_allow": "None",
        },
        {
            "rule": "B_supervised_plus_2.0pct_override",
            "quarantine_or_review_rate_on_allow": round(float((pred_allow & oof_if_flags_full[0.020])[allow_true].mean()), 5),
            "alerts_per_1000_allow": round(float((pred_allow & oof_if_flags_full[0.020])[allow_true].mean()) * 1000.0, 2),
            "recommended_tier_for_flagged_allow": "Medium (Quarantine Override)",
        },
        {
            "rule": "C_supervised_plus_0.5pct_alert",
            "quarantine_or_review_rate_on_allow": round(float((pred_allow & oof_if_flags_full[0.005])[allow_true].mean()), 5),
            "alerts_per_1000_allow": round(float((pred_allow & oof_if_flags_full[0.005])[allow_true].mean()) * 1000.0, 2),
            "recommended_tier_for_flagged_allow": "Medium (Alert)",
        },
        {
            "rule": "D_calibrated_0.5pct_admin_review",
            "quarantine_or_review_rate_on_allow": round(float((pred_allow & oof_if_flags_full[0.005])[allow_true].mean()), 5),
            "alerts_per_1000_allow": round(float((pred_allow & oof_if_flags_full[0.005])[allow_true].mean()) * 1000.0, 2),
            "recommended_tier_for_flagged_allow": "Medium (Admin Review - Not Confirmed Exploit)",
        },
    ]

    # Save CSVs & JSON
    pd.DataFrame(policy_summary).to_csv(out_dir / "policy_feature_comparison.csv", index=False)
    pd.DataFrame(anomaly_rows).to_csv(out_dir / "anomaly_threshold_comparison.csv", index=False)
    pd.DataFrame(per_class_rows).to_csv(out_dir / "policy_per_class_metrics.csv", index=False)
    pd.DataFrame(fold_rows).to_csv(out_dir / "fold_results.csv", index=False)
    pd.DataFrame(rule_rows).to_csv(out_dir / "decision_rules_comparison.csv", index=False)
    with open(out_dir / "confusion_matrices.json", "w", encoding="utf-8") as f:
        json.dump({"class_names": class_names, "matrices": confusion_matrices}, f, indent=2)

    # Anomaly score distribution plot
    fig, ax = plt.subplots(figsize=(8.5, 5))
    ax.hist(oof_if_scores_full[allow_true], bins=60, density=True, alpha=0.65, label="allow (True)", color="#0d9488")
    ax.hist(oof_if_scores_full[~allow_true], bins=60, density=True, alpha=0.55, label="non-allow (deny/drop/reset-both)", color="#dc2626")
    ax.set_xlabel("IsolationForest score_samples() (Higher = More Normal)")
    ax.set_ylabel("Density")
    ax.set_title("Stage 1 IsolationForest Score Distribution (5-Fold Allow-Only Training CV)")
    ax.legend()
    plt.tight_layout()
    plt.savefig(out_dir / "anomaly_score_distributions.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    metadata = {
        "mode": "smoke_test" if smoke_test else "full_5fold_stage1",
        "dataset": "ml/artifacts/uci_train.csv only (official test uci_test.csv untouched)",
        "uci_train_sha256": sha256_file(UCI_TRAIN_PATH),
        "n_rows": int(len(df)),
        "reset_both_support": int((df["action"] == "reset-both").sum()),
        "runtime_sec": round(time.perf_counter() - t_start, 2),
        "library_versions": get_library_versions(),
    }
    with open(out_dir / "experiment_metadata.json", "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)

    lines = [
        "# Phase 3C.6: Stage 1 Policy Realism & Isolation Forest Calibration Report",
        "",
        f"- **Dataset:** `ml/artifacts/uci_train.csv` (`{len(df):,}` rows, `{metadata['reset_both_support']}` `reset-both` rows)",
        f"- **Validation:** `{n_splits}`-fold `StratifiedGroupKFold` grouped by 11 raw UCI features",
        "",
        "## Policy Feature Comparison",
        "",
        "| Config | Features | Accuracy | Macro-F1 | `reset-both` Recall | ECE |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in policy_summary:
        lines.append(
            f"| `{r['config']}` | {r['n_features']} | {r['accuracy_mean']:.4f} ± {r['accuracy_std']:.4f} | "
            f"{r['macro_f1_mean']:.4f} ± {r['macro_f1_std']:.4f} | {r['reset_both_recall_mean']:.4f} | {r['ece_10_bins']:.5f} |"
        )
    (out_dir / "RESEARCH_REPORT.md").write_text("\n".join(lines), encoding="utf-8")

    return {"policy": policy_summary, "anomaly": anomaly_rows, "rules": rule_rows, "metadata": metadata}


def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 3C.6 Stage 1 Reliability Study")
    parser.add_argument("--smoke-test", action="store_true")
    args = parser.parse_args()
    res = run_stage1_reliability_study(smoke_test=args.smoke_test)
    print("\n=== Policy Feature Comparison ===")
    for r in res["policy"]:
        print(f"  {r['config']:<22} | Macro-F1={r['macro_f1_mean']:.4f}±{r['macro_f1_std']:.4f} | Acc={r['accuracy_mean']:.4f} | RB_Rec={r['reset_both_recall_mean']:.4f}")
    print("\n=== Isolation Forest Tail Calibration ===")
    for r in res["anomaly"]:
        print(f"  {r['feature_set']:<14} | target={r['target_tail_rate']*100:4.1f}% | allow_FPR={r['allow_fpr_mean']*100:5.2f}% ({r['alerts_per_1000_allow']:5.1f}/1000) | proxy_non_allow={r['non_allow_proxy_flag_rate']:.4f}")


if __name__ == "__main__":
    main()
