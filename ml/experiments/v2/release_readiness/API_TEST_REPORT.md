# Phase 3D.1A — Backend & ML Regression Test Report

## 1. Automated Test Suites Executed (0 Failures)
- `tests/test_v2_integration.py`: **6 / 6 passed** (`15.391s`) — v1 baseline load/predict, v2 Stage 1 & Stage 2 parity with frozen `.joblib` bundles, simulator/mitigation compatibility, corrupt-checksum & invalid-version error handling, v1 preservation, `/health`, `/api/v1/metrics`, bounded concurrent inference.
- `tests/test_api.py`: **10 / 10 passed** (`4.684s`) — `/health` + security headers, `/api/v1/predict-policy`, `/api/v1/classify-attack` (including `proto="aes-sp3-d"`), invalid ports/counters/IP/incomplete Stage 2 (`422`), 4 synthetic attack injectors, stream controls + cursor + end-of-stream, CSV audit + missing columns + oversized (`413`), `/api/v1/explain-incident`, `WS /ws/live-monitor` multi-client consistency + disallowed `Origin` rejection, no OS firewall execution.
- `tests/test_simulator.py`: **9 / 9 passed** (`4.003s`).
- `tests/test_mitigation.py`: **12 / 12 passed** (`0.004s`).
- `tests/test_stage2_and_schemas.py`: **13 / 13 passed** (`17.446s`).
- `tests/test_locked_evaluation.py`: **4 / 4 passed** (`0.392s`).

## 2. Measured End-to-End API Latency (`TestClient`, `v2` Active)
- **Stage 1 (`POST /api/v1/predict-policy` + SHAP + mitigation):** median `15.32 ms`, p95 `16.74 ms`, max `17.70 ms`.
- **Stage 2 (`POST /api/v1/classify-attack` + SHAP + mitigation):** median `66.38 ms`, p95 `81.49 ms`, max `91.28 ms`.
- **Synthetic Attack Injection (`POST /api/v1/simulate-attack/*`):** median `15.36 ms`, max `66.15 ms`.
