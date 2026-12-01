"""
FastAPI REST and WebSocket Integration Tests (Phase 2c Part 2).
"""

import ast
import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.main import MAX_UPLOAD_BYTES, app

DEMO_FLOWS_PATH = PROJECT_ROOT / "data" / "sample_demo_flows.json"

VALID_UCI_FLOW = {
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


class TestFastAPIBackend(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._ctx = TestClient(app)
        cls.client = cls._ctx.__enter__()
        with open(DEMO_FLOWS_PATH, "r", encoding="utf-8") as f:
            flows = json.load(f)
        cls.stage2_sample = next(r["features"] for r in flows if r["stage"] == 2)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._ctx.__exit__(None, None, None)

    def test_01_health_endpoint(self) -> None:
        resp = self.client.get("/health")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(resp.headers.get("x-frame-options"), "DENY")
        data = resp.json()
        self.assertEqual(data["status"], "ok")
        self.assertTrue(data["engine_loaded"])
        self.assertIn("simulator_state", data)

    def test_02_valid_stage1_policy_prediction(self) -> None:
        resp = self.client.post("/api/v1/predict-policy", json=VALID_UCI_FLOW)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn(data["predicted_action"], ("allow", "deny", "drop", "reset-both"))
        self.assertIn("probabilities", data)
        self.assertIn("is_zero_day_anomaly", data)
        self.assertGreaterEqual(data["threat_score"], 0)
        self.assertLessEqual(data["threat_score"], 100)
        self.assertEqual(len(data["shap_top3"]), 3)
        self.assertIn("RECOMMENDATION ONLY", data["iptables_rule"])

    def test_03_valid_stage2_attack_classification(self) -> None:
        resp = self.client.post(
            "/api/v1/classify-attack",
            json={"features": self.stage2_sample, "src_ip": "198.51.100.12"},
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIsInstance(data["is_attack"], bool)
        self.assertIn("attack_family", data)
        self.assertIn("recommended_action", data)
        self.assertEqual(len(data["shap_top3"]), 3)

        # Valid UNSW-NB15 non-alphanumeric protocol should return 200 cleanly
        hyphen_proto = dict(self.stage2_sample, proto="aes-sp3-d")
        resp2 = self.client.post(
            "/api/v1/classify-attack",
            json={"features": hyphen_proto, "src_ip": "198.51.100.12"},
        )
        self.assertEqual(resp2.status_code, 200)

    def test_04_invalid_ports_counters_ip_and_incomplete_stage2(self) -> None:
        bad_port = dict(VALID_UCI_FLOW, destination_port=70000)
        self.assertEqual(self.client.post("/api/v1/predict-policy", json=bad_port).status_code, 422)

        bad_counter = dict(VALID_UCI_FLOW, bytes_sent=-10)
        self.assertEqual(self.client.post("/api/v1/predict-policy", json=bad_counter).status_code, 422)

        bad_ip = dict(VALID_UCI_FLOW, src_ip="1.2.3.4; rm -rf /")
        self.assertEqual(self.client.post("/api/v1/predict-policy", json=bad_ip).status_code, 422)

        incomplete_s2 = {"features": {"dur": 0.5, "proto": "tcp"}}
        self.assertEqual(self.client.post("/api/v1/classify-attack", json=incomplete_s2).status_code, 422)

    def test_05_all_four_synthetic_attack_endpoints(self) -> None:
        for attack_type in ("dos", "port_scan", "exfiltration", "backdoor"):
            resp = self.client.post(f"/api/v1/simulate-attack/{attack_type}")
            self.assertEqual(resp.status_code, 200, attack_type)
            data = resp.json()
            self.assertEqual(data["attack_type"], attack_type)
            self.assertTrue(data["flow"]["is_synthetic"])
            self.assertIn("mitigation", data["prediction"])

        bad = self.client.post("/api/v1/simulate-attack/invalid_attack")
        self.assertEqual(bad.status_code, 400)

    def test_06_stream_controls_cursor_speed_and_end_of_stream(self) -> None:
        self.client.post("/api/v1/stream/reset")
        self.assertEqual(self.client.get("/api/v1/stream/state").json()["state"], "stopped")

        # Stopped stream returns idle
        idle = self.client.get("/api/v1/stream/next-flow").json()
        self.assertEqual(idle["status"], "idle")

        # Start and read 1 flow
        self.client.post("/api/v1/stream/start")
        first = self.client.get("/api/v1/stream/next-flow").json()
        self.assertEqual(first["status"], "ok")
        self.assertEqual(first["simulation_state"]["cursor"], 1)

        # Pause prevents advancement
        self.client.post("/api/v1/stream/pause")
        paused_read = self.client.get("/api/v1/stream/next-flow").json()
        self.assertEqual(paused_read["status"], "idle")
        self.assertEqual(paused_read["simulation_state"]["cursor"], 1)

        # Resume continues from cursor 1 -> 2
        self.client.post("/api/v1/stream/resume")
        second = self.client.get("/api/v1/stream/next-flow").json()
        self.assertEqual(second["simulation_state"]["cursor"], 2)

        # Speed validation
        self.assertEqual(self.client.post("/api/v1/stream/speed", json={"speed": 5.0}).status_code, 200)
        self.assertEqual(self.client.post("/api/v1/stream/speed", json={"speed": 99.0}).status_code, 422)

        # End-of-stream check (fast-forward cursor to end)
        app.state.simulator.cursor = len(app.state.simulator.flows)
        eos = self.client.get("/api/v1/stream/next-flow").json()
        self.assertEqual(eos["status"], "idle")
        self.assertEqual(eos["simulation_state"]["state"], "completed")

        # Stop/reset restores cursor
        self.client.post("/api/v1/stream/stop")
        self.assertEqual(self.client.get("/api/v1/stream/state").json()["cursor"], 0)

    def test_07_csv_audit_valid_missing_columns_and_oversized(self) -> None:
        with open(DEMO_FLOWS_PATH, "r", encoding="utf-8") as f:
            drop_flow = next(
                r["features"]
                for r in json.load(f)
                if r["stage"] == 1 and r.get("ground_truth") == "drop"
            )
        drop_row = (
            f"{drop_flow['source_port']},{drop_flow['destination_port']},"
            f"{drop_flow['nat_source_port']},{drop_flow['nat_destination_port']},"
            f"{drop_flow['bytes']},{drop_flow['bytes_sent']},{drop_flow['bytes_received']},"
            f"{drop_flow['packets']},{drop_flow['pkts_sent']},{drop_flow['pkts_received']},"
            f"{drop_flow['elapsed_time_sec']},allow\n"
        )
        csv_content = (
            "Source Port,Destination Port,NAT Source Port,NAT Destination Port,"
            "Bytes,Bytes Sent,Bytes Received,Packets,pkts_sent,pkts_received,Elapsed Time (sec),Action\n"
            + drop_row
            + "54321,443,54321,443,4800,1200,3600,18,8,10,12,allow\n"
        )
        resp = self.client.post(
            "/api/v1/audit-logs",
            files={"file": ("audit.csv", csv_content.encode("utf-8"), "text/csv")},
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["total_scanned"], 2)
        self.assertGreaterEqual(data["mismatch_count"], 1)

        # Missing columns rejected
        bad_csv = "Source Port,Action\n80,allow\n"
        bad_resp = self.client.post(
            "/api/v1/audit-logs",
            files={"file": ("bad.csv", bad_csv.encode("utf-8"), "text/csv")},
        )
        self.assertEqual(bad_resp.status_code, 422)

        # Oversized CSV rejected with 413
        oversized = b"a" * (MAX_UPLOAD_BYTES + 1024)
        over_resp = self.client.post(
            "/api/v1/audit-logs",
            files={"file": ("big.csv", oversized, "text/csv")},
        )
        self.assertEqual(over_resp.status_code, 413)

    def test_08_explain_incident_endpoint(self) -> None:
        resp = self.client.post(
            "/api/v1/explain-incident",
            json={
                "predicted_label": "DoS",
                "threat_score": 90,
                "tier": "Critical",
                "shap_top3": [{"feature": "Packets_Per_Sec", "impact": 0.91}],
                "flow": {},
            },
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("DoS", data["summary"])
        self.assertEqual(len(data["remediation_checklist"]), 3)

    def test_09_websocket_live_monitor_and_multiclient_consistency(self) -> None:
        self.client.post("/api/v1/stream/reset")
        self.client.post("/api/v1/stream/speed", json={"speed": 20.0})

        with self.client.websocket_connect("/ws/live-monitor") as ws1:
            with self.client.websocket_connect("/ws/live-monitor") as ws2:
                init1 = ws1.receive_json()
                init2 = ws2.receive_json()
                self.assertEqual(init1["type"], "stream_status")
                self.assertEqual(init2["type"], "stream_status")

                # Trigger a single synthetic broadcast and verify both clients see identical event_id
                self.client.post("/api/v1/simulate-attack/port_scan")
                msg1 = ws1.receive_json()
                msg2 = ws2.receive_json()
                self.assertEqual(msg1["type"], "flow_event")
                self.assertEqual(msg1["event"]["event_id"], msg2["event"]["event_id"])
                self.assertIn("prediction", msg1)
                self.assertIn("mitigation", msg1)

        # Disallowed Origin rejected on WebSocket handshake
        with self.assertRaises(Exception):
            with self.client.websocket_connect(
                "/ws/live-monitor", headers={"Origin": "https://evil.example"}
            ):
                pass

    def test_10_no_os_firewall_execution_in_main(self) -> None:
        source = (PROJECT_ROOT / "backend" / "main.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported.add(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module)
        self.assertNotIn("subprocess", imported)
        self.assertNotIn("os", imported)


if __name__ == "__main__":
    unittest.main(verbosity=2)
