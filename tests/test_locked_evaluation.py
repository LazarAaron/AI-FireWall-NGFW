"""
Unit tests for Phase 3C.7 Locked Evaluation and Release Candidate Artifacts.
"""

import json
import sys
import unittest
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.experiments.v2.decision_reliability import apply_binary_calibrator, gated_multiclass_predict
from ml.experiments.v2.manifest import ARTIFACTS_DIR, V2_DIR, sha256_file


FINAL_DIR = V2_DIR / "final_evaluation"
CAND_DIR = FINAL_DIR / "candidate_models"


class TestLockedEvaluation(unittest.TestCase):
    def test_01_v1_production_artifacts_untouched(self) -> None:
        bm = json.loads((V2_DIR / "baseline_manifest.json").read_text(encoding="utf-8"))
        for fname, info in bm["v1_artifacts"].items():
            self.assertEqual(sha256_file(ARTIFACTS_DIR / fname), info["sha256"])

    def test_02_expected_reports_and_candidates_exist(self) -> None:
        for fname in (
            "locked_evaluation_plan.json",
            "candidate_artifact_manifest.json",
            "final_stage1_metrics.json",
            "final_stage2_metrics.json",
            "model_comparison.csv",
            "per_class_comparison.csv",
            "confusion_matrices.json",
            "calibration_report.json",
            "latency_report.json",
            "release_recommendation.md",
            "RESEARCH_REPORT.md",
        ):
            self.assertTrue((FINAL_DIR / fname).exists(), fname)

        for cand in (
            "v2_stage1_full_15.joblib",
            "v2_stage1_no_nat_12.joblib",
            "v2_stage1_flow_obs_9.joblib",
            "v2_stage2_B_baseline.joblib",
            "v2_stage2_B_tuned.joblib",
            "v2_stage2_E_tuned.joblib",
        ):
            self.assertTrue((CAND_DIR / cand).exists(), cand)

    def test_03_stage2_candidate_deterministic_inference_and_schema(self) -> None:
        bundle = joblib.load(CAND_DIR / "v2_stage2_B_tuned.joblib")
        feats = bundle["feature_names"]
        self.assertEqual(len(feats), 40)
        self.assertNotIn("stcpb", feats)
        self.assertNotIn("dtcpb", feats)

        flows = json.loads((PROJECT_ROOT / "data" / "sample_demo_flows.json").read_text(encoding="utf-8"))
        s2_row = next(r["features"] for r in flows if r["stage"] == 2)
        df_row = pd.DataFrame([{k: s2_row[k] for k in feats}])

        p1 = bundle["pipeline"].predict_proba(df_row)
        p2 = bundle["pipeline"].predict_proba(df_row)
        np.testing.assert_allclose(p1, p2)
        np.testing.assert_allclose(p1.sum(axis=1), [1.0], atol=1e-6)

        classes = list(bundle["class_names"])
        p_uni = 1.0 - p1[:, classes.index("Normal")]
        p_iso = apply_binary_calibrator(bundle["calibrator"], p_uni, "isotonic")
        pred_lbl, pol_prob = gated_multiclass_predict(p_iso, p1, classes, bundle["threshold"])
        self.assertEqual(len(pred_lbl), 1)
        np.testing.assert_allclose(pol_prob.sum(axis=1), [1.0], atol=1e-6)

    def test_04_stage1_candidate_deterministic_and_if_threshold(self) -> None:
        bundle = joblib.load(CAND_DIR / "v2_stage1_flow_obs_9.joblib")
        feats = bundle["feature_names"]
        self.assertEqual(len(feats), 9)
        uci_test_sample = pd.read_csv(ARTIFACTS_DIR / "uci_test.csv").head(3)[feats]
        p1 = bundle["classifier"].predict_proba(uci_test_sample)
        p2 = bundle["classifier"].predict_proba(uci_test_sample)
        np.testing.assert_allclose(p1, p2)
        scores = bundle["iforest"].score_samples(uci_test_sample)
        self.assertTrue(np.all(np.isfinite(scores)))
        self.assertIn(0.005, bundle["if_thresholds"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
