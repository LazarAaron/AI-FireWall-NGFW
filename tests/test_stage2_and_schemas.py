"""
Focused verification tests for Stage 2 inference (backend/engine.py)
and Pydantic input validation (backend/schemas.py).
"""

import json
import math
import sys
import unittest
from pathlib import Path

from pydantic import ValidationError

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.engine import engine, score_to_tier
from backend.schemas import AttackClassifyRequest, PolicyPredictRequest

DEMO_FLOWS_PATH = PROJECT_ROOT / "data" / "sample_demo_flows.json"

EXPECTED_STAGE2_CLASSES = {
    "Analysis",
    "Backdoor",
    "DoS",
    "Exploits",
    "Fuzzers",
    "Generic",
    "Normal",
    "Reconnaissance",
    "Shellcode",
    "Worms",
}

VALID_POLICY_BASE = {
    "source_port": 54321,
    "destination_port": 443,
    "nat_source_port": 54321,
    "nat_destination_port": 443,
    "bytes": 4800,
    "bytes_sent": 1200,
    "bytes_received": 3600,
    "packets": 18,
    "pkts_sent": 8,
    "pkts_received": 10,
    "elapsed_time_sec": 12,
}


class TestStage2AndSchemas(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not engine.loaded:
            engine.load()
        with open(DEMO_FLOWS_PATH, "r", encoding="utf-8") as f:
            all_flows = json.load(f)
        cls.stage2_flows = [row for row in all_flows if row["stage"] == 2]
        cls.normal_flow = next(
            row["features"] for row in cls.stage2_flows if row["ground_truth"] == "Normal"
        )
        cls.attack_flow = next(
            row["features"] for row in cls.stage2_flows if row["ground_truth"] != "Normal"
        )

    # 1. Loading the saved Stage 2 model artifacts
    def test_01_stage2_artifacts_loaded(self) -> None:
        self.assertTrue(engine.loaded)
        if engine.model_version == "v1":
            self.assertIsNotNone(engine.stage2_binary)
            self.assertIsNotNone(engine.stage2_multiclass)
        else:
            self.assertTrue(bool(engine.v2_stage2_bundle))
        self.assertIsNotNone(engine.stage2_explainer)

    # 2. Binary prediction
    def test_02_binary_prediction(self) -> None:
        res_normal = engine.predict_stage2(self.normal_flow)
        res_attack = engine.predict_stage2(self.attack_flow)
        self.assertIsInstance(res_normal["is_attack"], bool)
        self.assertIsInstance(res_attack["is_attack"], bool)

    # 3. Multiclass prediction
    def test_03_multiclass_prediction(self) -> None:
        for flow in self.stage2_flows[:10]:
            res = engine.predict_stage2(flow["features"])
            self.assertIn(res["attack_family"], EXPECTED_STAGE2_CLASSES)

    # 4. Valid output structures
    def test_04_output_structure(self) -> None:
        res = engine.predict_stage2(self.attack_flow)
        expected_keys = {
            "is_attack",
            "attack_family",
            "confidence",
            "threat_score",
            "tier",
            "shap_top3",
        }
        self.assertTrue(expected_keys.issubset(set(res.keys())))
        self.assertIsInstance(res["attack_family"], str)
        self.assertIsInstance(res["threat_score"], int)
        self.assertIsInstance(res["tier"], str)
        self.assertIsInstance(res["shap_top3"], list)

    # 5. Predicted probability / confidence ranges
    def test_05_probability_ranges(self) -> None:
        for flow in self.stage2_flows[:15]:
            res = engine.predict_stage2(flow["features"])
            self.assertGreaterEqual(res["confidence"], 0.0)
            self.assertLessEqual(res["confidence"], 1.0)

    # 6. Threat score between 0 and 100
    def test_06_threat_score_bounds(self) -> None:
        for flow in self.stage2_flows:
            res = engine.predict_stage2(flow["features"])
            self.assertGreaterEqual(res["threat_score"], 0)
            self.assertLessEqual(res["threat_score"], 100)

    # 7. Severity tier consistency
    def test_07_severity_tier_consistency(self) -> None:
        for flow in self.stage2_flows[:20]:
            res = engine.predict_stage2(flow["features"])
            score = res["threat_score"]
            tier = res["tier"]
            self.assertEqual(tier, score_to_tier(score))
            if score >= 85:
                self.assertEqual(tier, "Critical")
            elif score >= 50:
                self.assertEqual(tier, "Medium")
            else:
                self.assertEqual(tier, "Low")

    # 8. SHAP top-3 extraction
    def test_08_shap_top3_extraction(self) -> None:
        res = engine.predict_stage2(self.attack_flow)
        self.assertEqual(len(res["shap_top3"]), 3)
        for driver in res["shap_top3"]:
            self.assertIn("feature", driver)
            self.assertIn("impact", driver)
            self.assertIsInstance(driver["feature"], str)
            self.assertIsInstance(driver["impact"], float)
            self.assertTrue(math.isfinite(driver["impact"]))

    # 9. Handling unknown categorical values
    def test_09_unknown_categorical_values(self) -> None:
        modified = dict(self.normal_flow)
        modified["proto"] = "XYZ_PROTO"
        modified["service"] = " - "
        modified["state"] = "CLO"
        res = engine.predict_stage2(modified)
        self.assertIn(res["attack_family"], EXPECTED_STAGE2_CLASSES)
        self.assertEqual(len(res["shap_top3"]), 3)

    # 10. Handling incomplete feature dictionaries
    def test_10_incomplete_feature_dict_rejected_cleanly(self) -> None:
        incomplete = {"dur": 0.5, "proto": "tcp"}
        with self.assertRaises(ValueError) as ctx:
            engine.predict_stage2(incomplete)
        self.assertIn("Missing", str(ctx.exception))

        with self.assertRaises(ValidationError):
            AttackClassifyRequest(features=incomplete)

    # 11. Rejecting invalid IP addresses
    def test_11_invalid_ip_rejected(self) -> None:
        for bad_ip in ("999.999.999.999", "not-an-ip", "1.2.3.4; rm -rf /"):
            with self.assertRaises(ValidationError):
                PolicyPredictRequest(**VALID_POLICY_BASE, src_ip=bad_ip)
            with self.assertRaises(ValidationError):
                AttackClassifyRequest(features=self.normal_flow, src_ip=bad_ip)

        # Valid IPv4 and IPv6 should pass
        valid_req = PolicyPredictRequest(**VALID_POLICY_BASE, src_ip="10.0.0.5")
        self.assertEqual(valid_req.src_ip, "10.0.0.5")

    # 12. Rejecting invalid port numbers
    def test_12_invalid_ports_rejected(self) -> None:
        for port_field in (
            "source_port",
            "destination_port",
            "nat_source_port",
            "nat_destination_port",
        ):
            for bad_port in (-1, 65536):
                payload = dict(VALID_POLICY_BASE)
                payload[port_field] = bad_port
                with self.assertRaises(ValidationError):
                    PolicyPredictRequest(**payload)

    # 13. Rejecting negative packet and byte counters
    def test_13_negative_counters_rejected(self) -> None:
        for counter_field in (
            "bytes",
            "bytes_sent",
            "bytes_received",
            "packets",
            "pkts_sent",
            "pkts_received",
            "elapsed_time_sec",
        ):
            payload = dict(VALID_POLICY_BASE)
            payload[counter_field] = -5
            with self.assertRaises(ValidationError):
                PolicyPredictRequest(**payload)

        bad_stage2 = dict(self.normal_flow)
        bad_stage2["sbytes"] = -100
        with self.assertRaises(ValidationError):
            AttackClassifyRequest(features=bad_stage2)


if __name__ == "__main__":
    result = unittest.main(verbosity=2, exit=False)
    if result.result.wasSuccessful():
        with open(DEMO_FLOWS_PATH, "r", encoding="utf-8") as f:
            sample_attack = next(
                r for r in json.load(f) if r["stage"] == 2 and r["ground_truth"] != "Normal"
            )
        print(
            f"\n=== Sample Stage 2 Prediction (ground_truth={sample_attack['ground_truth']}) ==="
        )
        print(json.dumps(engine.predict_stage2(sample_attack["features"]), indent=2))
