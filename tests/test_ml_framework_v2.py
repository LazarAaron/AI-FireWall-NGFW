"""
Unit tests for Phase 3C.1 Reproducible ML Optimization Framework (ml/experiments/v2).
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.experiments.v2.manifest import build_group_cv_splits, record_baseline_manifest
from ml.experiments.v2.metrics_eval import evaluate_multiclass_predictions
from ml.experiments.v2.run_stage2_experiments import (
    build_stage2_pipeline,
    compute_power_class_weights,
    run_experiments,
)


class TestMLFrameworkV2(unittest.TestCase):
    def test_01_baseline_manifest_records_sha256(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "baseline_manifest.json"
            manifest = record_baseline_manifest(out)
            self.assertTrue(out.exists())
            self.assertIn("stage1_policy_model.joblib", manifest["v1_artifacts"])
            self.assertEqual(
                len(manifest["v1_artifacts"]["stage1_policy_model.joblib"]["sha256"]),
                64,
            )

    def test_02_group_cv_zero_duplicate_overlap(self) -> None:
        # Construct synthetic df with exact duplicate feature vectors
        rows = []
        for i in range(30):
            cls = "Normal" if i % 3 == 0 else ("DoS" if i % 3 == 1 else "Analysis")
            # Every pair (0,1), (2,3) ... shares identical features
            grp_val = i // 2
            rows.append(
                {
                    "proto": "tcp",
                    "service": "http",
                    "state": "fin",
                    "sbytes": grp_val * 100,
                    "dbytes": grp_val * 50,
                    "attack_cat": cls,
                }
            )
        df = pd.DataFrame(rows)
        _, splits, manifest = build_group_cv_splits(
            df, ["proto", "service", "state", "sbytes", "dbytes"], n_splits=3, random_state=42
        )
        self.assertGreater(manifest["exact_duplicate_feature_rows"], 0)
        for fold in manifest["folds"]:
            self.assertEqual(fold["group_overlap"], 0)
        self.assertEqual(len(splits), 3)

    def test_03_power_class_weights_fold_only(self) -> None:
        y_fold = np.array(["Normal"] * 100 + ["DoS"] * 25 + ["Worms"] * 4)
        self.assertIsNone(compute_power_class_weights(y_fold, None))
        w_bal = compute_power_class_weights(y_fold, 1.0)
        w_half = compute_power_class_weights(y_fold, 0.5)
        self.assertGreater(w_bal["Worms"], w_bal["DoS"])
        self.assertGreater(w_bal["DoS"], w_bal["Normal"])
        # Power 0.50 must moderate the extreme ratio compared to 1.0
        self.assertLess(w_half["Worms"] / w_half["Normal"], w_bal["Worms"] / w_bal["Normal"])

    def test_04_preprocessing_isolation_unseen_category(self) -> None:
        train_df = pd.DataFrame(
            {
                "proto": ["tcp", "udp", "tcp", "udp"],
                "service": ["http", "dns", "http", "dns"],
                "state": ["fin", "con", "fin", "con"],
                "sbytes": [100, 200, 300, 400],
            }
        )
        y_train = np.array(["Normal", "DoS", "Normal", "DoS"])
        val_df = pd.DataFrame(
            {
                "proto": ["unseen_proto"],
                "service": ["unknown"],
                "state": ["CLO"],
                "sbytes": [150],
            }
        )
        pipe = build_stage2_pipeline(["sbytes"], class_weight=None, n_estimators=5)
        pipe.fit(train_df, y_train)
        preds = pipe.predict(val_df)
        self.assertEqual(len(preds), 1)
        # Ensure unseen category from val_df was NOT added to train OHE categories
        ohe_cats = pipe.named_steps["preprocessor"].named_transformers_["cat"].categories_[0]
        self.assertNotIn("unseen_proto", ohe_cats)

    def test_05_metrics_handles_zero_division_and_disagreement(self) -> None:
        classes = ["Analysis", "DoS", "Normal"]
        y_true = np.array(["Normal", "Normal", "DoS", "Analysis"])
        y_pred = np.array(["Normal", "DoS", "DoS", "Normal"])  # Analysis never predicted
        y_proba = np.array(
            [
                [0.05, 0.10, 0.85],
                [0.10, 0.60, 0.30],
                [0.10, 0.80, 0.10],
                [0.20, 0.20, 0.60],
            ]
        )
        binary_preds = np.array([0, 0, 1, 1])  # Disagrees on index 1 and 3
        res = evaluate_multiclass_predictions(
            y_true, y_pred, y_proba, classes, binary_preds=binary_preds
        )
        self.assertEqual(res["per_class"]["Analysis"]["precision"], 0.0)
        self.assertEqual(res["normal_false_positive_rate"], 0.5)
        self.assertEqual(res["binary_multiclass_disagreement_rate"], 0.5)
        self.assertIsNotNone(res["ece_10_bins"])

    def test_06_smoke_runner_saves_registry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            reg = run_experiments(
                smoke_test=True,
                output_dir=out_dir,
                strategies_to_run=["default", "power_0.50"],
            )
            self.assertEqual(reg["mode"], "smoke_test")
            self.assertEqual(len(reg["experiments"]), 2)
            self.assertTrue((out_dir / "experiment_registry.json").exists())
            self.assertTrue((out_dir / "validation_manifest.json").exists())
            self.assertTrue((out_dir / "baseline_manifest.json").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
