# Release Checklist — AI-Driven NGFW (Aurora Command)

- [x] Frozen `v2` models untouched (weights, isotonic calibration, `tau=0.70`, 0.5% IF threshold)
- [x] Official-test metrics verified against `final_stage1_metrics.json` & `final_stage2_metrics.json`
- [x] SHA-256 artifact integrity verified (`check_environment.py`)
- [x] CPU-only inference parity verified (`verify_portability.py`)
- [x] Backend bound strictly to `127.0.0.1` with safe CORS and WebSocket Origin checks
- [x] No real OS firewall / `iptables` execution or external LLM calls
- [x] All 87 backend tests pass
- [x] All 26 frontend unit tests pass (`npm ci` + `npm run build` succeed)
- [x] All 6 frontend routes verified end-to-end in Playwright (`1440px`, `768px`, `390px`)
- [x] Windows native bootstrapper (`scripts/setup_windows.ps1 -NonInteractive`) & launcher (`scripts/run_windows.ps1 -NoBrowser -SmokeTest`) verified
- [x] macOS & Linux native bootstrappers/launchers (`scripts/setup_macos.sh`, `scripts/run_macos.sh`, `scripts/setup_linux.sh`, `scripts/run_linux.sh`) implemented and statically audited
- [ ] Local `.git` repository initialized / linked to target GitHub remote (absent in workspace)
- [ ] Live Linux setup/launcher execution verified on Linux host
- [ ] Live macOS (Apple Silicon & Intel) setup/launcher execution verified on macOS hosts
- [ ] Remote GitHub Actions CI run completed on GitHub (`ubuntu-latest`, `windows-latest`, `macos-latest`)
