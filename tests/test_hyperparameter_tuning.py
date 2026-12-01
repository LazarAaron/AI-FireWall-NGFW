"""
Unit tests for Phase 3C.5 Focused LightGBM Hyperparameter Optimization.
"""

import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.experiments.v2.hyperparameter_tuning import (
    run_tuning_study,
    sample_hyperparameters,
)


class TestHyperparameterTuning(unittest.TestCase):
    def test_01_parameter_sampling_reproducibility(self) -> None:
        s1 = sample_hyperparameters(16, seed=42)
        s2 = sample_hyperparameters(16, seed=42)
        self.assertEqual(s1, s2)
        self.assertEqual(len(s1), 16)

    def test_02_smoke_tuning_outputs_and_registry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            res = run_tuning_study(smoke_test=True, output_dir=out_dir)
            self.assertEqual(len(res["candidates"]), 4)
            self.assertEqual(len(res["policy"]), 4)
            for fname in (
                "search_config.json",
                "trial_results.csv",
                "candidate_comparison.csv",
                "per_class_comparison.csv",
                "fold_results.csv",
                "selected_parameters.json",
                "decision_policy_comparison.csv",
                "tuning_comparison_chart.png",
                "experiment_metadata.json",
                "RESEARCH_REPORT.md",
            ):
                self.assertTrue((out_dir / fname).exists(), fname)


if __name__ == "__main__":
    unittest.main(verbosity=2)
