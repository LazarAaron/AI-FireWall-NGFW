# Cross-Platform Troubleshooting

1. **Python 3.13 or Node.js 22 missing on a fresh machine:**
   - Run the native setup script (`.\scripts\setup_windows.ps1`, `bash scripts/setup_linux.sh`, or `bash scripts/setup_macos.sh`). It detects missing prerequisites without requiring Python first and offers approved package-manager installation (`winget`, `apt-get`, or `brew`) or prints official download links.
   - If you just installed Python or Node.js and the current terminal still does not see it, close and reopen the terminal and re-run setup.
2. **`GET /ws/live-monitor -> 404` or `No supported WebSocket library detected`:**
   - Re-run setup or `.venv` `pip install -r requirements.txt` (includes `uvicorn[standard]==0.55.0` and `websockets==17.4`).
3. **macOS or Linux LightGBM/XGBoost shared library error (`libomp` / `libgomp`):**
   - **Ubuntu/Debian:** `sudo apt-get update && sudo apt-get install -y libgomp1 python3.13-venv`
   - **macOS:** `brew install libomp`
4. **`Artifact ... is a Git LFS pointer`:**
   - Run `git lfs install && git lfs pull` to download binary model artifacts, then run `check_environment.py`.
5. **Corrupted `.venv` or interrupted installation:**
   - Re-run setup with `-RecreateVenv` (Windows) or `--recreate-venv` (Linux/macOS) to rebuild `.venv` cleanly without touching project data or models.
6. **Port `8000` or `5173` already in use:**
   - Stop any existing `uvicorn` or `node`/`vite` process on `127.0.0.1:8000` or `127.0.0.1:5173` and re-run the launcher.
7. **Offline installation attempt:**
   - Fresh `pip install -r requirements.txt` and `npm ci` require internet access (unless a local pip/npm cache already holds all pinned wheels and packages).
