"""
FastAPI Backend Entry Point for the AI-Driven Next-Generation Firewall (Phase 2c Part 2).

Wires Stage 1 & Stage 2 ML inference (backend/engine.py), safe mitigation playbooks
and deterministic incident briefs (backend/mitigation.py), and deterministic traffic
replay / synthetic attack injection (backend/simulator.py) behind REST and WebSocket APIs.
"""

import asyncio
import csv
import io
import json
import logging
from collections import Counter
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import (
    FastAPI,
    File,
    HTTPException,
    Query,
    Request,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from backend.demo_service import (
    DemoRegistry,
    SAMPLE_METADATA,
    build_reveal_comparison,
    demo_registry,
    extract_feature_values_for_shap,
)
from backend.engine import (
    ARTIFACTS_DIR,
    V2_FINAL_DIR,
    FirewallEngine,
    is_degraded_startup_allowed,
)
from backend.mitigation import generate_incident_brief, recommend_mitigation
from backend.schemas import (
    AttackClassifyRequest,
    AttackClassifyResponse,
    AuditLogsResponse,
    AuditMismatchItem,
    DemoRevealRequest,
    DemoRevealResponse,
    DemoRunResponse,
    DemoScenariosResponse,
    ExplainIncidentRequest,
    ExplainIncidentResponse,
    PolicyPredictRequest,
    PolicyPredictResponse,
    SimulateAttackResponse,
)
from backend.simulator import (
    SUPPORTED_ATTACK_TYPES,
    TrafficSimulator,
    UCI_COUNTER_COLS,
    UCI_PORT_COLS,
    UCI_REQUIRED_FEATURES,
    evaluate_event,
)
from ml.preprocess_uci import COLUMN_RENAME_MAP


logger = logging.getLogger("ngfw.api")

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB upload cap
MAX_AUDIT_ROWS = 5000
UPLOAD_CHUNK_SIZE = 64 * 1024  # 64 KB streaming read chunks
CLIENT_QUEUE_MAXSIZE = 50
MAX_WS_CLIENTS = 10
ALLOWED_CORS_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]


class StreamSpeedRequest(BaseModel):
    """Request body for updating simulator playback speed."""

    speed: float = Field(..., ge=0.1, le=20.0)


class ConnectionManager:
    """Manages WebSocket clients with bounded per-client queues for backpressure."""

    def __init__(self, max_queue_size: int = CLIENT_QUEUE_MAXSIZE) -> None:
        self._clients: dict[WebSocket, asyncio.Queue[dict[str, Any]]] = {}
        self._max_queue_size = max_queue_size
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket) -> asyncio.Queue[dict[str, Any]]:
        await websocket.accept()
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=self._max_queue_size)
        async with self._lock:
            self._clients[websocket] = queue
        return queue

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            self._clients.pop(websocket, None)

    async def broadcast(self, message: dict[str, Any]) -> None:
        async with self._lock:
            queues = list(self._clients.values())
        for q in queues:
            if q.full():
                try:
                    q.get_nowait()  # Drop oldest message under backpressure
                except asyncio.QueueEmpty:
                    pass
            try:
                q.put_nowait(message)
            except asyncio.QueueFull:
                pass

    async def client_count(self) -> int:
        async with self._lock:
            return len(self._clients)


