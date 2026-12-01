"""
Phase 3C.4: Stage 2 Feature Availability Audit, Controlled Ablation & Generalization Study.

Evaluates 5 feature configurations (A-E) strictly on the UNSW-NB15 official
training partition using identical 5-fold StratifiedGroupKFold splits derived
from the complete 42-feature vectors (never recomputed on reduced subsets).
Also compares nested unified + isotonic decision policies and analyzes
conflicting-label duplicate ambiguity across configurations.
"""

import argparse
import json
import pickle
import time
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import StratifiedGroupKFold

from ml.experiments.v2.decision_reliability import (
    apply_binary_calibrator,
    compute_binary_ece,
    fit_binary_calibrator,
    gated_multiclass_predict,
    select_threshold_on_inner,
)
from ml.experiments.v2.manifest import (
    CATEGORICAL_COLS,
    V2_DIR,
    build_group_cv_splits,
    get_library_versions,
    load_unsw_train_only,
)
from ml.experiments.v2.metrics_eval import evaluate_multiclass_predictions
from ml.experiments.v2.run_stage2_experiments import compute_power_class_weights
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from lightgbm import LGBMClassifier


OUT_DIR = V2_DIR / "feature_ablation"

# Complete 42-feature availability classification (Task 2)
FEATURE_AUDIT: dict[str, dict[str, str]] = {
    # 1. Readily available basic flow metadata (13)
    "dur": {"category": "1_basic_flow", "rationale": "Flow duration; standard NetFlow/IPFIX field."},
    "proto": {"category": "1_basic_flow", "rationale": "L3/L4 protocol identifier; standard flow header."},
    "spkts": {"category": "1_basic_flow", "rationale": "Source-to-destination packet count; basic flow counter."},
    "dpkts": {"category": "1_basic_flow", "rationale": "Destination-to-source packet count; basic flow counter."},
    "sbytes": {"category": "1_basic_flow", "rationale": "Source-to-destination byte count; basic flow counter."},
    "dbytes": {"category": "1_basic_flow", "rationale": "Destination-to-source byte count; basic flow counter."},
    "rate": {"category": "1_basic_flow", "rationale": "Packets per second derived from dur and total packets."},
    "sload": {"category": "1_basic_flow", "rationale": "Source bits per second derived from sbytes and dur."},
    "dload": {"category": "1_basic_flow", "rationale": "Destination bits per second derived from dbytes and dur."},
    "smean": {"category": "1_basic_flow", "rationale": "Mean source packet size (sbytes / spkts)."},
    "dmean": {"category": "1_basic_flow", "rationale": "Mean destination packet size (dbytes / dpkts)."},
    "sinpkt": {"category": "1_basic_flow", "rationale": "Source inter-packet arrival time; flow timing stat."},
    "dinpkt": {"category": "1_basic_flow", "rationale": "Destination inter-packet arrival time; flow timing stat."},
    # 2. Requires stateful flow collection (18)
    "state": {"category": "2_stateful_flow", "rationale": "Connection state (FIN/CON/REQ/INT); stateful flow tracker."},
    "sloss": {"category": "2_stateful_flow", "rationale": "Source packet retransmissions/loss; stateful TCP tracking."},
    "dloss": {"category": "2_stateful_flow", "rationale": "Destination packet retransmissions/loss; stateful TCP tracking."},
    "sjit": {"category": "2_stateful_flow", "rationale": "Source jitter; requires per-packet timing state."},
    "djit": {"category": "2_stateful_flow", "rationale": "Destination jitter; requires per-packet timing state."},
    "swin": {"category": "2_stateful_flow", "rationale": "Source TCP advertised window; TCP header state."},
    "dwin": {"category": "2_stateful_flow", "rationale": "Destination TCP advertised window; TCP header state."},
    "tcprtt": {"category": "2_stateful_flow", "rationale": "TCP round-trip time (synack + ackdat); stateful handshake."},
    "synack": {"category": "2_stateful_flow", "rationale": "SYN to SYN-ACK delay; stateful handshake."},
    "ackdat": {"category": "2_stateful_flow", "rationale": "SYN-ACK to ACK delay; stateful handshake."},
    "ct_srv_src": {"category": "2_stateful_flow", "rationale": "Recent connections sharing service and src; sliding window."},
    "ct_dst_ltm": {"category": "2_stateful_flow", "rationale": "Recent connections to dst IP; sliding window."},
    "ct_src_dport_ltm": {"category": "2_stateful_flow", "rationale": "Recent connections from src IP to dport; sliding window."},
    "ct_dst_sport_ltm": {"category": "2_stateful_flow", "rationale": "Recent connections to dst IP from sport; sliding window."},
    "ct_dst_src_ltm": {"category": "2_stateful_flow", "rationale": "Recent connections between src and dst IP; sliding window."},
    "ct_src_ltm": {"category": "2_stateful_flow", "rationale": "Recent connections from src IP; sliding window."},
    "ct_srv_dst": {"category": "2_stateful_flow", "rationale": "Recent connections sharing service and dst; sliding window."},
    "is_sm_ips_ports": {"category": "2_stateful_flow", "rationale": "Indicator whether src/dst IPs and ports match."},
    # 3. Requires protocol-specific / L7 inspection (6)
    "service": {"category": "3_protocol_dpi", "rationale": "Detected application protocol (http/dns/ftp/ssh); L7/port inspection."},
    "trans_depth": {"category": "3_protocol_dpi", "rationale": "HTTP pipelined request depth; requires HTTP L7 parser."},
    "response_body_len": {"category": "3_protocol_dpi", "rationale": "Uncompressed HTTP response body length; requires HTTP parser."},
    "is_ftp_login": {"category": "3_protocol_dpi", "rationale": "FTP session login flag; requires FTP L7 inspection."},
    "ct_ftp_cmd": {"category": "3_protocol_dpi", "rationale": "FTP command count in flow; requires FTP L7 inspection."},
    "ct_flw_http_mthd": {"category": "3_protocol_dpi", "rationale": "HTTP GET/POST method count; requires HTTP L7 inspection."},
    # 4. Potentially collection-environment-specific (3)
    "sttl": {"category": "4_env_specific", "rationale": "Source IP TTL; strongly encodes UNSW-NB15 lab topology/OS (31 vs 254)."},
    "dttl": {"category": "4_env_specific", "rationale": "Destination IP TTL; encodes lab hop count/OS."},
    "ct_state_ttl": {"category": "4_env_specific", "rationale": "Composite of state and lab-specific sttl/dttl ranges."},
    # 5. Potentially unavailable at intended decision point (2)
    "stcpb": {"category": "5_unavailable_seq", "rationale": "Source TCP base sequence number; synthetic/Argus-only, absent in NetFlow."},
    "dtcpb": {"category": "5_unavailable_seq", "rationale": "Destination TCP base sequence number; absent in standard flow collectors."},
}


