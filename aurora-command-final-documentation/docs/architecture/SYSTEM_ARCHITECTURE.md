# Final system architecture and interfaces

[README](../../README.md) · [Models](../models/MODELS_AND_EVALUATION.md)

## Scope

Aurora Command is a **local SOC training, log-analysis, and inference demonstration**, not an inline packet-filtering firewall. It contains two independent ML stages, FastAPI serving, simulated replay, and an interactive React dashboard. All mitigations are recommendations. The backend is designed for `127.0.0.1`, without login, and must not be publicly exposed.

```text
           React/Vite browser application (localhost:5173)
               | REST (JSON/CSV)      | WebSocket
               v                      v
          FastAPI API (localhost:8000) + shared simulator
              /                  \
      Stage 1 UCI               Stage 2 UNSW-NB15
      XGBoost policy            LightGBM family classifier
      Isolation Forest          Calibrated attack decision
              \                  /
          SHAP explanations + incident recommendation text
```

### Stage 1 — historical firewall policy audit

Input: UCI Firewall data fields (11 numerical input fields and recorded `Action` for batch comparisons). Predictions: `allow`, `deny`, `drop`, `reset-both`; allow-only anomaly review by Isolation Forest. Final Stage 1 uses 15 engineered-and-raw features, including post-NAT/outcome information. Such fields may be unavailable before an enforcement decision. **Do not describe it as a real-time pre-firewall packet blocker.**

### Stage 2 — attack classification

Input: original UNSW-NB15 42 feature contract; selected production model internally uses 40 (omitting TCP sequence features `stcpb`, `dtcpb`). LightGBM predicts families; isotonic-calibrated attack probability and a fixed threshold of 0.70 drive attack/normal decisions. Inference works from frozen CPU artifacts and requires version-/artifact-aware SHAP handling.

### Replay and monitoring

- Backend simulator provides deterministic flow replay and limited synthetic injection; it does not sniff the network.
- React `LiveMonitorContext` shares WebSocket events and simulation state between Live Monitor and Overview. Avoid reopening a per-page duplicate WebSocket.
- `Reset Replay` and `Clear Display` have intentionally different effects; `Sync` queries backend state without restarting replay.
- Use retained-event counts separately from authoritative backend replay counts.

### API surface (verify against current FastAPI `/docs` before external documentation)

| Route | Method | Intended use |
|---|---|---|
| `/health` | GET | Liveness, ML readiness and component health. |
| `/api/v1/metrics` | GET | Frozen evaluation metrics. |
| `/api/v1/predict-policy` | POST | Stage 1 policy prediction/explanation. |
| `/api/v1/classify-attack` | POST | Stage 2 attack classification/explanation. |
| `/api/v1/audit-logs` | POST | Multipart UCI-format CSV audit (up to 5 MB / 5,000 rows). |
| `/api/v1/stream/state` | GET | Authoritative replay state. |
| `/api/v1/stream/start`, `/pause`, `/resume`, `/stop`, `/reset` | POST | Replay control. |
| `/api/v1/simulate-attack/{attack_type}` | POST | Synthetic injection. |
| `/api/v1/demo/scenarios` | GET | Curated demonstration scenarios. |
| `/api/v1/demo/run/{sample_id}` | POST | Run scenario inference. |
| `/api/v1/demo/reveal/{sample_id}` | POST | Reveal held-back label. |
| `/ws/live-monitor` | WebSocket | Replay event stream/status. |

The repo's own FastAPI route definitions and generated `/docs` remain authoritative for exact field names, request bodies and status codes. Do not assume this document supersedes code.

## Security boundaries

- Localhost binding only; no public API hosting without a separate security project.
- Data is processed for inference/simulation; no real network-device enforcement or live capture.
- Uploaded CSV must be validated, bounded, and safely exported; avoid spreadsheet-formula injection.
- Trained `joblib` artifacts are **trusted release files only**; never deserialize user-supplied model binaries.
- SHAP and attack scores are explanatory or prioritization aids, not mathematical evidence of an exploit.

## Architecture evolution

The [original project specification](../design/ORIGINAL_PROJECT_SPEC.md) describes aspirational auto-blocking, a darker dashboard, and old tool versions. Those historical design intentions were intentionally replaced by the final safe, light-toned, advisory-only implementation.
