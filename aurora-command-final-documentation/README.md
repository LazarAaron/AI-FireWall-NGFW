# Aurora Command — AI-Driven Next-Generation Firewall

**An explainable, CPU-based cybersecurity analysis and simulation platform** for firewall-policy log auditing, network-attack classification, scenario investigation, and SOC-style monitoring.

> **Academic demonstration and decision support only.** Aurora Command does **not** capture live packets, install firewall hooks, execute `iptables`, or enforce rules. Its mitigation output is advisory and must be reviewed by a human. The unauthenticated API is intended for **localhost**, not public hosting.

## Quick start — download → setup → run

Download or clone a **complete** copy of this project, then open a terminal **in the project root** (the directory containing `requirements.txt`). The setup scripts are written in PowerShell/Bash, so they can check for missing Python before attempting to run Python. They offer supported installation actions or precise manual guidance; administrator approval and an internet connection may still be needed.

| Operating system | First-time setup | Start the app |
|---|---|---|
| **Windows** — PowerShell | `./scripts/setup_windows.ps1` | `./scripts/run_windows.ps1` |
| **Linux** — Bash | `bash scripts/setup_linux.sh` | `bash scripts/run_linux.sh` |
| **macOS** — Bash | `bash scripts/setup_macos.sh` | `bash scripts/run_macos.sh` |

On Windows, PowerShell also accepts the familiar ` .\scripts\setup_windows.ps1 ` and ` .\scripts\run_windows.ps1 ` syntax (without the surrounding spaces). If execution policy blocks the scripts, run `Set-ExecutionPolicy -Scope Process Bypass` in that terminal and retry. Do not change machine-wide execution policy.

Once the launcher reports readiness:

- **Dashboard:** http://127.0.0.1:5173/
- **Backend health:** http://127.0.0.1:8000/health
- **FastAPI documentation:** http://127.0.0.1:8000/docs
- **Stop:** press `Ctrl+C` in the launcher terminal.

Run setup again when dependencies or model artifacts change. The launcher runs backend and frontend together; no manual activation of `.venv` or second terminal is required.

### Prerequisites

| Component | Baseline | Notes |
|---|---|---|
| Python | **3.13.x** | Required by the currently tested environment. |
| Node.js | **22.x** | npm is included; `frontend/package-lock.json` is installed using `npm ci`. |
| Git | Only for cloning | A complete ZIP download can be run without Git. Git LFS is needed only if the published repo uses LFS. |
| GPU | Not required | CPU inference; do not install CUDA to solve model-loading errors. |
| Network | Needed for initial installation | Offline setup is not guaranteed. |
| OS libraries | OS-dependent | Linux may need `libgomp`; macOS may need `libomp`. Setup reports actionable issues. |

The installer can **offer** prerequisite installation via `winget`, supported Linux package managers, or Homebrew. It cannot guarantee fully unattended installation on a blank computer, especially without a supported package manager or administrator approval. See [installation guide](docs/installation/INSTALLATION.md).

## Key capabilities

| Dashboard page | What it does |
|---|---|
| **Overview** | Health, model summaries, aggregate telemetry, and shared replay state. |
| **Live Monitor** | Deterministic WebSocket traffic replay, synthetic attack injection, event inspection, and Start/Pause/Resume/Stop/Reset Replay/Clear Display/Sync controls. |
| **Investigation Lab** | Curated labeled scenarios, actual model inference and explanations, with labels revealed after prediction. |
| **Manual Flow Tester** | Input UCI firewall fields or UNSW-NB15 features to receive model predictions. |
| **Policy Log Auditor** | Upload 12-column UCI-format CSV logs, compare recorded vs predicted policy, review anomaly signals, export results. |
| **Model Analytics** | Frozen test-set metrics, class breakdowns, comparison views and known limitations. |

**Key distinction:** `Reset Replay` resets backend replay state and clears the relevant displayed session; `Clear Display` clears only retained browser history; `Sync` refreshes backend state without restarting replay.

## Architecture

