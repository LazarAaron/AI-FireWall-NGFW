# Portability Engineering Report (`Phase 4A`)

## Root Causes Resolved
1. **Linux CUDA Error (`cudaErrorInsufficientDriver`) on `v2_stage1_full_15.joblib`:**
   `v2_stage1_full_15.joblib` was serialized via `joblib.dump()` (Python pickle of `XGBClassifier`). On Linux CPU-only hosts without a matching CUDA driver, XGBoost's pickle state deserialization can trigger CUDA runtime initialization during unpickling before Python code can set `device="cpu"`.
   - **Resolution:** Exported a portable CPU-safe companion bundle `v2_stage1_full_15_portable/` using XGBoost's native JSON format (`xgb_classifier.json` + `iforest.joblib` + `metadata.json`), loaded via `xgb.XGBClassifier(device="cpu").load_model(...)` with SHA-256 verification. Original `.joblib` artifacts and hashes remain untouched.
2. **Missing WebSocket Support (`GET /ws/live-monitor -> 404`):**
   `requirements.txt` previously declared `uvicorn` without `[standard]` or `websockets`, causing `uvicorn` on fresh clones to reject WebSocket upgrades with `404`.
   - **Resolution:** Pinned `uvicorn[standard]==0.55.0` and `websockets==17.4` in `requirements.txt`.
3. **Manifest Paths & Startup Readiness:**
   - Replaced Windows `E:\...` paths in `candidate_artifact_manifest.json` with relative POSIX paths.
   - Changed `backend/main.py` `lifespan` to fail-fast on artifact load errors unless `NGFW_ALLOW_DEGRADED_STARTUP=1`, and added `liveness`, `ml_engine_ready`, `simulator_ready`, and `metrics_ready` fields to `GET /health`.
   - Added Git LFS pointer detection (`_check_not_lfs_pointer`) in `backend/engine.py`.
4. **Zero-Python Native Prerequisite Bootstrapping (Windows, Linux, macOS):**
   - Upgraded `scripts/setup_windows.ps1`, `scripts/setup_linux.sh`, and added `scripts/setup_macos.sh` + `scripts/run_macos.sh` so initial prerequisite detection (`Python 3.13`, `Node.js 22`, `npm`, `venv`, OpenMP) runs natively in PowerShell/Bash before Python is required, with explicit user approval for optional package-manager installs and `-NonInteractive` / `--non-interactive` CI support.
   - Added `os.environ.setdefault("MPLBACKEND", "Agg")` and `uvicorn.protocols.websockets.websockets_impl` verification in `scripts/check_environment.py`.