async def _replay_broadcaster_loop(app: FastAPI) -> None:
    """
    Single authoritative background producer for WS /ws/live-monitor.
    Sleeps on an asyncio.Event when paused/stopped (zero busy-waiting) and
    offloads CPU-bound inference to a worker thread.
    """
    simulator: TrafficSimulator = app.state.simulator
    engine: FirewallEngine = app.state.engine
    sim_lock: asyncio.Lock = app.state.sim_lock
    sim_wakeup: asyncio.Event = app.state.sim_wakeup
    ws_manager: ConnectionManager = app.state.ws_manager

    try:
        while True:
            if simulator.state != "running":
                sim_wakeup.clear()
                if simulator.state != "running":
                    await sim_wakeup.wait()
                continue

            # Only advance and infer if at least one WebSocket client is connected
            if await ws_manager.client_count() == 0:
                await asyncio.sleep(0.2)
                continue

            async with sim_lock:
                event = simulator.next_flow()
                speed = simulator.speed
                sim_state = simulator.get_state()

            if event is None:
                # End-of-stream reached cleanly
                await ws_manager.broadcast(
                    {
                        "type": "stream_status",
                        "simulation_state": sim_state,
                    }
                )
                sim_wakeup.clear()
                continue

            evaluated = await asyncio.to_thread(evaluate_event, event, engine)
            payload = {
                "type": "flow_event",
                "status": evaluated["status"],
                "event": evaluated["event"],
                "prediction": evaluated["prediction"],
                "mitigation": evaluated["mitigation"],
                "simulation_state": sim_state,
            }
            if "error" in evaluated:
                payload["error"] = evaluated["error"]

            await ws_manager.broadcast(payload)
            await asyncio.sleep(max(0.05, 1.0 / speed))
    except asyncio.CancelledError:
        return


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize ML models, simulator, and WebSocket broadcaster once at startup."""
    engine = FirewallEngine()
    app.state.engine_error = None
    allow_degraded = is_degraded_startup_allowed()
    try:
        engine.load()
    except Exception as exc:
        logger.critical("Failed to load ML artifacts at startup: %s", exc)
        app.state.engine_error = "Model artifacts failed to load."
        if not allow_degraded:
            raise

    simulator = TrafficSimulator(seed=42)
    app.state.engine = engine
    demo_registry.load()
    app.state.demo_registry = demo_registry
    app.state.simulator = simulator
    app.state.sim_lock = asyncio.Lock()
    app.state.sim_wakeup = asyncio.Event()
    app.state.ws_manager = ConnectionManager()
    app.state.audit_semaphore = asyncio.Semaphore(2)
    app.state.inference_semaphore = asyncio.Semaphore(8)

    broadcaster_task = asyncio.create_task(_replay_broadcaster_loop(app))
    app.state.broadcaster_task = broadcaster_task

    try:
        yield
    finally:
        broadcaster_task.cancel()
        try:
            await broadcaster_task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="AI-Driven Next-Generation Firewall API",
    description="Two-stage ML policy enforcement, zero-day anomaly guard, and SOC control API.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Accept"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Cache-Control", "no-store")
    return response


def _get_engine(request: Request) -> FirewallEngine:
    engine: FirewallEngine = request.app.state.engine
    if not engine.loaded:
        raise HTTPException(
            status_code=503,
            detail="ML inference engine is not ready. Artifacts failed to load.",
        )
    return engine


def _get_simulator(request: Request) -> TrafficSimulator:
    return request.app.state.simulator


# ---------------------------------------------------------------------------
# Health Endpoint
# ---------------------------------------------------------------------------
@app.get("/health")
async def health_check(request: Request) -> JSONResponse:
    """Report liveness, ML engine readiness, simulator readiness, and metrics readiness."""
    engine: FirewallEngine = request.app.state.engine
    simulator: TrafficSimulator = request.app.state.simulator
    if not engine.loaded:
        return JSONResponse(
            status_code=503,
            content={
                "status": "degraded",
                "liveness": "ok",
                "ml_engine_ready": False,
                "simulator_ready": True,
                "metrics_ready": False,
                "engine_loaded": False,
                "error": request.app.state.engine_error or "Artifacts unavailable",
                "simulator_flows": len(simulator.flows),
            },
        )
    return JSONResponse(
        status_code=200,
        content={
            "status": "ok",
            "liveness": "ok",
            "ml_engine_ready": True,
            "simulator_ready": True,
            "metrics_ready": True,
            "engine_loaded": True,
            "model_version": engine.model_version,
            "simulator_state": simulator.get_state(),
        },
    )


@app.get("/api/v1/metrics")
async def get_model_metrics(request: Request) -> dict[str, Any]:
    """
    Read-only endpoint returning sanitized offline evaluation metadata.
    Clearly separates training-CV metrics from official-test metrics and
    never exposes internal filesystem paths.
    """
    engine = _get_engine(request)
    v1_metrics_path = ARTIFACTS_DIR / "metrics.json"
    v2_s1_path = V2_FINAL_DIR / "final_stage1_metrics.json"
    v2_s2_path = V2_FINAL_DIR / "final_stage2_metrics.json"
    v2_cm_path = V2_FINAL_DIR / "confusion_matrices.json"
    v2_per_cls_path = V2_FINAL_DIR / "per_class_comparison.csv"

    v1_metrics = json.loads(v1_metrics_path.read_text(encoding="utf-8")) if v1_metrics_path.exists() else {}
    v2_s1 = json.loads(v2_s1_path.read_text(encoding="utf-8")) if v2_s1_path.exists() else {}
    v2_s2 = json.loads(v2_s2_path.read_text(encoding="utf-8")) if v2_s2_path.exists() else {}
    v2_cm = json.loads(v2_cm_path.read_text(encoding="utf-8")) if v2_cm_path.exists() else {}
    per_class = (
        pd.read_csv(v2_per_cls_path).to_dict(orient="records")
        if v2_per_cls_path.exists()
        else []
    )

    return {
        "active_model_version": engine.model_version,
        "datasets": {
            "stage1": "UCI Internet Firewall Data (ID 542, 80/20 deduplicated split: 45,736 train / 11,434 official test)",
            "stage2": "Kaggle UNSW-NB15 Pre-Split Partitions (175,341 train / 82,332 official test)",
        },
        "official_test_metrics": {
            "stage1": v2_s1.get("results", {}),
            "stage2": v2_s2.get("results", {}),
            "per_class_comparison": per_class,
            "confusion_matrices": v2_cm,
        },
        "historical_v1_metrics": v1_metrics,
        "known_limitations": [
            "UNSW-NB15 shows train-to-test distribution shift: Normal FPR is ~4.2% in training CV vs. 16.05% on official test.",
            "Rare UNSW-NB15 classes (Analysis, Backdoor) remain limited by 1,772 conflicting-label duplicate feature groups.",
            "UCI Stage 1 post-decision features reflect post-firewall log auditing rather than early pre-NAT packet inspection.",
            "Stage 1 IsolationForest 0.5% threshold flags ~5.34 per 1,000 normal allow flows for admin review (not confirmed exploits).",
        ],
    }


# ---------------------------------------------------------------------------
# Stage 1 & Stage 2 Inference Endpoints
# ---------------------------------------------------------------------------
@app.post("/api/v1/predict-policy", response_model=PolicyPredictResponse)
@app.post("/api/v1/predictpolicy", response_model=PolicyPredictResponse, include_in_schema=False)
async def predict_policy(request: Request, payload: PolicyPredictRequest) -> PolicyPredictResponse:
    """Run Stage 1 Policy Classifier + Zero-Day IsolationForest Guard."""
    engine = _get_engine(request)
    raw_flow = payload.model_dump(exclude={"src_ip"})
    try:
        async with request.app.state.inference_semaphore:
            pred = await asyncio.to_thread(engine.predict_stage1, raw_flow)
        mitigation = recommend_mitigation(
            pred,
            src_ip=payload.src_ip,
            destination_port=payload.destination_port,
            proto=None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Stage 1 prediction error")
        raise HTTPException(status_code=500, detail="Stage 1 inference failed.") from exc

    return PolicyPredictResponse(
        predicted_action=pred["predicted_action"],
        probabilities=pred["probabilities"],
        is_zero_day_anomaly=pred["is_zero_day_anomaly"],
        anomaly_score=pred["anomaly_score"],
        threat_score=pred["threat_score"],
        tier=pred["tier"],
        shap_top3=pred["shap_top3"],
        iptables_rule=mitigation["iptables_rule"],
        model_version=pred["model_version"],
        feature_profile=pred["feature_profile"],
    )


@app.post("/api/v1/classify-attack", response_model=AttackClassifyResponse)
@app.post("/api/v1/classifyattack", response_model=AttackClassifyResponse, include_in_schema=False)
async def classify_attack(request: Request, payload: AttackClassifyRequest) -> AttackClassifyResponse:
    """Run Stage 2 Binary Threat Gate + Multi-Class UNSW-NB15 Attack Classifier."""
    engine = _get_engine(request)
    try:
        async with request.app.state.inference_semaphore:
            pred = await asyncio.to_thread(engine.predict_stage2, payload.features)
        mitigation = recommend_mitigation(
            pred,
            src_ip=payload.src_ip,
            destination_port=None,
            proto=str(payload.features.get("proto", "")),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Stage 2 prediction error")
        raise HTTPException(status_code=500, detail="Stage 2 inference failed.") from exc

    return AttackClassifyResponse(
        is_attack=pred["is_attack"],
        attack_family=pred["attack_family"],
        confidence=pred["confidence"],
        recommended_action=mitigation["recommended_action"],
        threat_score=pred["threat_score"],
        tier=pred["tier"],
        shap_top3=pred["shap_top3"],
        iptables_rule=mitigation["iptables_rule"],
        model_version=pred["model_version"],
        feature_profile=pred["feature_profile"],
        calibrated_attack_probability=pred["calibrated_attack_probability"],
        decision_threshold=pred["decision_threshold"],
    )


# ---------------------------------------------------------------------------
# Simulation Replay & Control Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/v1/stream/next-flow")
@app.get("/api/v1/stream/nextflow", include_in_schema=False)
async def stream_next_flow(request: Request) -> dict[str, Any]:
    """Fetch and evaluate the next replay flow from TrafficSimulator."""
    engine = _get_engine(request)
    simulator = _get_simulator(request)
    sim_lock: asyncio.Lock = request.app.state.sim_lock

    async with sim_lock:
        event = simulator.next_flow()
        sim_state = simulator.get_state()

    if event is None:
        return {
            "status": "idle",
            "event": None,
            "prediction": None,
            "mitigation": None,
            "simulation_state": sim_state,
        }

    evaluated = await asyncio.to_thread(evaluate_event, event, engine)
    return {
        "status": evaluated["status"],
        "event": evaluated["event"],
        "prediction": evaluated["prediction"],
        "mitigation": evaluated["mitigation"],
        "simulation_state": sim_state,
    }


@app.post("/api/v1/stream/start")
async def stream_start(request: Request) -> dict[str, Any]:
    simulator = _get_simulator(request)
    async with request.app.state.sim_lock:
        state = simulator.start()
    request.app.state.sim_wakeup.set()
    return state


@app.post("/api/v1/stream/pause")
async def stream_pause(request: Request) -> dict[str, Any]:
    simulator = _get_simulator(request)
    async with request.app.state.sim_lock:
        state = simulator.pause()
    return state


@app.post("/api/v1/stream/resume")
async def stream_resume(request: Request) -> dict[str, Any]:
    simulator = _get_simulator(request)
    async with request.app.state.sim_lock:
        state = simulator.resume()
    request.app.state.sim_wakeup.set()
    return state


@app.post("/api/v1/stream/stop")
async def stream_stop(request: Request) -> dict[str, Any]:
    simulator = _get_simulator(request)
    async with request.app.state.sim_lock:
        state = simulator.stop()
    return state


@app.post("/api/v1/stream/reset")
async def stream_reset(request: Request) -> dict[str, Any]:
    simulator = _get_simulator(request)
    async with request.app.state.sim_lock:
        state = simulator.reset()
    await request.app.state.ws_manager.broadcast(
        {"type": "stream_status", "simulation_state": state}
    )
    return state


@app.post("/api/v1/stream/speed")
async def stream_speed(request: Request, payload: StreamSpeedRequest) -> dict[str, Any]:
    simulator = _get_simulator(request)
    try:
        async with request.app.state.sim_lock:
            state = simulator.set_speed(payload.speed)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return state


@app.get("/api/v1/stream/state")
async def stream_state(request: Request) -> dict[str, Any]:
    simulator = _get_simulator(request)
    async with request.app.state.sim_lock:
        return simulator.get_state()


# ---------------------------------------------------------------------------
# Synthetic Attack Injection Endpoint
# ---------------------------------------------------------------------------
@app.post("/api/v1/simulate-attack/{attack_type}", response_model=SimulateAttackResponse)
@app.post("/api/v1/simulateattack/{attack_type}", response_model=SimulateAttackResponse, include_in_schema=False)
async def simulate_attack(request: Request, attack_type: str) -> SimulateAttackResponse:
    """Inject one of 4 synthetic attack profiles and return actual ML inference."""
    if attack_type.strip().lower() not in SUPPORTED_ATTACK_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported attack type '{attack_type}'. Allowed: {SUPPORTED_ATTACK_TYPES}.",
        )

    engine = _get_engine(request)
    simulator = _get_simulator(request)

    async with request.app.state.sim_lock:
        event = simulator.inject_attack(attack_type)
        sim_state = simulator.get_state()

    evaluated = await asyncio.to_thread(evaluate_event, event, engine)
    if evaluated["status"] != "ok":
        raise HTTPException(status_code=500, detail="Synthetic attack inference failed.")

    # Broadcast synthetic injection to any connected live monitor clients
    await request.app.state.ws_manager.broadcast(
        {
            "type": "flow_event",
            "status": "ok",
            "event": evaluated["event"],
            "prediction": evaluated["prediction"],
            "mitigation": evaluated["mitigation"],
            "simulation_state": sim_state,
        }
    )

    prediction_with_mitigation = dict(evaluated["prediction"])
    prediction_with_mitigation["mitigation"] = evaluated["mitigation"]

    return SimulateAttackResponse(
        attack_type=event["attack_type"],
        stage=event["stage"],
        flow=event,
        prediction=prediction_with_mitigation,
    )


# ---------------------------------------------------------------------------
# Firewall Misconfiguration Auditor Endpoint
# ---------------------------------------------------------------------------
async def _read_bounded_upload(file: UploadFile, max_bytes: int) -> bytes:
    """Read UploadFile in bounded chunks so oversized uploads abort early."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(UPLOAD_CHUNK_SIZE)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"Uploaded file exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB.",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _audit_uci_dataframe(
    df: pd.DataFrame, engine: FirewallEngine
) -> tuple[int, list[AuditMismatchItem], list[dict[str, int]]]:
    """Validate UCI CSV columns/values and isolate high-confidence static allow mismatches."""
    df.columns = df.columns.str.strip()
    df = df.rename(columns=COLUMN_RENAME_MAP)

    required = UCI_REQUIRED_FEATURES | {"action"}
    missing = required - set(df.columns)
    if missing:
        raise HTTPException(
            status_code=422,
            detail=f"CSV missing required UCI columns: {sorted(missing)}",
        )

    if len(df) == 0:
        raise HTTPException(status_code=422, detail="Uploaded CSV contains zero data rows.")
    if len(df) > MAX_AUDIT_ROWS:
        raise HTTPException(
            status_code=422,
            detail=f"Uploaded CSV exceeds maximum row limit of {MAX_AUDIT_ROWS} rows.",
        )

    for col in UCI_REQUIRED_FEATURES:
        df[col] = pd.to_numeric(df[col], errors="coerce")
        if df[col].isna().any() or (df[col] < 0).any():
            raise HTTPException(
                status_code=422,
                detail=f"Column '{col}' contains non-numeric or negative values.",
            )
    for port_col in UCI_PORT_COLS:
        if (df[port_col] > 65535).any():
            raise HTTPException(
                status_code=422,
                detail=f"Port column '{port_col}' contains values outside 0-65535.",
            )

    df["action"] = df["action"].astype(str).str.strip().str.lower()

    mismatches: list[AuditMismatchItem] = []
    risky_ports_counter: Counter[int] = Counter()

    for idx, row in df.iterrows():
        static_action = str(row["action"])
        if static_action != "allow":
            continue

        flow_dict = {col: int(row[col]) for col in UCI_REQUIRED_FEATURES}
        pred = engine.predict_stage1(flow_dict)
        ai_action = pred["predicted_action"]
        ai_conf = float(pred["probabilities"].get(ai_action, 0.0))

        # Section 5.3: Flag static allow where AI predicts drop/deny/reset-both with >85% confidence
        if ai_action in ("drop", "deny", "reset-both") and ai_conf > 0.85:
            dst_port = int(flow_dict["destination_port"])
            mitigation = recommend_mitigation(
                pred, src_ip=None, destination_port=dst_port, proto=None
            )
            risky_ports_counter[dst_port] += 1
            mismatches.append(
                AuditMismatchItem(
                    row_index=int(idx),
                    destination_port=dst_port,
                    static_action=static_action,
                    ai_predicted_action=ai_action,
                    confidence=round(ai_conf, 4),
                    threat_score=pred["threat_score"],
                    iptables_rule=mitigation["iptables_rule"],
                )
            )

    top_risky_ports = [
        {"port": port, "count": count}
        for port, count in risky_ports_counter.most_common(10)
    ]
    return len(df), mismatches, top_risky_ports


