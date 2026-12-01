"""
Pydantic Request and Response Contracts for the FastAPI NGFW Backend.

Implements Section 7.1 of SPEC.md with strict port (0-65535) and
non-negative counter validation.
"""

import ipaddress
import math
from typing import Any, Union
from pydantic import BaseModel, Field, field_validator


UNSW_CATEGORICAL_COLS = ("proto", "service", "state")
UNSW_NUMERIC_COLS = (
    "dur",
    "spkts",
    "dpkts",
    "sbytes",
    "dbytes",
    "rate",
    "sttl",
    "dttl",
    "sload",
    "dload",
    "sloss",
    "dloss",
    "sinpkt",
    "dinpkt",
    "sjit",
    "djit",
    "swin",
    "stcpb",
    "dtcpb",
    "dwin",
    "tcprtt",
    "synack",
    "ackdat",
    "smean",
    "dmean",
    "trans_depth",
    "response_body_len",
    "ct_srv_src",
    "ct_state_ttl",
    "ct_dst_ltm",
    "ct_src_dport_ltm",
    "ct_dst_sport_ltm",
    "ct_dst_src_ltm",
    "is_ftp_login",
    "ct_ftp_cmd",
    "ct_flw_http_mthd",
    "ct_src_ltm",
    "ct_srv_dst",
    "is_sm_ips_ports",
)
UNSW_REQUIRED_FEATURES = set(UNSW_CATEGORICAL_COLS) | set(UNSW_NUMERIC_COLS)


def _validate_ip(value: str) -> str:
    """Ensure src_ip is a valid IPv4 or IPv6 address."""
    cleaned = value.strip()
    ipaddress.ip_address(cleaned)
    return cleaned


class ShapDriver(BaseModel):
    """Single SHAP feature attribution entry."""

    feature: str
    impact: float


class PolicyPredictRequest(BaseModel):
    """11 raw UCI numeric flow fields for Stage 1 Policy Engine."""

    source_port: int = Field(..., ge=0, le=65535)
    destination_port: int = Field(..., ge=0, le=65535)
    nat_source_port: int = Field(..., ge=0, le=65535)
    nat_destination_port: int = Field(..., ge=0, le=65535)
    bytes: int = Field(..., ge=0)
    bytes_sent: int = Field(..., ge=0)
    bytes_received: int = Field(..., ge=0)
    packets: int = Field(..., ge=0)
    pkts_sent: int = Field(..., ge=0)
    pkts_received: int = Field(..., ge=0)
    elapsed_time_sec: int = Field(..., ge=0)
    src_ip: str = Field(default="192.168.1.100")

    @field_validator("src_ip")
    @classmethod
    def check_src_ip(cls, v: str) -> str:
        return _validate_ip(v)


class PolicyPredictResponse(BaseModel):
    """Stage 1 Policy Engine + Zero-Day Guard prediction response."""

    predicted_action: str
    probabilities: dict[str, float]
    is_zero_day_anomaly: bool
    anomaly_score: float
    threat_score: int = Field(..., ge=0, le=100)
    tier: str
    shap_top3: list[ShapDriver]
    iptables_rule: str
    model_version: str = "v1"
    feature_profile: str = "v1_full_42"
    calibrated_attack_probability: float | None = None
    decision_threshold: float | None = None
    model_version: str = "v1"
    feature_profile: str = "v1_post_firewall_15"


