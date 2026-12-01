"""Automated tests for Phase 3D.3 Investigation Lab Demonstration APIs."""

import subprocess
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app


class DemoApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._ctx = TestClient(app)
        cls.client = cls._ctx.__enter__()

    @classmethod
    def tearDownClass(cls) -> None:
        cls._ctx.__exit__(None, None, None)

    def test_01_all_18_scenarios_load_without_ground_truth_or_features(self) -> None:
        resp = self.client.get("/api/v1/demo/scenarios")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["total"], 18)
        self.assertEqual(len(data["stage1"]), 6)
        self.assertEqual(len(data["stage2"]), 12)

        for item in data["stage1"] + data["stage2"]:
            self.assertNotIn("ground_truth", item)
            self.assertNotIn("ground_truth_is_attack", item)
            self.assertNotIn("features", item)
            self.assertIn("sample_id", item)
            self.assertIn("title", item)
            self.assertIn("description", item)
            self.assertIn("dataset_provenance", item)
            self.assertIn("category", item)

    def test_02_unknown_and_traversal_sample_ids_return_404(self) -> None:
        for bad_id in ("nonexistent_sample", "..%2Fstage1_demo_samples.json", "etc_passwd"):
            run_resp = self.client.post(f"/api/v1/demo/run/{bad_id}")
            self.assertEqual(run_resp.status_code, 404)

            rev_resp = self.client.post(
                f"/api/v1/demo/reveal/{bad_id}",
                json={"run_id": "fake-run-id"},
            )
            self.assertEqual(rev_resp.status_code, 404)

    def test_03_stage1_isolation_features_only_and_no_ground_truth_in_run(self) -> None:
        engine = app.state.engine
        orig_s1 = engine.predict_stage1
        captured_inputs = []

        def spy_s1(raw_flow):
            captured_inputs.append(dict(raw_flow))
            return orig_s1(raw_flow)

        with (
            patch.object(engine, "predict_stage1", side_effect=spy_s1) as m_s1,
            patch.object(engine, "predict_stage2", wraps=engine.predict_stage2) as m_s2,
            patch.object(subprocess, "run", side_effect=AssertionError("Never execute OS commands")),
        ):
            resp = self.client.post("/api/v1/demo/run/s1_allow_normal")

        self.assertEqual(resp.status_code, 200)
        m_s1.assert_called_once()
        m_s2.assert_not_called()
        self.assertNotIn("ground_truth", captured_inputs[0])
        self.assertNotIn("attack_cat", captured_inputs[0])

        body = resp.json()
        self.assertNotIn("ground_truth", body)
        self.assertNotIn("ground_truth_is_attack", body)
        self.assertEqual(body["stage"], 1)
        self.assertIn("run_id", body)
        self.assertEqual(body["prediction"]["predicted_action"], "allow")

    def test_04_stage2_isolation_features_only_and_matches_direct_engine(self) -> None:
        engine = app.state.engine
        registry = app.state.demo_registry
        direct_features = registry.extract_features("s2_dos_correct")
        direct_pred = engine.predict_stage2(direct_features)

        orig_s2 = engine.predict_stage2
        captured_inputs = []

        def spy_s2(raw_flow):
            captured_inputs.append(dict(raw_flow))
            return orig_s2(raw_flow)

        with (
            patch.object(engine, "predict_stage1", wraps=engine.predict_stage1) as m_s1,
            patch.object(engine, "predict_stage2", side_effect=spy_s2) as m_s2,
        ):
            resp = self.client.post("/api/v1/demo/run/s2_dos_correct")

        self.assertEqual(resp.status_code, 200)
        m_s2.assert_called_once()
        m_s1.assert_not_called()
        self.assertNotIn("ground_truth", captured_inputs[0])
        self.assertNotIn("ground_truth_is_attack", captured_inputs[0])

        body = resp.json()
        self.assertNotIn("ground_truth", body)
        self.assertEqual(body["prediction"], direct_pred)

    def test_05_reveal_requires_valid_run_id_and_separates_binary_vs_family(self) -> None:
        # Invalid run_id rejected
        bad_rev = self.client.post(
            "/api/v1/demo/reveal/s2_wrong_family",
            json={"run_id": "00000000-0000-0000-0000-000000000000"},
        )
        self.assertEqual(bad_rev.status_code, 400)

        # Run s2_wrong_family first
        run_resp = self.client.post("/api/v1/demo/run/s2_wrong_family")
        self.assertEqual(run_resp.status_code, 200)
        run_id = run_resp.json()["run_id"]

        # Mismatched sample_id rejected
        mismatch_rev = self.client.post(
            "/api/v1/demo/reveal/s2_dos_correct",
            json={"run_id": run_id},
        )
        self.assertEqual(mismatch_rev.status_code, 400)

        # Valid reveal succeeds and separates binary vs family correctness
        ok_rev = self.client.post(
            "/api/v1/demo/reveal/s2_wrong_family",
            json={"run_id": run_id},
        )
        self.assertEqual(ok_rev.status_code, 200)
        rev_data = ok_rev.json()
        self.assertTrue(rev_data["binary_matches_ground_truth"])
        self.assertFalse(rev_data["family_matches_ground_truth"])
        self.assertFalse(rev_data["matches_ground_truth"])

    def test_06_repeated_inference_is_deterministic(self) -> None:
        r1 = self.client.post("/api/v1/demo/run/s2_uncertain_review").json()
        r2 = self.client.post("/api/v1/demo/run/s2_uncertain_review").json()
        self.assertEqual(r1["prediction"], r2["prediction"])
        self.assertEqual(r1["shap_drivers"], r2["shap_drivers"])
        self.assertNotEqual(r1["run_id"], r2["run_id"])


if __name__ == "__main__":
    unittest.main()
