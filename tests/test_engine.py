"""
Quick smoke test for backend/engine.py (Stage 1 UCI inference).
"""

import json
import sys
from pathlib import Path

# Ensure project root is on sys.path when running directly
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.engine import engine


def main() -> None:
    print("Loading FirewallEngine artifacts...")
    engine.load()

    normal_flow = {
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

    suspicious_flow = {
        "source_port": 49152,
        "destination_port": 445,
        "nat_source_port": 0,
        "nat_destination_port": 0,
        "bytes": 120,
        "bytes_sent": 120,
        "bytes_received": 0,
        "packets": 2,
        "pkts_sent": 2,
        "pkts_received": 0,
        "elapsed_time_sec": 0,
    }

    print("\n=== 1. Normal-Looking UCI Flow ===")
    print(json.dumps(engine.predict_stage1(normal_flow), indent=2))

    print("\n=== 2. Suspicious Flow (NAT Dest Port = 0, Bytes Received = 0) ===")
    print(json.dumps(engine.predict_stage1(suspicious_flow), indent=2))


if __name__ == "__main__":
    main()