def _sanitize_csv_cell(value: Any) -> Any:
    """Neutralize spreadsheet formula-injection prefixes on CSV export."""
    if isinstance(value, str) and value and value[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


@app.post("/api/v1/audit-logs", response_model=AuditLogsResponse)
@app.post("/api/v1/auditlogs", response_model=AuditLogsResponse, include_in_schema=False)
async def audit_logs(
    request: Request,
    file: UploadFile = File(...),
    export_format: str = Query(default="json", pattern="^(json|csv)$"),
) -> Any:
    """Audit historical UCI firewall CSV logs for static-rule loopholes."""
    filename = file.filename or ""
    if Path(filename).suffix.lower() != ".csv":
        raise HTTPException(status_code=422, detail="Only .csv files are accepted.")

    raw_bytes = await _read_bounded_upload(file, MAX_UPLOAD_BYTES)
    try:
        text = raw_bytes.decode("utf-8")
        df = pd.read_csv(io.StringIO(text))
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=422, detail="CSV file must be UTF-8 encoded.") from exc
    except Exception as exc:
        raise HTTPException(status_code=422, detail="Malformed CSV content.") from exc

    engine = _get_engine(request)
    async with request.app.state.audit_semaphore:
        total_scanned, mismatches, top_risky_ports = await asyncio.to_thread(
            _audit_uci_dataframe, df, engine
        )

    if export_format == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "row_index",
                "destination_port",
                "static_action",
                "ai_predicted_action",
                "confidence",
                "threat_score",
                "iptables_rule",
            ]
        )
        for m in mismatches:
            writer.writerow(
                [
                    m.row_index,
                    m.destination_port,
                    _sanitize_csv_cell(m.static_action),
                    _sanitize_csv_cell(m.ai_predicted_action),
                    m.confidence,
                    m.threat_score,
                    _sanitize_csv_cell(m.iptables_rule),
                ]
            )
        buf.seek(0)
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=audit_mismatches.csv"},
        )

    return AuditLogsResponse(
        total_scanned=total_scanned,
        mismatch_count=len(mismatches),
        top_risky_ports=top_risky_ports,
        mismatches=mismatches,
    )


