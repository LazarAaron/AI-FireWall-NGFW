# AI-Driven Next-Generation Firewall — Aurora Command

An explainable, localhost-only AI cybersecurity dashboard combining two-stage machine learning inference (Stage 1 UCI Firewall Policy Audit + Isolation Forest anomaly guard, Stage 2 UNSW-NB15 Intrusion Classifier with isotonic calibration), SHAP attributions, and non-executable mitigation recommendations.

## Quick Start (`DOWNLOAD -> INSTALL -> RUN -> USE`)

### Requirements
- **OS:** Windows 10/11, Linux (`x86_64`), or macOS (Apple Silicon `arm64` / Intel `x86_64`) — **CPU-only; no NVIDIA GPU or CUDA needed**
- **Python:** `3.13` (exact tested baseline; see `.python-version`)
- **Node.js:** `22` LTS (see `.nvmrc`; includes `npm`)
- *Note:* If Python `3.13` or Node.js `22` is missing on a fresh machine, the native setup scripts detect what is missing before Python is required and offer an approved installation prompt (via `winget` on Windows, `apt-get` on Ubuntu/Debian, or `brew` on macOS) or print exact official download links.

### 1. Download
```bash
git clone <YOUR_REPO_URL>
cd ai-firewall-ngfw
# If your repository uses Git LFS for model files:
git lfs pull
```
*(Or download and extract the ZIP archive — no Git installation is required after extracting.)*

### 2. Install (One Command)
**Windows (PowerShell):**
```powershell
.\scripts\setup_windows.ps1
```
**Linux (Bash — works even without `+x`):**
```bash
bash scripts/setup_linux.sh
```
**macOS (Bash — Apple Silicon & Intel):**
```bash
bash scripts/setup_macos.sh
```
This checks/bootstraps prerequisites (with your approval), creates `.venv`, installs pinned CPU-only Python packages from `requirements.txt` (including `uvicorn[standard]` and `websockets`), installs frontend packages via `npm ci`, verifies model SHA-256 checksums, and runs a CPU inference smoke check. Use `-NonInteractive` (Windows) or `--non-interactive` (Linux/macOS) for CI/automation.

### 3. Run (One Command)
**Windows (PowerShell):**
```powershell
.\scripts\run_windows.ps1
```
**Linux (Bash):**
```bash
bash scripts/run_linux.sh
```
**macOS (Bash):**
```bash
bash scripts/run_macos.sh
```
All launchers work from any directory, start FastAPI (`127.0.0.1:8000`) and React/Vite (`127.0.0.1:5173`), verify ML readiness via `GET /health`, and open your default browser automatically. Pass `-NoBrowser` (Windows) or `--no-browser` (Linux/macOS) to skip opening the browser.

- **Aurora Command Dashboard:** `http://127.0.0.1:5173/`
- **Backend API Docs (Swagger):** `http://127.0.0.1:8000/docs`
- **Stop Both Services:** Press `Ctrl+C` in the launcher terminal.

---

## Key Features
- **SOC Overview (`/`):** Live engine health, official holdout metrics, and synchronized WebSocket session telemetry.
- **Live Traffic Monitor (`/live-monitor`):** Real-time WebSocket replay (`ws://127.0.0.1:8000/ws/live-monitor`), playback speed (`0.5x`–`20x`), synthetic scenario injection, and accessible incident detail drawer.
- **Investigation Lab (`/investigation`):** 18 curated holdout benchmark scenarios with SHAP explanations and post-inference ground-truth reveal.
- **Manual Flow Tester (`/manual-tester`):** Single-flow Stage 1 (11-feature UCI) and Stage 2 (42-feature UNSW-NB15) testing with JSON import.
- **Policy Log Auditor (`/policy-auditor`):** Batch UCI CSV auditing (up to 5 MB / 5,000 rows) with formula-injection-safe CSV/JSON exports.
- **Model Analytics (`/model-analytics`):** Official holdout comparison (`v1` vs `v2`), per-class precision/recall/F1/support, and confusion matrices.

### Screenshots
- Live-synchronized Overview: `docs/final_qa/screenshots/overview_live_sync_1440.png`
- Model Analytics Per-Class & Confusion Matrices: `docs/final_qa/screenshots/model_analytics_stage2_fixed.png`

---

## Troubleshooting & Limitations

- **Port 8000 or 5173 already in use:** Stop any existing `uvicorn` or `node`/`vite` process before running the launcher.
- **Linux `python3 -m venv` or `libgomp` error:** Install OS prerequisites (`sudo apt-get install -y python3-venv libgomp1` on Ubuntu/Debian) and re-run `./scripts/setup_linux.sh`.
- **Git LFS pointer error:** Run `git lfs install && git lfs pull`.
- **Scientific Scope:** Stage 1 evaluates post-firewall log features (not pre-connection packet blocking). Stage 2 UNSW-NB15 official test performance is `Macro-F1 = 0.5449` with `16.05%` Normal FPR. All `iptables` outputs are non-executable advisory text.

---

## Developer & Advanced Notes

- **Development Dependencies:** Runtime packages live in `requirements.txt`. Optional test/evaluation tools (`httpx`, `imbalanced-learn`, `matplotlib`, `seaborn`) live in `requirements-dev.txt`:
  ```bash
  .venv/bin/python -m pip install -r requirements-dev.txt   # Linux
  .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt   # Windows
  ```
- **Model Version Env Var:** `NGFW_MODEL_VERSION` defaults to `v2` (`v1` also supported). `NGFW_ALLOW_DEGRADED_STARTUP=1` enables degraded `/health` diagnostics when artifacts are missing.
- **Portability Docs:** See `docs/portability/COMPATIBILITY_MATRIX.md`, `docs/portability/PORTABILITY_REPORT.md`, `docs/portability/MODEL_SERIALIZATION.md`, and `docs/portability/TROUBLESHOOTING.md`.
