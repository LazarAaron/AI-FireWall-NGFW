# API Integration Report (`Phase 3D.6`)

## Verified Backend-to-Frontend Contracts
| Route / Channel | Method | Consumer | Verified Behavior |
|---|---|---|---|
| `/health` | `GET` | `LiveMonitorContext` | Returns `status=ok`, `model_version=v2`, `simulator_state` |
| `/api/v1/metrics` | `GET` | `OverviewPage`, `ModelAnalyticsPage` | Returns frozen official-test metrics (`Stage 1 Macro-F1=0.9486`, `Stage 2 Macro-F1=0.5449`, `Normal FPR=16.05%`) |
| `/api/v1/stream/state` & `/api/v1/stream/{start,pause,resume,stop,reset,speed}` | `GET`/`POST` | `LiveMonitorPage` | Verified state transitions, cursor advancement, and speed bounds (`0.1`–`20.0`) |
| `/ws/live-monitor` | `WS` | `LiveMonitorContext` | Connected with Origin check (`127.0.0.1:5173`), received `stream_status` & `flow_event` |
| `/api/v1/simulate-attack/{attack_type}` | `POST` | `SimulationLabPanel` | Verified unforced model verdicts for `dos`, `port_scan`, `exfiltration`, `backdoor` |
| `/api/v1/demo/{scenarios,run,reveal}` | `GET`/`POST` | `InvestigationLabPage` | Verified 18 curated scenarios, Stage 1/2 isolation, `run_id` gating, and binary vs. family reveal |
| `/api/v1/predict-policy` & `/api/v1/classify-attack` | `POST` | `ManualTesterPage` | Verified 11-field Stage 1 and 42-field Stage 2 validation + SHAP + advisory rules |
| `/api/v1/audit-logs` | `POST` | `PolicyAuditorPage` | Verified 5 MB / 5,000-row limits, JSON response, and formula-escaped CSV export (`audit_mismatches.csv`) |