# ---------------------------------------------------------------------------
# Deterministic Incident Brief Endpoint
# ---------------------------------------------------------------------------
@app.post("/api/v1/explain-incident", response_model=ExplainIncidentResponse)
@app.post("/api/v1/explainincident", response_model=ExplainIncidentResponse, include_in_schema=False)
async def explain_incident(payload: ExplainIncidentRequest) -> ExplainIncidentResponse:
    """Return deterministic template-based 2-sentence SOC summary and checklist."""
    shap_dicts = [s.model_dump() for s in payload.shap_top3]
    brief = generate_incident_brief(
        predicted_label=payload.predicted_label,
        threat_score=payload.threat_score,
        tier=payload.tier,
        shap_top3=shap_dicts,
        flow=payload.flow,
    )
    return ExplainIncidentResponse(
        summary=brief["summary"],
        remediation_checklist=brief["remediation_checklist"],
    )


# ---------------------------------------------------------------------------
# Curated Investigation Lab Demonstration Endpoints (Phase 3D.3)
# ---------------------------------------------------------------------------
def _get_demo_registry(request: Request) -> DemoRegistry:
    registry: DemoRegistry | None = getattr(request.app.state, "demo_registry", None)
    if registry is None:
        demo_registry.load()
        return demo_registry
    if not registry.loaded:
        registry.load()
    return registry