def build_feature_configurations(all_features: list[str]) -> dict[str, dict[str, Any]]:
    """Define the 5 controlled feature configurations A-E."""
    seq_cols = {"stcpb", "dtcpb"}
    ttl_cols = {"sttl", "dttl", "ct_state_ttl"}
    dpi_cols = {
        "service",
        "trans_depth",
        "response_body_len",
        "is_ftp_login",
        "ct_ftp_cmd",
        "ct_flw_http_mthd",
    }

    configs_removed = {
        "A_full_42": set(),
        "B_no_tcp_seq_40": seq_cols,
        "C_no_ttl_39": ttl_cols,
        "D_no_seq_no_ttl_37": seq_cols | ttl_cols,
        "E_realistic_flow_31": seq_cols | ttl_cols | dpi_cols,
    }

    out: dict[str, dict[str, Any]] = {}
    for name, removed in configs_removed.items():
        retained = [c for c in all_features if c not in removed]
        cat_cols = [c for c in CATEGORICAL_COLS if c in retained]
        num_cols = [c for c in retained if c not in cat_cols]
        out[name] = {
            "retained_features": retained,
            "removed_features": sorted(removed),
            "categorical_features": cat_cols,
            "numeric_features": num_cols,
            "n_features": len(retained),
        }
    return out


