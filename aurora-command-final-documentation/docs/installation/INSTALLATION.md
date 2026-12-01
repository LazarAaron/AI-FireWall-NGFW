# Installation and startup — Windows, Linux and macOS

[Back to README](../../README.md)

## Minimum preparation

Get a **complete** copy of the repository, including required `ml/` model assets and the artifact manifest. If cloning, use `git clone <YOUR_REPO_URL>`; if using a ZIP archive, extract it completely first. Run all commands **from the repository root**.

The scripts are the authoritative installation path. The tested baseline is **Python 3.13.x**, **Node.js 22.x** and npm. They check for missing prerequisites without requiring preinstalled Python, but installing system tools may prompt for consent/administrator privileges. A working internet connection is normally required on first install. GPU/CUDA is unnecessary.

## Windows — PowerShell

```powershell
.\scripts\setup_windows.ps1
.\scripts\run_windows.ps1
```

If execution policy blocks scripts, in that PowerShell session only:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\scripts\setup_windows.ps1
```

The installer tries to locate Python 3.13 and Node 22, and may offer supported `winget` installation if prerequisites are missing. If `winget` is unavailable, follow the displayed official download instructions and rerun. Do not install Python packages globally to bypass `.venv` errors.

## Linux — Bash

```bash
bash scripts/setup_linux.sh
bash scripts/run_linux.sh
```

Supported prerequisite installation depends on distribution and repository availability. On Ubuntu/Debian, the installer can offer `apt` guidance with explicit consent; **Python 3.13 might not exist in every default distribution repository**. OpenMP runtime libraries (e.g., `libgomp.so.1`) may be required. Other Linux distributions are not automatically guaranteed supported.

## macOS — Bash

```bash
bash scripts/setup_macos.sh
bash scripts/run_macos.sh
```

The installer detects Intel vs Apple Silicon, checks Python 3.13, Node 22/npm and OpenMP (`libomp`), and can offer Homebrew guidance after user approval. Availability of wheels and native model dependencies may differ by architecture. **Neither Apple Silicon nor Intel Mac has a confirmed successful full install in the supplied QA reports.**

## What setup checks

1. OS, architecture, Python version and `venv`/pip support.
2. Node/npm and compatible dependency manifests.
3. Project-local `.venv` Python dependency installation from `requirements.txt`.
4. Frontend `npm ci` from `package-lock.json`.
5. Required model files, manifests, Git LFS-pointer detection and SHA-256 integrity.
6. Native extensions and WebSocket transport importability.
7. CPU model-inference fixtures.

Setup can be re-run. Noninteractive mode is for automation and should not perform privileged package installations silently.

## Launch URLs and stopping

| Service | Address |
|---|---|
| Dashboard | http://127.0.0.1:5173/ |
| Backend readiness | http://127.0.0.1:8000/health |
| OpenAPI/Swagger | http://127.0.0.1:8000/docs |

Start scripts run backend/frontend together, check port availability/readiness and stop their child processes on `Ctrl+C` (verified on Windows; Linux/macOS pending execution). Do not use `--host 0.0.0.0` for an unauthenticated local demonstration.

## Verification commands

**Windows:**

```powershell
.\.venv\Scripts\python.exe scripts\check_environment.py
.\.venv\Scripts\python.exe scripts\verify_portability.py
cmd /c ".venv\Scripts\python.exe -m unittest discover -s tests -v"
```

**Linux/macOS:**

```bash
.venv/bin/python scripts/check_environment.py
.venv/bin/python scripts/verify_portability.py
.venv/bin/python -m unittest discover -s tests -v
```

**Frontend:** `cd frontend && npm ci && node --test tests/*.test.mjs && npm run build`.

## Publishing to GitHub

The last supplied project report says the source directory **did not contain `.git`**. Do not interpret this as a committed or published repository. Clone the intended GitHub repository separately, copy project source and required ML assets into it without overwriting `.git`, inspect `git status`, stage only intended files, then commit and push. If `git lfs` is used, ensure model binaries are actually uploaded and downloadable.

The complete distribution must include setup/launch scripts, requirements/lockfile, backend/frontend source, model artifacts, manifests, test fixtures and documentation. Do not include `.venv`, `node_modules`, build output, private `.env` or credentials.

See [Troubleshooting](TROUBLESHOOTING.md) and [Release checklist](../release/VERIFICATION_AND_RELEASE.md).