@app.get("/api/v1/demo/scenarios", response_model=DemoScenariosResponse)
async def get_demo_scenarios(request: Request) -> DemoScenariosResponse:
    """Return the 18 curated demonstration scenarios without ground truth or features."""
    registry = _get_demo_registry(request)
    return DemoScenariosResponse(**registry.list_scenarios())


@app.post("/api/v1/demo/run/{sample_id}", response_model=DemoRunResponse)
async def run_demo_scenario(request: Request, sample_id: str) -> DemoRunResponse:
    """Run real isolated Stage 1 or Stage 2 inference on a curated demo sample's features."""
    registry = _get_demo_registry(request)
    sample = registry.get_sample(sample_id)
    if sample is None:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown demonstration sample_id '{sample_id}'.",
        )

    engine = _get_engine(request)
    stage = int(sample["stage"])
    features = registry.extract_features(sample_id)
    if features is None:
        raise HTTPException(status_code=404, detail=f"Sample '{sample_id}' not found.")

    try:
        if stage == 1:
            prediction = await asyncio.to_thread(engine.predict_stage1, features)
            predicted_label = (
                "Zero-Day Anomaly"
                if prediction.get("is_zero_day_anomaly")
                else str(prediction.get("predicted_action", "allow"))
            )
            mitigation = recommend_mitigation(
                prediction=prediction,
                src_ip=None,
                destination_port=features.get("destination_port"),
                proto=None,
            )
            brief = generate_incident_brief(
                predicted_label=predicted_label,
                threat_score=prediction["threat_score"],
                tier=prediction["tier"],
                shap_top3=prediction.get("shap_top3"),
                flow=features,
                is_zero_day_anomaly=bool(prediction.get("is_zero_day_anomaly", False)),
            )
        elif stage == 2:
            prediction = await asyncio.to_thread(engine.predict_stage2, features)
            predicted_label = (
                str(prediction.get("attack_family", "Normal"))
                if prediction.get("is_attack")
                else "Normal"
            )
            mitigation = recommend_mitigation(
                prediction=prediction,
                src_ip=None,
                destination_port=None,
                proto=features.get("proto"),
            )
            brief = generate_incident_brief(
                predicted_label=predicted_label,
                threat_score=prediction["threat_score"],
                tier=prediction["tier"],
                shap_top3=prediction.get("shap_top3"),
                flow=features,
            )
        else:
            raise HTTPException(status_code=422, detail=f"Unsupported sample stage '{stage}'.")
    except (KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Sample '{sample_id}' features are incompatible with active model '{engine.model_version}': {exc}",
        ) from exc

    run_id = registry.record_run(sample_id=sample_id, stage=stage, prediction=prediction)
    shap_drivers = extract_feature_values_for_shap(prediction.get("shap_top3", []), features)

    meta = SAMPLE_METADATA.get(sample_id, {})
    provenance = (
        "UCI Internet Firewall (Holdout Benchmark)"
        if stage == 1
        else "UNSW-NB15 (Official Test Benchmark)"
    )

    mitigation_payload = dict(mitigation)
    mitigation_payload["disclaimer"] = (
        "Advisory recommendation only. Never automatically executed against host or network firewalls."
    )

    return DemoRunResponse(
        run_id=run_id,
        sample_id=sample_id,
        stage=stage,
        title=meta.get("title", sample_id),
        description=str(sample.get("scenario_description", "")),
        dataset_provenance=provenance,
        model_version=str(prediction.get("model_version", engine.model_version)),
        feature_profile=str(prediction.get("feature_profile", "")),
        prediction=prediction,
        shap_drivers=shap_drivers,
        mitigation=mitigation_payload,
        incident_brief=brief,
    )


