# Original proposal vs final implementation

The archived [`ORIGINAL_PROJECT_SPEC.md`](ORIGINAL_PROJECT_SPEC.md) is a **historical AICS TA II project planning document**. It shows the original motivation, dataset research, expected API and evaluation approach.

**Do not interpret it as the final deployed system specification.** Several proposals are intentionally superseded:

| Earlier design intention | Final project |
|---|---|
| Automated iptables enforcement and immediate blocking | Human-reviewed advisory rules only; never executes firewall changes. |
| Proved zero-day anomaly detection | Allow-only anomaly **review** with no zero-day detection guarantee. |
| Dark SOC dashboard | Aurora Command light/periwinkle UI. |
| Python 3.10+, Node 18+ | Supported baseline Python 3.13.x, Node 22.x. |
| Original separate binary and multiclass threat decisions | Calibrated final Stage 2 policy with frozen threshold 0.70. |
| Early hand-scaffolded React layout | Six-page app, shared Live Monitor Context and integrated tests. |

For current behavior use the root [README](../../README.md), [Architecture](../architecture/SYSTEM_ARCHITECTURE.md), [Models](../models/MODELS_AND_EVALUATION.md) and [Known limitations](../release/KNOWN_LIMITATIONS.md).
