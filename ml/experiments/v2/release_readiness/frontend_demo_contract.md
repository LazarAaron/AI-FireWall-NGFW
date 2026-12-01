# Frontend Demonstration API Contract (Phase 3D.1A Proposal)

## Existing Endpoints Reused Directly
- `POST /api/v1/predict-policy` — Runs Stage 1 inference on `sample.features` (ground truth withheld).
- `POST /api/v1/classify-attack` — Runs Stage 2 inference on `sample.features` (ground truth withheld).
- `GET /api/v1/metrics` — Retrieves frozen official-test metrics, per-class tables, confusion matrices, and limitations.
- `POST /api/v1/explain-incident`, `POST /api/v1/simulate-attack/{type}`, `WS /ws/live-monitor`, `POST /api/v1/audit-logs`.

## Minimal Proposed Demo Endpoints (Optional Convenience Layer)
- `GET /api/v1/demo/scenarios` -> Returns `{ stage1: [{sample_id, scenario_description}], stage2: [{sample_id, scenario_description}] }` (NO features or ground truth leaked prematurely, or features included without ground truth).
- `POST /api/v1/demo/run/{sample_id}` -> Runs `FirewallEngine` on the fixture's `features` ONLY, then reveals `{ sample_id, stage, scenario_description, prediction, mitigation, ground_truth, matches_ground_truth }` AFTER inference.
- **Security:** `sample_id` is validated against an allowlist of loaded opaque IDs (never a file path); no firewall commands are executed.