@app.post("/api/v1/demo/reveal/{sample_id}", response_model=DemoRevealResponse)
async def reveal_demo_scenario(
    request: Request, sample_id: str, payload: DemoRevealRequest
) -> DemoRevealResponse:
    """Reveal the dataset ground truth for a sample after verifying a completed run_id."""
    registry = _get_demo_registry(request)
    sample = registry.get_sample(sample_id)
    if sample is None:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown demonstration sample_id '{sample_id}'.",
        )

    run_record = registry.get_run(run_id=payload.run_id, sample_id=sample_id)
    if run_record is None:
        raise HTTPException(
            status_code=400,
            detail="A valid completed run_id for this sample_id is required before revealing ground truth.",
        )

    comparison = build_reveal_comparison(sample=sample, prediction=run_record["prediction"])
    return DemoRevealResponse(
        sample_id=sample_id,
        run_id=payload.run_id,
        stage=int(sample["stage"]),
        actual_label=comparison["actual_label"],
        actual_is_attack=comparison["actual_is_attack"],
        prediction=run_record["prediction"],
        matches_ground_truth=comparison["matches_ground_truth"],
        binary_matches_ground_truth=comparison["binary_matches_ground_truth"],
        family_matches_ground_truth=comparison["family_matches_ground_truth"],
        comparison_explanation=comparison["comparison_explanation"],
    )


