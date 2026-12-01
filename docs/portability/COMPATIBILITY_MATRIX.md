# Cross-Platform Compatibility Matrix

| Platform / Component | Version / Architecture | Verification Status | Notes |
|---|---|---|---|
| Windows 10/11 | `AMD64` (`win32`), Python `3.13.17`, Node `v22.23.5` | **VERIFIED ON ACTUAL OS** | Setup, launcher, 88 backend tests, 26 frontend tests, Vite build, and Playwright E2E passed |
| Linux (Ubuntu/Debian) | `x86_64`, Python `3.13`, Node `22` | **STATICALLY REVIEWED ONLY** (CI `ubuntu-latest` configured) | `scripts/setup_linux.sh` and `scripts/run_linux.sh` audited; live Linux execution pending |
| macOS (Apple Silicon) | `arm64`, Python `3.13`, Node `22`, `libomp` | **STATICALLY REVIEWED ONLY** (CI `macos-latest` configured) | `scripts/setup_macos.sh` and `scripts/run_macos.sh` audited; live macOS execution pending |
| macOS (Intel) | `x86_64`, Python `3.13`, Node `22`, `libomp` | **NOT TESTED** | Supported by `setup_macos.sh`/`run_macos.sh` architecture checks, not yet run on Intel Mac |
| FastAPI / Uvicorn / WebSockets | `0.165.0` / `0.55.0` / `17.4` | **VERIFIED ON ACTUAL OS** | Localhost-only (`127.0.0.1:8000`), `uvicorn[standard]` |
| XGBoost / LightGBM / SHAP | `3.4.1` / `4.7.0` / `0.54.1` | **VERIFIED ON ACTUAL OS** | CPU-only (`device="cpu"`), `v2_stage1_full_15_portable` JSON + `v2_stage2_B_tuned.joblib` |
| scikit-learn / NumPy / SciPy / pandas | `1.9.1` / `2.5.5` / `1.18.1` / `3.1.1` | **VERIFIED ON ACTUAL OS** | Pinned in `requirements.txt` |
| joblib / Pydantic / python-multipart | `1.6.0` / `2.14.4` / `0.0.34` | **VERIFIED ON ACTUAL OS** | Pinned in `requirements.txt` |
