"""
Safe, Deterministic Live Traffic Replay Simulator & Synthetic Attack Injector (Phase 2c Part 1).

Implements replay and attack injection using curated unseen test flows from
data/sample_demo_flows.json without sniffing, intercepting, or modifying any
real network traffic or OS firewall state.
"""

import copy
import json
import math
import random
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.mitigation import recommend_mitigation
from backend.schemas import (
    UNSW_CATEGORICAL_COLS,
    UNSW_NUMERIC_COLS,
    UNSW_REQUIRED_FEATURES,
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DEMO_FLOWS_PATH = PROJECT_ROOT / "data" / "sample_demo_flows.json"

UCI_PORT_COLS = (
    "source_port",
    "destination_port",
    "nat_source_port",
    "nat_destination_port",
)
UCI_COUNTER_COLS = (
    "bytes",
    "bytes_sent",
    "bytes_received",
    "packets",
    "pkts_sent",
    "pkts_received",
    "elapsed_time_sec",
)
UCI_REQUIRED_FEATURES = set(UCI_PORT_COLS) | set(UCI_COUNTER_COLS)

SUPPORTED_ATTACK_TYPES = ("dos", "port_scan", "exfiltration", "backdoor")

# Documented UNSW-NB15 Backdoor reference profile (from curated test samples)
FALLBACK_BACKDOOR_FEATURES: dict[str, Any] = {
    "dur": 1e-05,
    "proto": "unas",
    "service": "unknown",
    "state": "int",
    "spkts": 2,
    "dpkts": 0,
    "sbytes": 200,
    "dbytes": 0,
    "rate": 100000.0025,
    "sttl": 254,
    "dttl": 0,
    "sload": 80000000.0,
    "dload": 0.0,
    "sloss": 0,
    "dloss": 0,
    "sinpkt": 0.01,
    "dinpkt": 0.0,
    "sjit": 0.0,
    "djit": 0.0,
    "swin": 0,
    "stcpb": 0,
    "dtcpb": 0,
    "dwin": 0,
    "tcprtt": 0.0,
    "synack": 0.0,
    "ackdat": 0.0,
    "smean": 100,
    "dmean": 0,
    "trans_depth": 0,
    "response_body_len": 0,
    "ct_srv_src": 8,
    "ct_state_ttl": 2,
    "ct_dst_ltm": 3,
    "ct_src_dport_ltm": 2,
    "ct_dst_sport_ltm": 2,
    "ct_dst_src_ltm": 3,
    "is_ftp_login": 0,
    "ct_ftp_cmd": 0,
    "ct_flw_http_mthd": 0,
    "ct_src_ltm": 6,
    "ct_srv_dst": 7,
    "is_sm_ips_ports": 0,
}


def validate_playback_speed(speed: float) -> float:
    """Validate playback speed multiplier (0.1x to 20.0x)."""
    if isinstance(speed, bool) or not isinstance(speed, (int, float)):
        raise ValueError("Playback speed must be a numeric value.")
    val = float(speed)
    if not math.isfinite(val) or val < 0.1 or val > 20.0:
        raise ValueError("Playback speed must be finite and between 0.1 and 20.0.")
    return val


def validate_and_normalize_record(raw_record: dict[str, Any]) -> dict[str, Any]:
    """
    Validate and normalize a single demo flow record without mutating the input.
    Raises ValueError if stage or stage-specific features are missing/invalid.
    """
    if not isinstance(raw_record, dict):
        raise ValueError("Flow record must be a dictionary.")

    stage = raw_record.get("stage")
    if stage not in (1, 2):
        raise ValueError(f"Unsupported or missing stage: {stage!r} (expected 1 or 2).")

    raw_features = raw_record.get("features")
    if not isinstance(raw_features, dict):
        raise ValueError("Flow record 'features' must be a dictionary.")

    features = copy.deepcopy(raw_features)

    if stage == 1:
        missing = UCI_REQUIRED_FEATURES - set(features.keys())
        if missing:
            raise ValueError(f"Stage 1 record missing features: {sorted(missing)}")
        for col in UCI_PORT_COLS:
            val = features[col]
            if isinstance(val, bool) or not isinstance(val, int) or val < 0 or val > 65535:
                raise ValueError(f"Stage 1 port '{col}' must be int in 0-65535, got {val!r}.")
        for col in UCI_COUNTER_COLS:
            val = features[col]
            if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val) or val < 0:
                raise ValueError(f"Stage 1 counter '{col}' must be >= 0, got {val!r}.")
            features[col] = int(val)
        default_source = "UCI_Firewall"
    else:
        missing = UNSW_REQUIRED_FEATURES - set(features.keys())
        if missing:
            raise ValueError(f"Stage 2 record missing features: {sorted(missing)}")
        for col in UNSW_CATEGORICAL_COLS:
            val = features[col]
            if not isinstance(val, str) or not val.strip():
                raise ValueError(f"Stage 2 categorical '{col}' must be a non-empty string.")
            cleaned = val.strip().lower()
            features[col] = "unknown" if (col == "service" and cleaned == "-") else cleaned
        for col in UNSW_NUMERIC_COLS:
            val = features[col]
            if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val) or val < 0:
                raise ValueError(f"Stage 2 numeric '{col}' must be finite and >= 0, got {val!r}.")
        default_source = "UNSW_NB15"

    return {
        "stage": stage,
        "source_dataset": str(raw_record.get("source_dataset", default_source)),
        "ground_truth": raw_record.get("ground_truth"),
        "is_attack": raw_record.get("is_attack"),
        "features": features,
    }


