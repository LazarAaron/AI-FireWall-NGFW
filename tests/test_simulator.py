"""
Unit tests for backend/simulator.py (Phase 2c Part 1).
"""

import ast
import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.engine import FirewallEngine
from backend.simulator import (
    SUPPORTED_ATTACK_TYPES,
    TrafficSimulator,
    evaluate_event,
    validate_and_normalize_record,
    validate_playback_speed,
)


class TestTrafficSimulator(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = FirewallEngine()
        cls.engine.load()

    def test_01_sample_json_loaded(self) -> None:
        sim = TrafficSimulator()
        state = sim.get_state()
        self.assertEqual(state["total_flows"], 100)
        self.assertEqual(state["load_errors_count"], 0)
        self.assertEqual(state["state"], "stopped")
        self.assertEqual(state["cursor"], 0)

    def test_02_stage_specific_schema_compatibility(self) -> None:
        sim = TrafficSimulator()
        s1 = [f for f in sim.flows if f["stage"] == 1]
        s2 = [f for f in sim.flows if f["stage"] == 2]
        self.assertEqual(len(s1), 50)
        self.assertEqual(len(s2), 50)
        self.assertEqual(len(s1[0]["features"]), 11)
        self.assertEqual(len(s2[0]["features"]), 42)

    def test_03_sequential_replay_ordering_and_end_of_stream(self) -> None:
        sim = TrafficSimulator()
        # Stopped simulator should not emit flows
        self.assertIsNone(sim.next_flow())

        sim.start()
        # Repeated start() should not duplicate or reset
        sim.start()

        emitted = []
        while True:
            ev = sim.next_flow()
            if ev is None:
                break
            emitted.append(ev)

        self.assertEqual(len(emitted), 100)
        self.assertEqual(emitted[0]["event_id"], "sim-000001")
        self.assertEqual(emitted[-1]["event_id"], "sim-000100")
        self.assertFalse(emitted[0]["is_synthetic"])
        self.assertEqual(emitted[0]["event_type"], "replay")
        self.assertEqual(sim.get_state()["state"], "completed")
        # End-of-stream returns None gracefully
        self.assertIsNone(sim.next_flow())

    def test_04_pause_resume_stop_reset_behavior(self) -> None:
        sim = TrafficSimulator()
        sim.start()
        first = sim.next_flow()
        self.assertIsNotNone(first)
        self.assertEqual(sim.cursor, 1)

        sim.pause()
        self.assertEqual(sim.get_state()["state"], "paused")
        # Pause prevents advancement
        self.assertIsNone(sim.next_flow())
        self.assertEqual(sim.cursor, 1)

        sim.resume()
        self.assertEqual(sim.get_state()["state"], "running")
        second = sim.next_flow()
        self.assertIsNotNone(second)
        self.assertEqual(sim.cursor, 2)

        sim.stop()
        self.assertEqual(sim.get_state()["state"], "stopped")
        self.assertEqual(sim.cursor, 0)

        sim.start()
        sim.next_flow()
        sim.reset()
        self.assertEqual(sim.cursor, 0)
        self.assertEqual(sim.get_state()["events_emitted"], 0)

    def test_05_playback_speed_validation(self) -> None:
        sim = TrafficSimulator(speed=2.5)
        self.assertEqual(sim.get_state()["speed"], 2.5)
        sim.set_speed(10.0)
        self.assertEqual(sim.get_state()["speed"], 10.0)

        for bad_speed in (0.0, -1.0, 25.0, float("nan"), True):
            with self.assertRaises(ValueError):
                validate_playback_speed(bad_speed)

    def test_06_all_four_attack_injectors_and_determinism(self) -> None:
        sim1 = TrafficSimulator(seed=123)
        sim2 = TrafficSimulator(seed=123)

        for attack_type in SUPPORTED_ATTACK_TYPES:
            ev1 = sim1.inject_attack(attack_type)
            ev2 = sim2.inject_attack(attack_type)

            self.assertEqual(ev1["features"], ev2["features"])
            self.assertTrue(ev1["is_synthetic"])
            self.assertEqual(ev1["event_type"], "synthetic_attack")
            self.assertEqual(ev1["attack_type"], attack_type)
            self.assertEqual(ev1["source"], "synthetic_injector")
            self.assertIn("not a real network incident", ev1["disclaimer"])
            # Metadata is separate from features
            self.assertNotIn("event_id", ev1["features"])
            self.assertNotIn("stage", ev1["features"])

        with self.assertRaises(ValueError):
            sim1.inject_attack("sql_injection")

    def test_07_stage1_and_stage2_inference_compatibility(self) -> None:
        sim = TrafficSimulator(seed=42)
        for attack_type in SUPPORTED_ATTACK_TYPES:
            ev = sim.inject_attack(attack_type)
            result = evaluate_event(ev, self.engine)
            self.assertEqual(result["status"], "ok", attack_type)
            self.assertIsNotNone(result["prediction"])
            self.assertIsNotNone(result["mitigation"])
            self.assertIn("iptables_rule", result["mitigation"])

    def test_08_missing_or_malformed_records_and_error_recovery(self) -> None:
        with self.assertRaises(ValueError):
            validate_and_normalize_record({"stage": 99, "features": {}})
        with self.assertRaises(ValueError):
            validate_and_normalize_record({"stage": 1, "features": {"source_port": 80}})

        # Malformed records in JSON are skipped safely when strict=False
        with tempfile.TemporaryDirectory() as tmp:
            bad_path = Path(tmp) / "mixed.json"
            good_s1 = TrafficSimulator().flows[0]
            # Ensure we have a valid stage 1 or stage 2 record + 1 broken record
            bad_path.write_text(
                json.dumps([{"stage": 1, "features": {"source_port": -5}}, good_s1]),
                encoding="utf-8",
            )
            sim = TrafficSimulator(flows_path=bad_path, strict=False)
            self.assertEqual(len(sim.flows), 1)
            self.assertEqual(len(sim.load_errors), 1)

        # evaluate_event handles bad event gracefully without raising
        err_res = evaluate_event({"stage": 2, "features": {"dur": 0.1}}, self.engine)
        self.assertEqual(err_res["status"], "error")
        self.assertIn("Missing", err_res["error"])

    def test_09_no_real_network_or_firewall_imports(self) -> None:
        source = (PROJECT_ROOT / "backend" / "simulator.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported.add(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module)
        for forbidden in ("socket", "scapy", "subprocess", "os"):
            self.assertNotIn(forbidden, imported)


if __name__ == "__main__":
    unittest.main(verbosity=2)