class AttackClassifyRequest(BaseModel):
    """42 UNSW-NB15 flow attributes for Stage 2 Attack Classifier."""

    features: dict[str, Union[int, float, str]]
    src_ip: str = Field(default="192.168.1.100")

    @field_validator("src_ip")
    @classmethod
    def check_src_ip(cls, v: str) -> str:
        return _validate_ip(v)

    @field_validator("features")
    @classmethod
    def check_unsw_features(
        cls, v: dict[str, Union[int, float, str]]
    ) -> dict[str, Union[int, float, str]]:
        missing = UNSW_REQUIRED_FEATURES - set(v.keys())
        if missing:
            raise ValueError(
                f"Missing required Stage 2 features: {sorted(missing)}"
            )
        for cat_col in UNSW_CATEGORICAL_COLS:
            if not isinstance(v[cat_col], str) or not v[cat_col].strip():
                raise ValueError(f"Feature '{cat_col}' must be a non-empty string.")
        for num_col in UNSW_NUMERIC_COLS:
            val = v[num_col]
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                raise ValueError(f"Feature '{num_col}' must be a numeric value.")
            if not math.isfinite(val) or val < 0:
                raise ValueError(f"Feature '{num_col}' must be finite and >= 0.")
        return v


class AttackClassifyResponse(BaseModel):
    """Stage 2 Binary Threat Gate + Multi-Class Attack Classifier response."""

    is_attack: bool
    attack_family: str
    confidence: float
    recommended_action: str
    threat_score: int = Field(..., ge=0, le=100)
    tier: str
    shap_top3: list[ShapDriver]
    iptables_rule: str
    model_version: str = "v1"
    feature_profile: str = "v1_full_42"
    calibrated_attack_probability: float | None = None
    decision_threshold: float | None = None
    model_version: str = "v1"
    feature_profile: str = "v1_post_firewall_15"


class SimulateAttackResponse(BaseModel):
    """Response returned when injecting a synthetic attack vector."""

    attack_type: str
    stage: int
    flow: dict[str, Any]
    prediction: dict[str, Any]


class AuditMismatchItem(BaseModel):
    """Single static-rule loophole detected during batch CSV auditing."""

    row_index: int
    destination_port: int
    static_action: str
    ai_predicted_action: str
    confidence: float
    threat_score: int = Field(..., ge=0, le=100)
    iptables_rule: str


class AuditLogsResponse(BaseModel):
    """Summary and itemized loopholes from /api/v1/audit-logs."""

    total_scanned: int
    mismatch_count: int
    top_risky_ports: list[dict[str, int]]
    mismatches: list[AuditMismatchItem]


class ExplainIncidentRequest(BaseModel):
    """Input payload for deterministic template-based incident brief."""

    predicted_label: str
    threat_score: int = Field(..., ge=0, le=100)
    tier: str
    shap_top3: list[ShapDriver]
    flow: dict[str, Any] = Field(default_factory=dict)


class ExplainIncidentResponse(BaseModel):
    """Deterministic 2-sentence SOC summary and remediation checklist."""

    summary: str
    remediation_checklist: list[str]


class DemoScenarioItem(BaseModel):
    """Sanitized demonstration scenario metadata (never includes ground truth or features)."""

    sample_id: str
    stage: int
    title: str
    description: str
    dataset_provenance: str
    category: str


class DemoScenariosResponse(BaseModel):
    """Response for GET /api/v1/demo/scenarios."""

    total: int
    stage1: list[DemoScenarioItem]
    stage2: list[DemoScenarioItem]


class DemoRunResponse(BaseModel):
    """Response for POST /api/v1/demo/run/{sample_id} (ground truth excluded)."""

    run_id: str
    sample_id: str
    stage: int
    title: str
    description: str
    dataset_provenance: str
    model_version: str
    feature_profile: str
    prediction: dict[str, Any]
    shap_drivers: list[dict[str, Any]]
    mitigation: dict[str, Any]
    incident_brief: dict[str, Any]


class DemoRevealRequest(BaseModel):
    """Request body for POST /api/v1/demo/reveal/{sample_id}."""

    run_id: str = Field(..., min_length=1)


class DemoRevealResponse(BaseModel):
    """Response for POST /api/v1/demo/reveal/{sample_id}."""

    sample_id: str
    run_id: str
    stage: int
    actual_label: str
    actual_is_attack: bool | None = None
    prediction: dict[str, Any]
    matches_ground_truth: bool
    binary_matches_ground_truth: bool | None = None
    family_matches_ground_truth: bool | None = None
    comparison_explanation: str
