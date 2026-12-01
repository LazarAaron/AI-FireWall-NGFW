# Policy Log Auditor — usage and example CSVs

[README](../../README.md)

## What it does

The Policy Log Auditor accepts **historical UCI-style firewall logs** and compares the recorded `Action` against Stage 1 model predictions. It can surface policy mismatches and eligible allowed-flow anomaly-review flags, then let a user inspect and export findings. A mismatch alone is not proof that the historical rule was unsafe.

## Accepted CSV format

The 12 required fields are:

```csv
Source Port,Destination Port,NAT Source Port,NAT Destination Port,Action,Bytes,Bytes Sent,Bytes Received,Packets,Elapsed Time (sec),pkts_sent,pkts_received
```

The 11 numeric columns use nonnegative flow counters/valid port ranges; `Action` should be one of `allow`, `deny`, `drop`, `reset-both`. Keep column names unmodified. **Current limits:** maximum 5 MB and 5,000 rows per upload. The API may reject malformed files with HTTP 422.

## Demo files included with documentation pack

| File | Rows | Action counts | Purpose |
|---|---:|---|---|
| [`aurora_policy_auditor_flags_demo.csv`](../../data/samples/aurora_policy_auditor_flags_demo.csv) | 170 | allow 82, deny 43, drop 37, reset-both 8 | Diverse synthetic log scenarios. |
| [`ngfw_policy_audit_sample.csv`](../../data/samples/ngfw_policy_audit_sample.csv) | 36 | allow 15, deny 12, drop 9 | Small synthetic smoke test. |

Both files have been inspected for column presence and row counts in this documentation pack. A prior Antigravity report states both were successfully used in a real Policy Auditor browser E2E test on Windows; the documentation-writing environment has **not** reconnected to the backend to independently rerun that test.

**Flags are not predetermined.** The model computes them based on inferred actions and anomaly thresholds, so don't assert a fixed flag count without showing actual audit output. Synthetic recorded `Action` labels are illustrative; they are not verified real-world incidents.

## Steps to demonstrate

1. Launch Aurora Command and open `http://127.0.0.1:5173/`.
2. Select **Policy Log Auditor**.
3. Upload one of the sample CSVs.
4. Start audit; inspect total records, action distribution, mismatches, review flags and sample details.
5. Export a CSV or JSON result and verify field contents.
6. Try an invalid header or malformed row to show validation safely rejects it.

## Authentic dataset

[UCI Internet Firewall Data](https://archive.ics.uci.edu/dataset/542/internet+firewall+data) provides genuine historical logs in `log2.csv`. Use a subset of no more than 5,000 rows and 5 MB. If claiming accuracy, use only the project's designated held-out evaluation protocol—not hand-picked, duplicated, training, or synthetic rows.

**Caution:** CSV export should sanitize spreadsheet formula prefixes in untrusted text. Do not open arbitrary downloaded CSVs with macros enabled.