def build_subset_pipeline(
    cat_cols: list[str],
    num_cols: list[str],
    class_weight: dict[str, float] | None,
    n_estimators: int = 250,
    learning_rate: float = 0.08,
    random_state: int = 42,
) -> Pipeline:
    """Build a fresh ColumnTransformer + power_0.50 LightGBM pipeline for a feature subset."""
    transformers = []
    if cat_cols:
        transformers.append(
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), cat_cols)
        )
    transformers.append(("num", "passthrough", num_cols))
    preprocessor = ColumnTransformer(transformers=transformers, remainder="drop")
    clf = LGBMClassifier(
        n_estimators=n_estimators,
        learning_rate=learning_rate,
        class_weight=class_weight,
        random_state=random_state,
        n_jobs=-1,
        verbose=-1,
    )
    return Pipeline([("preprocessor", preprocessor), ("clf", clf)])


def analyze_conflicting_duplicates(
    df: pd.DataFrame, configs: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    """Analyze conflicting-label identical feature groups across full and reduced sets."""
    results: dict[str, Any] = {}
    for name, cfg in configs.items():
        feats = cfg["retained_features"]
        hashes = pd.util.hash_pandas_object(df[feats], index=False)
        tmp = pd.DataFrame({"h": hashes.values, "attack_cat": df["attack_cat"].values})
        nunique_per_group = tmp.groupby("h")["attack_cat"].nunique()
        conflict_hashes = set(nunique_per_group[nunique_per_group > 1].index)
        conflict_rows = tmp[tmp["h"].isin(conflict_hashes)]
        affected_classes = conflict_rows["attack_cat"].value_counts().to_dict()
        results[name] = {
            "n_features": len(feats),
            "unique_groups": int(len(nunique_per_group)),
            "conflicting_groups": int(len(conflict_hashes)),
            "rows_in_conflicting_groups": int(len(conflict_rows)),
            "share_of_dataset": round(float(len(conflict_rows) / len(df)), 4),
            "affected_attack_families": {str(k): int(v) for k, v in affected_classes.items()},
        }
    return results


def _align_proba(raw_proba: np.ndarray, fold_classes: list[str], global_classes: list[str]) -> np.ndarray:
    aligned = np.zeros((len(raw_proba), len(global_classes)), dtype=float)
    for j, cls_name in enumerate(fold_classes):
        aligned[:, global_classes.index(cls_name)] = raw_proba[:, j]
    return aligned


def run_ablation_study(
    smoke_test: bool = False,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Run controlled feature ablation + nested unified decision policy evaluation."""
    out_dir = output_dir or OUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    df, all_features = load_unsw_train_only()
    if smoke_test:
        sampled = [
            g.sample(n=min(len(g), max(15, int(round(4000 * len(g) / len(df))))), random_state=42)
            for _, g in df.groupby("attack_cat")
        ]
        df = pd.concat(sampled, ignore_index=True)
        n_splits = 3
        n_estimators = 25
    else:
        n_splits = 5
        n_estimators = 250

    configs = build_feature_configurations(all_features)

    # IMPORTANT: Always group using the COMPLETE 42-feature vectors
    group_ids, outer_splits, val_manifest = build_group_cv_splits(
        df, all_features, n_splits=n_splits, random_state=42
    )
    class_names = sorted(df["attack_cat"].unique().tolist())
    normal_idx = class_names.index("Normal")
    y_mc_all = df["attack_cat"].to_numpy()
    y_bin_all = df["label"].to_numpy()

    conflict_analysis = analyze_conflicting_duplicates(df, configs)

    with open(out_dir / "feature_configurations.json", "w", encoding="utf-8") as f:
        json.dump(configs, f, indent=2)
    with open(out_dir / "duplicate_conflict_analysis.json", "w", encoding="utf-8") as f:
        json.dump(conflict_analysis, f, indent=2)

    # Save Task 2 Feature Availability Report
    audit_lines = [
        "# UNSW-NB15 42-Feature Availability Audit",
        "",
        "| Feature | Category | Rationale |",
        "| --- | --- | --- |",
    ]
    for feat in all_features:
        info = FEATURE_AUDIT[feat]
        audit_lines.append(f"| `{feat}` | `{info['category']}` | {info['rationale']} |")
    (out_dir / "feature_availability_report.md").write_text("\n".join(audit_lines), encoding="utf-8")

    ablation_rows = []
    per_class_rows = []
    fold_rows = []
    policy_rows = []
    confusion_matrices: dict[str, Any] = {}

    t_global = time.perf_counter()
    for cfg_name, cfg in configs.items():
        feats = cfg["retained_features"]
        cat_cols = cfg["categorical_features"]
        num_cols = cfg["numeric_features"]
        X_sub = df[feats]
        print(f"[Ablation] Running {cfg_name} ({len(feats)} features, {n_splits} folds)...", flush=True)

        t_cfg = time.perf_counter()
        oof_pred = np.empty(len(df), dtype=object)
        oof_proba = np.zeros((len(df), len(class_names)), dtype=float)

        # Nested unified + isotonic policy OOF predictions
        oof_uni_cal = np.zeros(len(df), dtype=float)
        oof_policy_pred = np.empty(len(df), dtype=object)
        oof_policy_bin = np.zeros(len(df), dtype=int)
        fold_taus = []
        fold_metrics_list = []
        model_sizes = []
        infer_sec_total = 0.0

        for fold_idx, (tr_idx, va_idx) in enumerate(outer_splits):
            X_tr_out, X_va_out = X_sub.iloc[tr_idx], X_sub.iloc[va_idx]
            y_mc_tr_out, y_va_mc = y_mc_all[tr_idx], y_mc_all[va_idx]
            y_bin_tr_out = y_bin_all[tr_idx]
            g_tr_out = group_ids[tr_idx]

            # Inner 3-fold group split strictly on outer-train for isotonic + tau*
            inner_sgkf = StratifiedGroupKFold(n_splits=3, shuffle=True, random_state=42 + fold_idx)
            in_tr_rel, in_cal_rel = next(inner_sgkf.split(X_tr_out, y_mc_tr_out, groups=g_tr_out))
            X_in_tr, X_in_cal = X_tr_out.iloc[in_tr_rel], X_tr_out.iloc[in_cal_rel]
            y_mc_in_tr = y_mc_tr_out[in_tr_rel]
            y_bin_in_cal = y_bin_tr_out[in_cal_rel]

            in_w = compute_power_class_weights(y_mc_in_tr, 0.50)
            in_pipe = build_subset_pipeline(cat_cols, num_cols, in_w, n_estimators=n_estimators, random_state=42)
            in_pipe.fit(X_in_tr, y_mc_in_tr)
            p_in_cal = _align_proba(in_pipe.predict_proba(X_in_cal), list(in_pipe.named_steps["clf"].classes_), class_names)
            p_uni_in_cal = 1.0 - p_in_cal[:, normal_idx]

            iso_cal = fit_binary_calibrator(y_bin_in_cal, p_uni_in_cal, "isotonic")
            p_uni_in_iso = apply_binary_calibrator(iso_cal, p_uni_in_cal, "isotonic")
            tau_star = select_threshold_on_inner(y_bin_in_cal, p_uni_in_iso, target_fpr=0.05)
            fold_taus.append(tau_star)

            # Outer fold model fit on full outer-training split
            out_w = compute_power_class_weights(y_mc_tr_out, 0.50)
            t_fit = time.perf_counter()
            out_pipe = build_subset_pipeline(cat_cols, num_cols, out_w, n_estimators=n_estimators, random_state=42)
            out_pipe.fit(X_tr_out, y_mc_tr_out)
            fit_sec = round(time.perf_counter() - t_fit, 3)
            model_sizes.append(len(pickle.dumps(out_pipe)))

            t_inf = time.perf_counter()
            raw_va_proba = out_pipe.predict_proba(X_va_out)
            fold_pred = out_pipe.predict(X_va_out)
            inf_sec = time.perf_counter() - t_inf
            infer_sec_total += inf_sec

            va_proba = _align_proba(raw_va_proba, list(out_pipe.named_steps["clf"].classes_), class_names)
            oof_proba[va_idx] = va_proba
            oof_pred[va_idx] = fold_pred

            # Apply inner calibrator & tau* to untouched outer-validation fold
            p_uni_va_raw = 1.0 - va_proba[:, normal_idx]
            p_uni_va_iso = apply_binary_calibrator(iso_cal, p_uni_va_raw, "isotonic")
            oof_uni_cal[va_idx] = p_uni_va_iso
            pol_pred, _ = gated_multiclass_predict(p_uni_va_iso, va_proba, class_names, tau_star)
            oof_policy_pred[va_idx] = pol_pred
            oof_policy_bin[va_idx] = (p_uni_va_iso >= tau_star).astype(int)

            lat_ms = (inf_sec / len(va_idx)) * 1000.0
            fm = evaluate_multiclass_predictions(y_va_mc, fold_pred, va_proba, class_names, inference_latency_ms=lat_ms)
            fold_metrics_list.append(fm)
            fold_rows.append({
                "config": cfg_name,
                "fold": fold_idx,
                "accuracy": fm["accuracy"],
                "macro_f1": fm["macro_f1"],
                "normal_fpr": fm["normal_false_positive_rate"],
                "analysis_recall": fm["per_class"]["Analysis"]["recall"],
                "backdoor_recall": fm["per_class"]["Backdoor"]["recall"],
                "train_sec": fit_sec,
                "latency_ms_per_row": fm["inference_latency_ms_per_row"],
            })

        cfg_sec = round(time.perf_counter() - t_cfg, 2)
        lat_mean = (infer_sec_total / len(df)) * 1000.0
        oof_eval = evaluate_multiclass_predictions(
            y_mc_all, oof_pred, oof_proba, class_names,
            inference_latency_ms=lat_mean, model_size_bytes=int(np.mean(model_sizes)),
        )
        confusion_matrices[cfg_name] = oof_eval["confusion_matrix"]

        mf1_vals = [m["macro_f1"] for m in fold_metrics_list]
        acc_vals = [m["accuracy"] for m in fold_metrics_list]
        fpr_vals = [m["normal_false_positive_rate"] for m in fold_metrics_list]
        ablation_rows.append({
            "config": cfg_name,
            "n_features": len(feats),
            "accuracy_mean": round(float(np.mean(acc_vals)), 4),
            "accuracy_std": round(float(np.std(acc_vals, ddof=1)), 4),
            "macro_f1_mean": round(float(np.mean(mf1_vals)), 4),
            "macro_f1_std": round(float(np.std(mf1_vals, ddof=1)), 4),
            "normal_fpr_mean": round(float(np.mean(fpr_vals)), 4),
            "normal_fpr_std": round(float(np.std(fpr_vals, ddof=1)), 4),
            "latency_ms_per_row": round(lat_mean, 4),
            "model_size_bytes": int(np.mean(model_sizes)),
            "train_time_sec": cfg_sec,
        })

        for cls_name, stats in oof_eval["per_class"].items():
            per_class_rows.append({"config": cfg_name, "class_name": cls_name, **stats})

        # Unified decision policy metrics
        pol_eval = evaluate_multiclass_predictions(y_mc_all, oof_policy_pred, oof_proba, class_names, binary_preds=oof_policy_bin)
        policy_rows.append({
            "config": cfg_name,
            "n_features": len(feats),
            "mean_tau_star": round(float(np.mean(fold_taus)), 3),
            "normal_fpr": round(float((oof_policy_bin[y_bin_all == 0] == 1).mean()), 4),
            "binary_attack_recall": round(float(recall_score(y_bin_all, oof_policy_bin, zero_division=0)), 4),
            "binary_precision": round(float(precision_score(y_bin_all, oof_policy_bin, zero_division=0)), 4),
            "multiclass_macro_f1": pol_eval["macro_f1"],
            "accuracy": pol_eval["accuracy"],
            "analysis_precision": pol_eval["per_class"]["Analysis"]["precision"],
            "analysis_recall": pol_eval["per_class"]["Analysis"]["recall"],
            "backdoor_precision": pol_eval["per_class"]["Backdoor"]["precision"],
            "backdoor_recall": pol_eval["per_class"]["Backdoor"]["recall"],
            "binary_ece": compute_binary_ece(y_bin_all, oof_uni_cal),
            "latency_ms_per_row": round(lat_mean, 4),
        })

    # Save CSVs & JSON
    ab_df = pd.DataFrame(ablation_rows)
    ab_df.to_csv(out_dir / "ablation_comparison.csv", index=False)
    pd.DataFrame(per_class_rows).to_csv(out_dir / "per_class_ablation.csv", index=False)
    pd.DataFrame(fold_rows).to_csv(out_dir / "fold_ablation_results.csv", index=False)
    pol_df = pd.DataFrame(policy_rows)
    pol_df.to_csv(out_dir / "decision_policy_comparison.csv", index=False)
    with open(out_dir / "confusion_matrices.json", "w", encoding="utf-8") as f:
        json.dump({"class_names": class_names, "matrices": confusion_matrices}, f, indent=2)

    # Chart: Macro-F1 across A-E
    fig, ax = plt.subplots(figsize=(9.5, 5))
    x = np.arange(len(ab_df))
    bars = ax.bar(x, ab_df["macro_f1_mean"], yerr=ab_df["macro_f1_std"], capsize=5, color="#2563eb", alpha=0.9)
    ax.set_xticks(x)
    ax.set_xticklabels(ab_df["config"], rotation=15, ha="right")
    ax.set_ylabel("5-Fold Group-CV Macro-F1")
    ax.set_title("Stage 2 Feature Ablation: Multiclass Macro-F1 (Mean ± SD)")
    for b, val in zip(bars, ab_df["macro_f1_mean"]):
        ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.012, f"{val:.4f}", ha="center", fontsize=9)
    plt.tight_layout()
    plt.savefig(out_dir / "ablation_macro_f1_chart.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    metadata = {
        "mode": "smoke_test" if smoke_test else "full_5fold_ablation",
        "runtime_sec": round(time.perf_counter() - t_global, 2),
        "validation_manifest": val_manifest,
        "library_versions": get_library_versions(),
    }
    with open(out_dir / "experiment_metadata.json", "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)

    lines = [
        "# Phase 3C.4: Stage 2 Feature Ablation & Generalization Report",
        "",
        f"- **Mode:** `{metadata['mode']}` (`{n_splits}` group-aware folds grouped by complete 42-feature vector)",
        f"- **Total Runtime:** `{metadata['runtime_sec']}s`",
        "",
        "## Raw Multiclass Ablation (`power_0.50`)",
        "",
        "| Config | Features | Accuracy | Macro-F1 | Normal FPR | Latency (ms/row) | Size (MB) |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for _, r in ab_df.iterrows():
        lines.append(
            f"| `{r['config']}` | {r['n_features']} | {r['accuracy_mean']:.4f} ± {r['accuracy_std']:.4f} | "
            f"{r['macro_f1_mean']:.4f} ± {r['macro_f1_std']:.4f} | {r['normal_fpr_mean']:.4f} | "
            f"{r['latency_ms_per_row']:.4f} | {r['model_size_bytes'] / (1024*1024):.2f} |"
        )
    (out_dir / "RESEARCH_REPORT.md").write_text("\n".join(lines), encoding="utf-8")

    return {"ablation": ablation_rows, "policy": policy_rows, "conflicts": conflict_analysis, "metadata": metadata}


def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 3C.4 Stage 2 Feature Ablation")
    parser.add_argument("--smoke-test", action="store_true")
    args = parser.parse_args()
    res = run_ablation_study(smoke_test=args.smoke_test)
    for row in res["ablation"]:
        print(
            f"  {row['config']:<22} | feats={row['n_features']:2d} | Macro-F1={row['macro_f1_mean']:.4f}±{row['macro_f1_std']:.4f} "
            f"| Acc={row['accuracy_mean']:.4f} | FPR={row['normal_fpr_mean']:.4f}"
        )


if __name__ == "__main__":
    main()
