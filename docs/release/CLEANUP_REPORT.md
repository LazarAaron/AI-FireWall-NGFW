# Cleanup Report — Phase 5

**Audit Date:** 2026-11-30

## 1. Repository Inventory Summary

- **Required Runtime:** `backend/*.py`, `ml/preprocess_uci.py`, `frontend/src/**`, `frontend/index.html`, `frontend/package.json`, `frontend/package-lock.json`, `frontend/vite.config.js`, `frontend/.env.example`, `data/sample_demo_flows.json`, `requirements.txt`.
- **Required Model Artifacts:** `ml/experiments/v2/final_evaluation/candidate_models/v2_stage1_full_15_portable/*`, `v2_stage2_B_tuned.joblib`, `candidate_artifact_manifest.json`, and `ml/artifacts/*` (for `v1` baseline compatibility).
- **Research / Evaluation Evidence:** `ml/experiments/v2/**`, `reports/figures/**`, `SPEC.md`, `SPEC.pdf`.
- **Test Suites:** `tests/test_*.py` (15 modules, 87 tests), `frontend/tests/*.test.mjs` (6 modules, 26 tests).
- **Cross-Platform & CI:** `scripts/*`, `.github/workflows/ci.yml`, `.python-version`, `.nvmrc`, `requirements-dev.txt`, `.gitignore`.
- **Documentation:** `README.md`, `docs/portability/*`, `docs/final_qa/*`, `docs/release/*`.
- **Disposable / Generated (Gitignored):** `backend/__pycache__/`, `ml/__pycache__/`, `ml/experiments/v2/__pycache__/`, `tests/__pycache__/`, `frontend/dist/`.

## 2. Files Removed

- **None.** Conservative audit confirmed zero leftover `.log`, `.tmp`, `.bak`, `.orig`, or dead source files in the workspace. All local virtual environment (`.venv/`), `node_modules/`, `frontend/dist/`, and `__pycache__/` directories are properly excluded by `.gitignore`.

## 3. Files Modified in Phase 5

- `backend/engine.py` — Added `_STAGE2_EXPLAINER_CACHE` to prevent LightGBM 4.7.0 `dump_model()` corruption across repeated in-process `FirewallEngine.load()` calls.
- `.github/workflows/ci.yml` — Added `tests/resetAndSync.test.mjs` to the CI frontend test command.
- `docs/release/*` — Created final Phase 5 release documentation.
