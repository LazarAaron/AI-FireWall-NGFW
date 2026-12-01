"""Regression tests for CSV export safety and formula-injection escaping (Phase 3D.5)."""

import json
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import _sanitize_csv_cell, app

DEMO_FLOWS_PATH = Path(__file__).resolve().parent.parent / "data" / "sample_demo_flows.json"


class CsvExportSafetyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._ctx = TestClient(app)
        cls.client = cls._ctx.__enter__()

    @classmethod
    def tearDownClass(cls) -> None:
        cls._ctx.__exit__(None, None, None)

    def test_01_formula_injection_prefixes_escaped(self) -> None:
        for dangerous in ("=CMD|'/C calc'!A0", "+1+1", "-2+3", "@SUM(1,2)", "\tcmd", "\rcmd"):
            escaped = _sanitize_csv_cell(dangerous)
            self.assertTrue(escaped.startswith("'"), f"Expected leading quote for {dangerous!r}")
        self.assertEqual(_sanitize_csv_cell("allow"), "allow")
        self.assertEqual(_sanitize_csv_cell(443), 443)

    def test_02_audit_csv_export_headers_and_non_executable_rules(self) -> None:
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
        )
        resp = self.client.post(
            "/api/v1/audit-logs?export_format=csv",
            files={"file": ("audit.csv", csv_content.encode("utf-8"), "text/csv")},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn("text/csv", resp.headers.get("content-type", ""))
        self.assertIn("attachment; filename=audit_mismatches.csv", resp.headers.get("content-disposition", ""))
        self.assertIn("RECOMMENDATION ONLY (not executed", resp.text)


if __name__ == "__main__":
    unittest.main()
