# Troubleshooting

[Installation guide](INSTALLATION.md) · [README](../../README.md)

| Symptom | Diagnosis and safe action |
|---|---|
| Python 3.13 not found | Run platform setup **interactively**. Accept a supported installer offer or use official Python instructions; reopen terminal as directed, then rerun setup. Do not substitute untested 3.10/3.12/3.14. |
| Node 22 or npm absent | Follow setup-provided supported installation instructions; confirm `node --version` and `npm --version`, then rerun. |
| Windows blocks `.ps1` | In PowerShell run `Set-ExecutionPolicy -Scope Process Bypass` for **this terminal only**. |
| Linux Python venv missing | Install the interpreter-matched venv package if provided by your distro; otherwise follow the setup message for a supported Python 3.13 install. |
| Missing Linux `libgomp.so.1` | Install the distribution's OpenMP runtime (`libgomp1` on supported Debian/Ubuntu systems). Do not install CUDA. |
| Missing macOS `libomp.dylib` | Follow setup's Homebrew or official-library guidance; note that Apple Silicon and Intel binary compatibility are not yet validated. |
| No internet or package download fails | Setup is not guaranteed offline. Verify connectivity/proxy, avoid untrusted mirrors, rerun when available. |
| Git LFS pointer or model missing | Ensure the published repo includes exact portable model artifacts; if LFS is configured use `git lfs pull`. Never fabricate replacement models. |
| Hash mismatch | Stop. A frozen model does not match the manifest; restore the correct release artifact, don't recalculate hashes to hide the mismatch. |
| CUDA / insufficient driver | Likely an older Windows-serialized Stage 1 artifact was loaded. Use the current portable CPU XGBoost JSON bundle and manifest. |
| LightGBM / SHAP import failure | Read the complete traceback; check installed pinned Python deps and OS native runtimes. No blanket dependency upgrades. |
| Port 8000 or 5173 occupied | Stop the conflicting local application, then retry launcher. Avoid changing localhost to public interfaces. |
| Dashboard backend offline | Read launcher output and visit http://127.0.0.1:8000/health. A process listening on a port is not proof ML loaded successfully. |
| Live Monitor Sync/Reset problem | Confirm matching latest frontend/backend files, inspect browser console and backend log, rerun the project's regression tests. |
| Policy Auditor rejects CSV | Check exact 12 UCI columns, valid numeric fields, recorded `Action`, 5 MB and 5,000 row limits. No guarantee synthetic rows produce flags. |
| Browser opens but frontend errors | Run `cd frontend && npm ci && npm run build`; check correct Node 22 baseline. |

For help debugging an unfamiliar system, collect the **OS/architecture**, Python/Node versions, setup output, `/health` response, and full exception traceback—**never credentials, tokens or private `.env` values**.
