"""
Unit tests for Phase 3C.6 Stage 1 Policy Realism & Isolation Forest Calibration.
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

from ml.experiments.v2.manifest import ARTIFACTS_DIR, sha256_file
from ml.experiments.v2.stage1_reliability import (
    POLICY_CONFIGS,
    TAIL_TARGETS,
    build_uci_group_splits,
    fit_iforest_and_thresholds,
    run_stage1_reliability_study,
)


class TestStage1Reliability(unittest.TestCase):
    def test_01_feature_subsets_and_group_separation(self) -> None:
        self.assertEqual(len(POLICY_CONFIGS["A_full_15"]["features"]), 15)
        self.assertEqual(len(POLICY_CONFIGS["B_no_nat_12"]["features"]), 12)
        self.assertEqual(len(POLICY_CONFIGS["C_pre_decision_2"]["features"]), 2)
        self.assertEqual(len(POLICY_CONFIGS["D_flow_observation_9"]["features"]), 9)

        df = pd.read_csv(ARTIFACTS_DIR / "uci_train.csv").head(300)
        g, splits = build_uci_group_splits(df, n_splits=3, random_state=42)
        for tr_idx, va_idx in splits:
            self.assertEqual(len(set(g[tr_idx]) & set(g[va_idx])), 0)

    def test_02_iforest_allow_only_and_monotonic_thresholds(self) -> None:
        rng = np.random.default_rng(42)
        X_allow = pd.DataFrame(rng.normal(size=(500, 4)), columns=["a", "b", "c", "d"])
        iso, thresh_map = fit_iforest_and_thresholds(X_allow, TAIL_TARGETS, random_state=42)
        # Higher tail rate must yield higher (less strict) score threshold -> monotonic flags
        taus = [thresh_map[r] for r in sorted(TAIL_TARGETS)]
        self.assertEqual(taus, sorted(taus))

        scores = iso.score_samples(X_allow)
        self.assertTrue(np.all(np.isfinite(scores)))
        flag_counts = [(scores <= thresh_map[r]).sum() for r in sorted(TAIL_TARGETS)]
        self.assertEqual(flag_counts, sorted(flag_counts))

    def test_03_smoke_study_and_baseline_artifacts_unchanged(self) -> None:
        bm = json.loads((PROJECT_ROOT / "ml" / "experiments" / "v2" / "baseline_manifest.json").read_text())
        for fname, info in bm["v1_artifacts"].items():
            self.assertEqual(sha256_file(ARTIFACTS_DIR / fname), info["sha256"])

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            res = run_stage1_reliability_study(smoke_test=True, output_dir=out_dir)
            self.assertEqual(len(res["policy"]), 4)
            self.assertEqual(len(res["anomaly"]), 8)
            for fname in (
                "feature_availability_report.md",
                "policy_feature_comparison.csv",
                "anomaly_threshold_comparison.csv",
                "anomaly_score_distributions.png",
                "policy_per_class_metrics.csv",
                "confusion_matrices.json",
                "fold_results.csv",
                "decision_rules_comparison.csv",
                "experiment_metadata.json",
                "RESEARCH_REPORT.md",
            ):
                self.assertTrue((out_dir / fname).exists(), fname)


if __name__ == "__main__":
    unittest.main(verbosity=2)