Aurora Command uses **separate datasets and separate task-specific models**, unified behind FastAPI and a React SOC dashboard. It does not concatenate UCI firewall logs with UNSW-NB15 records.

```text
                        React + Vite SOC dashboard
                           localhost:5173
                                 |
                       FastAPI REST + WebSocket
                           localhost:8000
                         /                  \
       Stage 1: UCI firewall logs       Stage 2: UNSW-NB15
       XGBoost policy classification    LightGBM attack families
       allow / deny / drop / reset      calibrated P(Attack)
       Isolation Forest allow review   advisory mitigation
                         \                  /
                 SHAP + deterministic incident summaries
                         + simulated replay / CSV audit
```

**Stage 1** is primarily a **historical firewall-log audit**: the full model uses NAT/outcome-derived features that may only be known *after* a firewall action, so this is not validated pre-decision enforcement. **Stage 2** classifies attack families from UNSW-NB15 flow data; its accuracy and false-positive rate can degrade on other networks. See [architecture](docs/architecture/SYSTEM_ARCHITECTURE.md) and [model/evaluation guide](docs/models/MODELS_AND_EVALUATION.md).

## Frozen evaluation results

These are historical **official-test** results reported by the project, **not live or cross-network performance guarantees**.

| Measure | Stage 1 v2 — UCI | Stage 2 v2 — UNSW-NB15 |
|---|---:|---:|
| Accuracy | **0.9989** | **0.7853** |
| Macro-F1 | **0.9486** | **0.5449** |
| Additional metric | `reset-both` recall **0.7273** | Binary attack recall **0.9540** |
| Safety/reliability caution | **5.34** anomaly review alerts per 1,000 allowed flows | Normal FPR **0.1605**; binary ECE **0.09074** |

The Stage 2 decision threshold is frozen at **0.70**; the final Stage 1 allow-only anomaly review operates at a conservative **0.5% calibration quantile**. Stage 2 uses **40 internal model features**, while the API accepts the original 42 UNSW fields for input compatibility. These figures do not demonstrate reliable zero-day detection or justify automatic blocking.

## Policy Log Auditor — CSV demo

The auditor accepts the **UCI Internet Firewall Data** CSV layout, including the `Action` label:

```csv
Source Port,Destination Port,NAT Source Port,NAT Destination Port,Action,Bytes,Bytes Sent,Bytes Received,Packets,Elapsed Time (sec),pkts_sent,pkts_received
```

The current upload limit is **5 MB / 5,000 rows**. The repository documentation pack includes two **synthetic** compatible examples under [`data/samples/`](data/samples/):

- [`aurora_policy_auditor_flags_demo.csv`](data/samples/aurora_policy_auditor_flags_demo.csv) — 170 rows, all four action categories.
- [`ngfw_policy_audit_sample.csv`](data/samples/ngfw_policy_audit_sample.csv) — 36 rows.