# ---------------------------------------------------------------------------
# WebSocket Live Monitor Endpoint
# ---------------------------------------------------------------------------
async def _ws_live_monitor_handler(websocket: WebSocket) -> None:
    origin = websocket.headers.get("origin")
    if origin is not None and origin not in ALLOWED_CORS_ORIGINS:
        await websocket.close(code=1008)
        return

    ws_manager: ConnectionManager = websocket.app.state.ws_manager
    if await ws_manager.client_count() >= MAX_WS_CLIENTS:
        await websocket.close(code=1013)
        return

    simulator: TrafficSimulator = websocket.app.state.simulator
    queue = await ws_manager.connect(websocket)

    async def _sender() -> None:
        while True:
            msg = await queue.get()
            await websocket.send_json(msg)

    async def _receiver() -> None:
        while True:
            # Keeps disconnect detection immediate even when queue is idle
            msg = await websocket.receive()
            if msg.get("type") == "websocket.disconnect":
                break

    sender_task = asyncio.create_task(_sender())
    receiver_task = asyncio.create_task(_receiver())
    try:
        # Send initial state snapshot on connect
        async with websocket.app.state.sim_lock:
            initial_state = simulator.get_state()
        await websocket.send_json(
            {"type": "stream_status", "simulation_state": initial_state}
        )

        done, pending = await asyncio.wait(
            {sender_task, receiver_task},
            return_when=asyncio.FIRST_COMPLETED,
        )
        for task in pending:
            task.cancel()
        for task in done:
            exc = task.exception()
            if exc is not None and not isinstance(exc, WebSocketDisconnect):
                raise exc
    except WebSocketDisconnect:
        pass
    finally:
        for task in (sender_task, receiver_task):
            if not task.done():
                task.cancel()
        await ws_manager.disconnect(websocket)


@app.websocket("/ws/live-monitor")
async def ws_live_monitor(websocket: WebSocket) -> None:
    await _ws_live_monitor_handler(websocket)


@app.websocket("/ws/livemonitor")
async def ws_live_monitor_alias(websocket: WebSocket) -> None:
    await _ws_live_monitor_handler(websocket)
