"""
Unit tests for Phase 3C.3 Decision Reliability, Calibration & Thresholds.
"""

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.experiments.v2.decision_reliability import (
    apply_binary_calibrator,
    decide_operational_action,
    fit_binary_calibrator,
    gated_multiclass_predict,
    run_decision_reliability_study,
    select_threshold_on_inner,
)


class TestDecisionReliability(unittest.TestCase):
    def test_01_gated_multiclass_normalization_and_consistency(self) -> None:
        classes = ["Analysis", "DoS", "Normal"]
        p_attack = np.array([0.20, 0.85])
        mc_proba = np.array([[0.10, 0.20, 0.70], [0.20, 0.60, 0.20]])
        preds, out_proba = gated_multiclass_predict(p_attack, mc_proba, classes, threshold=0.50)

        self.assertEqual(preds[0], "Normal")
        self.assertEqual(preds[1], "DoS")
        # Probabilities must sum to 1.0 and Normal prob must equal 1 - p_attack
        np.testing.assert_allclose(out_proba.sum(axis=1), [1.0, 1.0], atol=1e-6)
        np.testing.assert_allclose(out_proba[:, 2], [0.80, 0.15], atol=1e-6)

    def test_02_threshold_boundary_and_operational_policy(self) -> None:
        self.assertEqual(decide_operational_action(0.25, "Normal", disagreement=False), "allow")
        self.assertEqual(decide_operational_action(0.45, "Normal", disagreement=False), "review")
        self.assertEqual(decide_operational_action(0.85, "DoS", disagreement=False), "high_priority_alert")
        self.assertEqual(decide_operational_action(0.95, "DoS", disagreement=True), "review")

    def test_03_calibration_isolation_and_determinism(self) -> None:
        rng = np.random.default_rng(42)
        y_cal = rng.integers(0, 2, size=100)
        p_cal = np.clip(y_cal * 0.7 + rng.uniform(0.0, 0.3, size=100), 0.01, 0.99)
        for method in ("uncalibrated", "sigmoid", "isotonic"):
            cal = fit_binary_calibrator(y_cal, p_cal, method)
            out1 = apply_binary_calibrator(cal, p_cal[:10], method)
            out2 = apply_binary_calibrator(cal, p_cal[:10], method)
            np.testing.assert_allclose(out1, out2)
            self.assertTrue(np.all((out1 >= 0.0) & (out1 <= 1.0)))

    def test_04_inner_threshold_selection(self) -> None:
        y = np.array([0] * 50 + [1] * 50)
        p = np.concatenate([np.linspace(0.05, 0.55, 50), np.linspace(0.45, 0.95, 50)])
        tau = select_threshold_on_inner(y, p, target_fpr=0.05)
        self.assertGreaterEqual(tau, 0.50)

    def test_05_smoke_study_outputs_generated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            res = run_decision_reliability_study(smoke_test=True, output_dir=out_dir)
            self.assertGreaterEqual(len(res["strategies"]), 5)
            for fname in (
                "strategy_comparison.csv",
                "threshold_sweep.csv",
                "calibration_comparison.csv",
                "per_class_comparison.csv",
                "fold_results.csv",
                "confusion_matrices.json",
                "binary_pr_curves.png",
                "normal_fpr_vs_recall.png",
                "experiment_metadata.json",
                "RESEARCH_REPORT.md",
            ):
                self.assertTrue((out_dir / fname).exists(), fname)


if __name__ == "__main__":
    unittest.main(verbosity=2)
