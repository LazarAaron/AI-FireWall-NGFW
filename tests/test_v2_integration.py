"""
Phase 3D.1 Comprehensive Integration, Parity & Performance Tests for v1/v2 Inference.
"""

import ast
import concurrent.futures
import json
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import joblib
import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.engine import ARTIFACTS_DIR, V2_CANDIDATES_DIR, FirewallEngine
from backend.main import app
from backend.simulator import TrafficSimulator, evaluate_event
from ml.experiments.v2.decision_reliability import apply_binary_calibrator, gated_multiclass_predict
from ml.experiments.v2.manifest import V2_DIR, sha256_file
from ml.preprocess_uci import engineer_behavioral_features


DEMO_FLOWS_PATH = PROJECT_ROOT / "data" / "sample_demo_flows.json"
UCI_FLOW_NORMAL = {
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


class TestV2Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        with open(DEMO_FLOWS_PATH, "r", encoding="utf-8") as f:
            flows = json.load(f)
        cls.stage1_sample = next(r["features"] for r in flows if r["stage"] == 1)
        cls.stage2_samples = [r["features"] for r in flows if r["stage"] == 2][:5]

    def test_01_v1_baseline_still_loads_and_predicts(self) -> None:
        eng_v1 = FirewallEngine(model_version="v1")
        eng_v1.load()
        s1 = eng_v1.predict_stage1(UCI_FLOW_NORMAL)
        s2 = eng_v1.predict_stage2(self.stage2_samples[0])
        self.assertEqual(s1["model_version"], "v1")
        self.assertEqual(s2["model_version"], "v1")
        self.assertEqual(s1["predicted_action"], "allow")
        self.assertEqual(len(s1["shap_top3"]), 3)
        self.assertEqual(len(s2["shap_top3"]), 3)

    def test_02_v2_loads_and_matches_frozen_candidate_parity(self) -> None:
        eng_v2 = FirewallEngine(model_version="v2")
        eng_v2.load()

        # Direct inference from frozen Stage 1 bundle
        s1_bundle = joblib.load(V2_CANDIDATES_DIR / "v2_stage1_full_15.joblib")
        df_s1 = engineer_behavioral_features(pd.DataFrame([UCI_FLOW_NORMAL]))[s1_bundle["feature_names"]]
        direct_p1 = s1_bundle["classifier"].predict_proba(df_s1)[0]
        direct_action = s1_bundle["class_names"][int(np.argmax(direct_p1))]
        direct_score = float(s1_bundle["iforest"].score_samples(df_s1)[0])

        backend_s1 = eng_v2.predict_stage1(UCI_FLOW_NORMAL)
        self.assertEqual(backend_s1["model_version"], "v2")
        self.assertEqual(backend_s1["predicted_action"], direct_action)
        self.assertAlmostEqual(backend_s1["anomaly_score"], round(direct_score, 4), places=4)

        # Direct inference from frozen Stage 2 bundle (42 inputs -> 40 model features)
        s2_bundle = joblib.load(V2_CANDIDATES_DIR / "v2_stage2_B_tuned.joblib")
        self.assertEqual(len(s2_bundle["feature_names"]), 40)
        self.assertNotIn("stcpb", s2_bundle["feature_names"])
        self.assertNotIn("dtcpb", s2_bundle["feature_names"])

        for sample in self.stage2_samples:
            df_40 = pd.DataFrame([{k: sample[k] for k in s2_bundle["feature_names"]}])
            raw_prob = s2_bundle["pipeline"].predict_proba(df_40)
            classes = list(s2_bundle["class_names"])
            p_uni = 1.0 - raw_prob[:, classes.index("Normal")]
            p_iso = apply_binary_calibrator(s2_bundle["calibrator"], p_uni, "isotonic")
            lbl, _ = gated_multiclass_predict(p_iso, raw_prob, classes, s2_bundle["threshold"])

            backend_s2 = eng_v2.predict_stage2(sample)
            self.assertEqual(backend_s2["model_version"], "v2")
            self.assertEqual(backend_s2["feature_profile"], "v2_no_tcp_seq_40")
            self.assertEqual(backend_s2["decision_threshold"], 0.7)
            self.assertEqual(backend_s2["attack_family"], str(lbl[0]))
            self.assertAlmostEqual(
                backend_s2["calibrated_attack_probability"], round(float(p_iso[0]), 4), places=4
            )
            self.assertEqual(len(backend_s2["shap_top3"]), 3)

    def test_03_simulator_and_mitigation_compatibility_with_v2(self) -> None:
        eng_v2 = FirewallEngine(model_version="v2")
        eng_v2.load()
        sim = TrafficSimulator(seed=42)
        for atk in ("dos", "port_scan", "exfiltration", "backdoor"):
            ev = sim.inject_attack(atk)
            res = evaluate_event(ev, eng_v2)
            self.assertEqual(res["status"], "ok")
            self.assertIn("RECOMMENDATION ONLY", res["mitigation"]["iptables_rule"])
            self.assertIn("<SRC_IP>", res["mitigation"]["iptables_rule"])

        # Valid UNSW non-alphanumeric protocol
        mod = dict(self.stage2_samples[0], proto="aes-sp3-d")
        pred = eng_v2.predict_stage2(mod)
        self.assertEqual(pred["model_version"], "v2")

    def test_04_error_handling_on_invalid_version_or_corrupt_checksum(self) -> None:
        with self.assertRaises(ValueError):
            FirewallEngine(model_version="v99")

        eng = FirewallEngine(model_version="v2")
        with patch("backend.engine._sha256_file", return_value="0" * 64):
            with self.assertRaises(RuntimeError):
                eng.load()

    def test_05_v1_artifacts_preserved_and_no_os_exec(self) -> None:
        bm = json.loads((V2_DIR / "baseline_manifest.json").read_text(encoding="utf-8"))
        for fname, info in bm["v1_artifacts"].items():
            self.assertEqual(sha256_file(ARTIFACTS_DIR / fname), info["sha256"])

        for py_path in (PROJECT_ROOT / "backend" / "engine.py", PROJECT_ROOT / "backend" / "main.py"):
            tree = ast.parse(py_path.read_text(encoding="utf-8"))
            mods = {
                n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module
            } | {
                a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names
            }
            self.assertNotIn("subprocess", mods)

    def test_06_fastapi_v2_endpoints_metrics_and_latency(self) -> None:
        with TestClient(app) as client:
            # /health
            h = client.get("/health")
            self.assertEqual(h.status_code, 200)
            self.assertEqual(h.json()["model_version"], "v2")

            # /api/v1/metrics
            m = client.get("/api/v1/metrics")
            self.assertEqual(m.status_code, 200)
            m_data = m.json()
            self.assertEqual(m_data["active_model_version"], "v2")
            self.assertIn("official_test_metrics", m_data)
            self.assertIn("historical_v1_metrics", m_data)
            self.assertIn("known_limitations", m_data)

            # Latency measurements (10 iterations per endpoint)
            s1_times = []
            for _ in range(10):
                t0 = time.perf_counter()
                r = client.post("/api/v1/predict-policy", json=UCI_FLOW_NORMAL)
                s1_times.append((time.perf_counter() - t0) * 1000.0)
                self.assertEqual(r.status_code, 200)
                self.assertEqual(r.json()["model_version"], "v2")

            s2_times = []
            for _ in range(10):
                t0 = time.perf_counter()
                r = client.post("/api/v1/classify-attack", json={"features": self.stage2_samples[0]})
                s2_times.append((time.perf_counter() - t0) * 1000.0)
                self.assertEqual(r.status_code, 200)
                self.assertEqual(r.json()["model_version"], "v2")

            syn_times = []
            for atk in ("dos", "port_scan", "exfiltration", "backdoor"):
                t0 = time.perf_counter()
                r = client.post(f"/api/v1/simulate-attack/{atk}")
                syn_times.append((time.perf_counter() - t0) * 1000.0)
                self.assertEqual(r.status_code, 200)

            # Bounded concurrent requests
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                futs = [pool.submit(client.post, "/api/v1/predict-policy", json=UCI_FLOW_NORMAL) for _ in range(8)]
                for f in futs:
                    self.assertEqual(f.result().status_code, 200)

            print(
                f"\n[Latency ms] Stage1 median={np.median(s1_times):.2f} p95={np.percentile(s1_times, 95):.2f} max={max(s1_times):.2f} | "
                f"Stage2 median={np.median(s2_times):.2f} p95={np.percentile(s2_times, 95):.2f} max={max(s2_times):.2f} | "
                f"SimInject median={np.median(syn_times):.2f} max={max(syn_times):.2f}"
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