They test upload/flag/mismatch presentation but do **not** measure true predictive accuracy. A synthetic record may or may not be flagged; no fixed flag count is guaranteed. For genuine records download [UCI Internet Firewall Data](https://archive.ics.uci.edu/dataset/542/internet+firewall+data) and use a permitted subset. See [Policy Auditor guide](docs/usage/POLICY_AUDITOR.md).

## Technology and project layout

**Backend:** Python 3.13, FastAPI, Uvicorn/WebSocket, Pydantic. **ML:** XGBoost, LightGBM, scikit-learn, SHAP, pandas, NumPy, SciPy, joblib. **Frontend:** React, Vite, Tailwind CSS, Recharts and Lucide. Dependencies are declared in `requirements.txt`, `requirements-dev.txt`, `frontend/package.json` and `frontend/package-lock.json`.

```text
backend/                  API, simulation, model-serving logic
frontend/                 React SOC dashboard, frontend tests
ml/                       Training experiments, frozen models, metrics
scripts/                  Windows/Linux/macOS setup, run and verification
data/                     Sample demo flows; optional/raw research data
tests/                    Backend regression tests
docs/                     Architecture, installation, research, release docs
reports/                  Academic figures and research outputs (if present)
.github/workflows/        CI jobs
requirements.txt          Pinned Python runtime dependencies
requirements-dev.txt      Optional development/test dependencies
.python-version           Python 3.13 baseline
.nvmrc                    Node 22 baseline
```

## Verification

Run these **after setup**, from the project root:

**Windows PowerShell**

```powershell
.\.venv\Scripts\python.exe scripts\check_environment.py
.\.venv\Scripts\python.exe scripts\verify_portability.py
cmd /c ".venv\Scripts\python.exe -m unittest discover -s tests -v"
```

**Linux or macOS**

```bash
.venv/bin/python scripts/check_environment.py
.venv/bin/python scripts/verify_portability.py
.venv/bin/python -m unittest discover -s tests -v
```

**Frontend**

```bash
cd frontend
npm ci
node --test tests/*.test.mjs
npm run build
```

**Last reported Windows QA (Phase 6, not independently rerun for this documentation pack):** **88/88** backend tests, **26/26** frontend tests, Vite production build, SHA-256 checks, CPU inference fixture, Windows installer/launcher smoke test, and Playwright workflows across all six pages, including valid/invalid CSV uploads.

**Linux and macOS:** setup and launch scripts were reviewed and CI workflow entries prepared, but successful Linux/macOS execution and remote GitHub Actions completion have **not** been confirmed in the provided project reports. macOS Intel is specifically **untested**. See [release verification](docs/release/VERIFICATION_AND_RELEASE.md).

## Security, limitations and research integrity

- **Localhost only** by default. The unauthenticated backend must not be publicly exposed.
- **Simulation only:** no privileged traffic inspection, rule installation, or automatic mitigation.
- **No zero-day detection guarantee.** Isolation Forest flags atypical allowed-log observations for review.
- **Distribution shift:** Stage 2 performance degrades on the frozen official test set vs training-fold conditions; network transfer is unproven.
- **Explainability is descriptive**, not proof of malicious intent.
- **Frozen evaluation metrics** must not be replaced with synthetic demo-stream measurements.
- **Original planning specification** is archived in [`docs/design/ORIGINAL_PROJECT_SPEC.md`](docs/design/ORIGINAL_PROJECT_SPEC.md) and contains **superseded design proposals**, including active enforcement. It is **not the current behavior contract**.

See [Known limitations](docs/release/KNOWN_LIMITATIONS.md) and [System architecture](docs/architecture/SYSTEM_ARCHITECTURE.md).

## Documentation index

- [Installation and startup](docs/installation/INSTALLATION.md)
- [Troubleshooting](docs/installation/TROUBLESHOOTING.md)
- [System architecture and APIs](docs/architecture/SYSTEM_ARCHITECTURE.md)
- [Models, datasets and evaluation](docs/models/MODELS_AND_EVALUATION.md)
- [Policy Auditor and CSV uploads](docs/usage/POLICY_AUDITOR.md)
- [University demo walkthrough](docs/usage/UNIVERSITY_DEMO.md)
- [Verification and release checklist](docs/release/VERIFICATION_AND_RELEASE.md)
- [Known limitations](docs/release/KNOWN_LIMITATIONS.md)
- [Original project proposal (historical)](docs/design/ORIGINAL_PROJECT_SPEC.md)

## References and attribution

- [UCI Internet Firewall Data — UCI ID 542](https://archive.ics.uci.edu/dataset/542/internet+firewall+data)
- [UNSW-NB15 — UNSW Canberra](https://research.unsw.edu.au/projects/unsw-nb15-dataset)
- [UNSW-NB15 Kaggle mirror referenced in original specification](https://www.kaggle.com/datasets/mrwellsdavid/unsw-nb15)

Check licenses and redistribution permission before including any third-party *raw datasets* in Git. No software license is asserted here; add a `LICENSE` only when the repository owner chooses one.

---

**Aurora Command is an academic research prototype for human-reviewed cybersecurity decisions—not a production NGFW.**
