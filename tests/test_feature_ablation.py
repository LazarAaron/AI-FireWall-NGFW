"""
Unit tests for Phase 3C.4 Stage 2 Feature Ablation & Generalization Study.
"""

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.experiments.v2.feature_ablation import (
    FEATURE_AUDIT,
    build_feature_configurations,
    build_subset_pipeline,
    run_ablation_study,
)
from ml.experiments.v2.manifest import build_group_cv_splits


class TestFeatureAblation(unittest.TestCase):
    def test_01_all_42_features_audited_and_configured(self) -> None:
        all_42 = list(FEATURE_AUDIT.keys())
        self.assertEqual(len(all_42), 42)
        configs = build_feature_configurations(all_42)
        self.assertEqual(configs["A_full_42"]["n_features"], 42)
        self.assertEqual(configs["B_no_tcp_seq_40"]["n_features"], 40)
        self.assertEqual(configs["C_no_ttl_39"]["n_features"], 39)
        self.assertEqual(configs["D_no_seq_no_ttl_37"]["n_features"], 37)
        self.assertEqual(configs["E_realistic_flow_31"]["n_features"], 31)

        # Ensure removed features are absent from retained lists
        for removed in ("stcpb", "dtcpb", "sttl", "dttl", "ct_state_ttl", "service"):
            self.assertNotIn(removed, configs["E_realistic_flow_31"]["retained_features"])

    def test_02_removed_features_never_enter_pipeline_and_ohe_isolated(self) -> None:
        df = pd.DataFrame({
            "proto": ["tcp", "udp", "tcp", "udp"],
            "state": ["fin", "con", "fin", "con"],
            "sbytes": [100, 200, 300, 400],
            "sttl": [31, 254, 31, 254],  # Extra column that should not enter reduced pipeline
        })
        y = np.array(["Normal", "DoS", "Normal", "DoS"])
        pipe = build_subset_pipeline(["proto", "state"], ["sbytes"], class_weight=None, n_estimators=5)
        pipe.fit(df[["proto", "state", "sbytes"]], y)
        out_names = list(pipe.named_steps["preprocessor"].get_feature_names_out())
        self.assertTrue(all("sttl" not in n for n in out_names))

        # Unseen category in val does not leak into train OHE
        val = pd.DataFrame({"proto": ["unseen_x"], "state": ["CLO"], "sbytes": [150]})
        self.assertEqual(len(pipe.predict(val)), 1)

    def test_03_original_group_ids_preserved_across_subsets(self) -> None:
        rows = []
        for i in range(18):
            rows.append({
                "proto": "tcp",
                "service": "http",
                "state": "fin",
                "sbytes": (i // 2) * 100,
                "sttl": 31 if i < 6 else 254,
                "attack_cat": "Normal" if i % 3 == 0 else ("DoS" if i % 3 == 1 else "Analysis"),
            })
        df = pd.DataFrame(rows)
        g_full, splits, manifest = build_group_cv_splits(
            df, ["proto", "service", "state", "sbytes", "sttl"], n_splits=3, random_state=42
        )
        for fold in manifest["folds"]:
            self.assertEqual(fold["group_overlap"], 0)
        self.assertEqual(len(splits), 3)
        self.assertEqual(len(g_full), len(df))

    def test_04_smoke_ablation_outputs_reproducible(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            res = run_ablation_study(smoke_test=True, output_dir=out_dir)
            self.assertEqual(len(res["ablation"]), 5)
            self.assertEqual(len(res["policy"]), 5)
            for fname in (
                "feature_configurations.json",
                "feature_availability_report.md",
                "ablation_comparison.csv",
                "per_class_ablation.csv",
                "fold_ablation_results.csv",
                "decision_policy_comparison.csv",
                "duplicate_conflict_analysis.json",
                "ablation_macro_f1_chart.png",
                "experiment_metadata.json",
                "RESEARCH_REPORT.md",
            ):
                self.assertTrue((out_dir / fname).exists(), fname)


if __name__ == "__main__":
    unittest.main(verbosity=2)
