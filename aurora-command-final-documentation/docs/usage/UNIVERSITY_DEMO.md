# University demo walkthrough

[README](../../README.md) · [Policy Auditor](POLICY_AUDITOR.md)

## Before presenting

1. Run the platform's setup once; launch with the corresponding `run_*` script.
2. Confirm `http://127.0.0.1:8000/health` indicates the ML engine is ready.
3. Open `http://127.0.0.1:5173/`, confirm all six navigation pages load.
4. Check you have the included Policy Auditor synthetic CSV files in `data/samples/`.
5. Keep the application on a **trusted localhost** machine. No internet is needed for ordinary post-installation CPU demo unless your setup depends on a download.

## Suggested 6–8-minute demonstration

| Segment | Demonstration | Explain honestly |
|---|---|---|
| 1. Introduction | Overview health and two-model pipeline | Two datasets/tasks, simulation and log-analysis only; no live traffic interception. |
| 2. Live Monitor | Start replay, inspect event, Pause/Resume, Sync, Reset Replay | Browser/backend shared state; synthetic events are not captured from this machine. |
| 3. Investigation Lab | Run a curated sample, review prediction, reveal truth | Ground truth hidden before inference, reveal is for evaluation. |
| 4. Manual Flow Tester | Stage 1 and Stage 2 examples | Actual frozen model inference, not a hardcoded attack-label demo. |
| 5. Policy Log Auditor | Upload `data/samples/aurora_policy_auditor_flags_demo.csv` | Synthetic CSV tests workflow; mismatch does not prove harmful firewall rule. |
| 6. Model Analytics | Official-test metrics and per-class results | Stage 2 has significant false positives and generalization limits. |

## Questions to anticipate

**Does this block network connections?** No. It generates advisory policy/mitigation information; it does not execute `iptables` or hook operating-system networking.

**Is Stage 1 a real-time pre-decision firewall?** Not validated as such. Its full trained feature set contains post-action NAT/log information, appropriate for historical auditing.

**Does Isolation Forest catch zero-day attacks?** It detects atypical allowed-log records relative to its calibration. It cannot guarantee zero-day detection or establish malicious intent.

**Why only a 0.5449 Stage 2 Macro-F1?** Because family-level classification remains difficult and shift/rare classes matter; show the official performance and the unsuccessful generalization honestly.

**Can someone install this on a Mac?** A macOS installer exists, but actual macOS execution was not confirmed by the latest supplied audit. Report this as pending.

## Recovery during a demo

- If dashboard says offline, inspect `/health` and launcher logs.
- If replay freezes, use Stop, Reset Replay and Start; don't refresh repeatedly without checking backend status.
- If the auditor rejects a CSV, use the included verified-header demo file and check row/size limits.
- If a model artifact fails its checksum check, do not bypass verification or substitute dummy predictions.