class TrafficSimulator:
    """
    Deterministic replay streamer and synthetic attack injector.
    Does not spawn background threads or touch OS network interfaces.
    """

    def __init__(
        self,
        flows_path: Path | str = DEFAULT_DEMO_FLOWS_PATH,
        speed: float = 1.0,
        seed: int = 42,
        loop: bool = False,
        strict: bool = False,
    ) -> None:
        self.flows_path = Path(flows_path)
        self.speed = validate_playback_speed(speed)
        self.seed = int(seed)
        self.loop = bool(loop)
        self._rng = random.Random(self.seed)

        self.flows: list[dict[str, Any]] = []
        self.load_errors: list[dict[str, Any]] = []
        self._backdoor_reference: dict[str, Any] = copy.deepcopy(FALLBACK_BACKDOOR_FEATURES)

        self.state: str = "stopped"  # 'stopped' | 'running' | 'paused' | 'completed'
        self.cursor: int = 0
        self._event_seq: int = 0

        self._load_flows(strict=strict)

    def _load_flows(self, strict: bool = False) -> None:
        """Load and validate curated test flows from JSON without modifying the file."""
        if not self.flows_path.exists():
            raise FileNotFoundError(f"Demo flows file not found: {self.flows_path}")

        with open(self.flows_path, "r", encoding="utf-8") as f:
            raw_list = json.load(f)

        if not isinstance(raw_list, list):
            raise ValueError("Demo flows JSON root must be a list of flow records.")

        self.flows = []
        self.load_errors = []
        for idx, item in enumerate(raw_list):
            try:
                norm = validate_and_normalize_record(item)
                self.flows.append(norm)
                if norm["stage"] == 2 and norm.get("ground_truth") == "Backdoor":
                    self._backdoor_reference = copy.deepcopy(norm["features"])
            except Exception as exc:
                if strict:
                    raise
                self.load_errors.append({"index": idx, "error": str(exc)})

    def start(self) -> dict[str, Any]:
        """Start or restart replay. Idempotent if already running."""
        if self.state == "running":
            return self.get_state()
        if self.state == "completed" and self.cursor >= len(self.flows):
            self.cursor = 0
        self.state = "running"
        return self.get_state()

    def pause(self) -> dict[str, Any]:
        """Pause replay without losing cursor position."""
        if self.state == "running":
            self.state = "paused"
        return self.get_state()

    def resume(self) -> dict[str, Any]:
        """Resume replay from the current cursor position."""
        if self.state == "paused":
            self.state = "running"
        return self.get_state()

    def stop(self) -> dict[str, Any]:
        """Stop replay and reset cursor to the beginning."""
        self.state = "stopped"
        self.cursor = 0
        return self.get_state()

    def reset(self) -> dict[str, Any]:
        """Reset cursor, RNG seed, event counter, and stop replay."""
        self.state = "stopped"
        self.cursor = 0
        self._event_seq = 0
        self._rng = random.Random(self.seed)
        return self.get_state()

    def set_speed(self, speed: float) -> dict[str, Any]:
        """Update playback speed multiplier."""
        self.speed = validate_playback_speed(speed)
        return self.get_state()

    def get_state(self) -> dict[str, Any]:
        """Return current simulation state and cursor telemetry."""
        total = len(self.flows)
        return {
            "state": self.state,
            "cursor": self.cursor,
            "total_flows": total,
            "remaining_flows": max(0, total - self.cursor),
            "speed": self.speed,
            "seed": self.seed,
            "events_emitted": self._event_seq,
            "load_errors_count": len(self.load_errors),
        }

    def next_flow(self) -> dict[str, Any] | None:
        """
        Return the next flow event when state == 'running'.
        Returns None when paused, stopped, or at end-of-stream (when loop=False).
        """
        if self.state != "running":
            return None

        if self.cursor >= len(self.flows):
            if self.loop and len(self.flows) > 0:
                self.cursor = 0
            else:
                self.state = "completed"
                return None

        record = self.flows[self.cursor]
        self.cursor += 1
        self._event_seq += 1

        if self.cursor >= len(self.flows) and not self.loop:
            self.state = "completed"

        return {
            "event_id": f"sim-{self._event_seq:06d}",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "stage": record["stage"],
            "event_type": "replay",
            "attack_type": None,
            "is_synthetic": False,
            "source": record["source_dataset"],
            "ground_truth": record.get("ground_truth"),
            "features": copy.deepcopy(record["features"]),
        }

    def inject_attack(self, attack_type: str) -> dict[str, Any]:
        """
        Generate a deterministic synthetic attack demonstration flow with separated metadata.
        Supported types: 'dos', 'port_scan', 'exfiltration', 'backdoor'.
        """
        kind = str(attack_type).strip().lower()
        if kind not in SUPPORTED_ATTACK_TYPES:
            raise ValueError(
                f"Unsupported attack_type {attack_type!r}. "
                f"Expected one of {SUPPORTED_ATTACK_TYPES}."
            )

        self._event_seq += 1

        if kind == "dos":
            pkts_sent = self._rng.randint(4500, 6500)
            pkts_received = self._rng.randint(0, 20)
            packets = pkts_sent + pkts_received
            bytes_sent = pkts_sent * 60
            bytes_received = pkts_received * 60
            stage = 1
            features = {
                "source_port": self._rng.randint(40000, 60000),
                "destination_port": 80,
                "nat_source_port": self._rng.randint(40000, 60000),
                "nat_destination_port": 80,
                "bytes": bytes_sent + bytes_received,
                "bytes_sent": bytes_sent,
                "bytes_received": bytes_received,
                "packets": packets,
                "pkts_sent": pkts_sent,
                "pkts_received": pkts_received,
                "elapsed_time_sec": 1,
            }
        elif kind == "port_scan":
            scan_port = self._rng.choice([22, 23, 445, 3389])
            stage = 1
            features = {
                "source_port": self._rng.randint(40000, 60000),
                "destination_port": scan_port,
                "nat_source_port": 0,
                "nat_destination_port": 0,
                "bytes": 60,
                "bytes_sent": 60,
                "bytes_received": 0,
                "packets": 1,
                "pkts_sent": 1,
                "pkts_received": 0,
                "elapsed_time_sec": 0,
            }
        elif kind == "exfiltration":
            bytes_sent = self._rng.randint(8_500_000, 12_000_000)
            bytes_received = self._rng.randint(120, 400)
            pkts_sent = max(100, bytes_sent // 1400)
            pkts_received = self._rng.randint(2, 8)
            stage = 1
            features = {
                "source_port": self._rng.randint(40000, 60000),
                "destination_port": 443,
                "nat_source_port": self._rng.randint(40000, 60000),
                "nat_destination_port": 443,
                "bytes": bytes_sent + bytes_received,
                "bytes_sent": bytes_sent,
                "bytes_received": bytes_received,
                "packets": pkts_sent + pkts_received,
                "pkts_sent": pkts_sent,
                "pkts_received": pkts_received,
                "elapsed_time_sec": self._rng.randint(5, 15),
            }
        else:
            # Stage 2 UNSW-NB15 Backdoor reference profile
            stage = 2
            features = copy.deepcopy(self._backdoor_reference)

        return {
            "event_id": f"syn-{self._event_seq:06d}",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "stage": stage,
            "event_type": "synthetic_attack",
            "attack_type": kind,
            "is_synthetic": True,
            "source": "synthetic_injector",
            "disclaimer": "Synthetic demonstration flow only; not a real network incident.",
            "features": features,
        }


def evaluate_event(event: dict[str, Any], inference_engine: Any) -> dict[str, Any]:
    """
    Safely route a simulator event to the matching ML stage in FirewallEngine
    and attach a mitigation recommendation without altering model predictions.
    """
    try:
        stage = event.get("stage")
        features = event.get("features")
        if not isinstance(features, dict):
            raise ValueError("Event 'features' must be a dictionary.")

        if stage == 1:
            prediction = inference_engine.predict_stage1(features)
            mitigation = recommend_mitigation(
                prediction,
                src_ip=None,
                destination_port=features.get("destination_port"),
                proto=None,
            )
        elif stage == 2:
            prediction = inference_engine.predict_stage2(features)
            mitigation = recommend_mitigation(
                prediction,
                src_ip=None,
                destination_port=None,
                proto=features.get("proto"),
            )
        else:
            raise ValueError(f"Unsupported event stage: {stage!r}")

        return {
            "status": "ok",
            "event": event,
            "prediction": prediction,
            "mitigation": mitigation,
        }
    except Exception as exc:
        return {
            "status": "error",
            "event": event,
            "prediction": None,
            "mitigation": None,
            "error": str(exc),
        }
