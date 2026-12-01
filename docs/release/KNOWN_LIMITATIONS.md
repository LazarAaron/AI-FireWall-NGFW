# Known Limitations — AI-Driven NGFW (Aurora Command)

1. **Simulation & Advisory Scope Only:** The application does not capture live network packets or execute OS firewall commands (`iptables`/`nftables`). All mitigation outputs are advisory recommendations for human review.
2. **Dataset & Distribution Shift Constraints:** Stage 1 (`UCI Firewall`) and Stage 2 (`UNSW-NB15`) are trained on historical benchmark datasets. Real-world enterprise traffic differs in feature distributions and protocol mixes; Stage 2 macro-F1 (`0.5449`) reflects class imbalance across rare attack families (`Worms`, `Analysis`, `Backdoor`, `Shellcode`).
3. **No Zero-Day Attack Guarantee:** Stage 1 Isolation Forest (`5.34` alerts per 1,000 allow flows) flags statistical outliers among `allow` traffic for admin review rather than guaranteeing zero-day detection.
4. **Python & Node Runtime Pinning:** Pinned wheels in `requirements.txt` target **Python 3.13** (`3.13.x`) and **Node.js 22** (`.python-version`, `.nvmrc`).
5. **v1 Artifact Portability:** `v1` joblib artifacts (`ml/artifacts/*.joblib`) are retained for baseline comparison but are not guaranteed portable across OS/XGBoost versions; `v2` (`v2_stage1_full_15_portable`) is the portable release engine.
6. **Pending Linux & Remote CI Execution:** Linux scripts and GitHub Actions CI workflow are implemented and audited, but have not yet been executed on a Linux host or remote GitHub runner, and `.git` is not initialized in the current workspace folder.
