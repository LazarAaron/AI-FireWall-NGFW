# University Demonstration Guide — Aurora Command

## Startup Commands
1. **Start FastAPI Backend (Terminal 1, from repo root):**
   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
   ```
2. **Start React Frontend (Terminal 2):**
   ```powershell
   cd frontend
   npm run dev -- --host 127.0.0.1 --port 5173
   ```
3. Open `http://127.0.0.1:5173/` in Chrome or Edge.

## Recommended Demonstration Flow
1. **Overview (`/`):** Confirm `API Connected`, `V2 Inference`, and `Sim Stopped` badges, and highlight the separation between Stage 1 (`0.9486` Macro-F1) and Stage 2 (`0.5449` Macro-F1).
2. **Model Analytics (`/model-analytics`):** Show official holdout comparisons (`v1` vs `v2`), confusion matrices, and explain the Stage 2 UNSW-NB15 distribution shift (`Normal FPR = 16.05%` on official test).
3. **Investigation Lab (`/investigation`):**
   - Run `s1_allow_normal` and `s1_allow_anomaly_review` -> show SHAP drivers and explain that an anomaly flag recommends admin review rather than proving a zero-day exploit.
   - Run `s2_dos_correct`, `s2_wrong_family`, and `s2_false_positive_normal` -> click **Reveal Actual Label** after inference to demonstrate calibrated `P(Attack)`, binary vs. family correctness, and honest error cases.
4. **Live Monitor (`/live-monitor`):** Click **Start** at `2x`–`5x`, observe real-time charts & feed, inject a synthetic `port_scan`, click a row to open the **Incident Detail Drawer**, and press `Escape` to close.
5. **Manual Flow Tester (`/manual-tester`):** Load the illustrative example for Stage 1 or Stage 2, run prediction, and show the non-executable advisory `iptables` output.
6. **Policy Log Auditor (`/policy-auditor`):** Upload a UCI-format `.csv` file, review flagged static-`allow` loopholes, and export `audit_mismatches.csv`.

## Troubleshooting
- **Backend Offline banner:** Ensure `uvicorn` is running on `127.0.0.1:8000` and no firewall blocks localhost loopback.
- **WebSocket Disconnected:** Confirm `websockets` is installed in `.venv` (`.\.venv\Scripts\python.exe -m pip show websockets`).
