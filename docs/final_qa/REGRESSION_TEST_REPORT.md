# Regression Test Report (`Phase 3D.6`)

## 1. Full Backend Regression Suite
- **Command:** `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`
- **Result:** `Ran 82 tests in 94.405s — OK` (`82` passed, `0` failed, `0` skipped)
- **Covered Modules:** `test_api.py` (10), `test_csv_export_safety.py` (2), `test_decision_reliability.py` (5), `test_demo_api.py` (6), `test_feature_ablation.py` (4), `test_hyperparameter_tuning.py`, `test_locked_evaluation.py`, `test_ml_framework_v2.py` (6), `test_simulator.py` (9), `test_stage1_reliability.py` (3), `test_stage2_and_schemas.py` (13), `test_v2_integration.py` (6), plus remaining unit tests in `tests/`.
- **Non-fatal Warning:** `StarletteDeprecationWarning` from `fastapi.testclient` (`httpx` deprecation notice).

## 2. Frontend Unit & Integration Tests
- **Command:** `cd frontend; node --test tests/api.test.mjs tests/liveMonitor.test.mjs tests/manualAndAudit.test.mjs`
- **Result:** `16` passed, `0` failed, `0` skipped (`145.08 ms`).

## 3. Production Frontend Build
- **Command:** `cd frontend; npm run build`
- **Result:** Exited with code `0` in `3.96s` (`2052` modules transformed, zero chunk-size warnings).
