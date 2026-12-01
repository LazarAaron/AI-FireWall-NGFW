# Known limitations and safety boundaries

[README](../../README.md) · [Verification and release](VERIFICATION_AND_RELEASE.md)

1. **Academic prototype:** This is a simulation and decision-support system, not a deployable next-generation firewall.
2. **No live enforcement or packet interception:** `iptables` examples are human-readable recommendations, never executed by the app.
3. **Local-only unauthenticated backend:** No login; don't expose services outside `127.0.0.1` or to the internet.
4. **Stage 1 feature timing:** Some UCI NAT/outcome features are post-decision; the model is best characterized as historical firewall-log policy auditing.
5. **Zero-day claims:** Isolation Forest anomalous allowed traffic does not establish previously unseen malicious behavior. Report empirical review rate, not a proven detection rate.
6. **Stage 2 shift:** Official-test Normal FPR 0.1605 despite substantially lower training-fold FPR. Analysis/Backdoor discrimination is weak. Do not claim cross-network reliability.
7. **Not fully calibrated attack families:** Binary attack score calibration is distinct from per-family probability reliability.
8. **Dataset/model provenance:** Frozen evaluation metrics are from specific benchmarks; live simulated replay does not prove benchmark accuracy.
9. **Platform portability:** Last supplied logs verify Windows; Linux/macOS launchers are implemented but have not been executed on those OSes in the provided reports. Intel macOS specifically untested. GitHub Actions remote execution pending.
10. **v1 artifacts:** Original `joblib` models may have platform-specific deserialization issues; production default prefers verified portable v2 assets.
11. **Automatic prereqs:** Fresh-machine dependency installation can require internet, package-manager support, admin approval and compatible native wheels.
12. **CSV limits:** 5 MB and 5,000 rows; malicious/malformed inputs must be rejected or safely handled.
13. **Research reproducibility:** Some large raw public datasets may not be distributed in the repo. Document acquisition links and source licenses.
14. **Security hardening:** Demo resource limits and localhost binding reduce but do not eliminate risks. Do not repurpose for public cloud deployment without a dedicated security review.
