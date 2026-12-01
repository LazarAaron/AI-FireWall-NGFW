AICS TA II — COMPREHENSIVE PROJECT SPECIFICATION & ENGINEERING BLUEPRINT

# AI-Driven Next-Generation Firewall

**Automated Policy Enforcement, Zero-Day Anomaly Detection, and Multi-Class Attack Classification**

| Property | Specification |
| --- | --- |
| **Project Title** | **AI-Driven Next-Generation Firewall: Automated Policy Enforcement, Zero-Day Anomaly Detection, and Multi-Class Attack Classification** |
| **Course & Track** | Artificial Intelligence in Cybersecurity (AICS TA II) |
| **Primary UCI Dataset** | Internet Firewall Data (UCI ID 542, `log2.csv`) — [archive.ics.uci.edu/dataset/542/internet+firewall+data](https://archive.ics.uci.edu/dataset/542/internet+firewall+data) |
| **Secondary Attack Dataset** | UNSW-NB15 Pre-Split Partitions (Kaggle) — [kaggle.com/datasets/mrwellsdavid/unsw-nb15](https://www.kaggle.com/datasets/mrwellsdavid/unsw-nb15) |
| **Core Architecture** | Non-Merged Two-Stage ML Pipeline (Supervised Policy + Unsupervised Zero-Day Guard + Multi-Class Attack Classifier) |
| **Implementation Stack** | Python 3.10+, Scikit-Learn, XGBoost, LightGBM, Imbalanced-Learn (SMOTE), SHAP, FastAPI, React.js (Vite + Tailwind CSS + Recharts) |

---

## 1. Executive Summary & Problem Statement

Enterprise and campus networks traditionally depend on static, rule-based firewalls configured manually by administrators. As network traffic scales and encrypted HTTPS/TLS communications dominate modern workloads, manually maintained access control lists (ACLs) accumulate shadowed, redundant, or overly permissive rules. Simultaneously, standalone Intrusion Detection Systems (IDS) only generate passive alerts without prescribing granular, real-time enforcement actions.

This project addresses both limitations by designing and implementing a full-stack **AI-Driven Next-Generation Firewall (NGFW)**. Instead of building a single passive classifier, the system unifies three complementary defensive capabilities behind an interactive Security Operations Center (SOC) web dashboard: automated four-tier firewall policy enforcement (`allow`, `deny`, `drop`, `reset-both`), unsupervised behavioral zero-day anomaly protection for inbound and outbound flows, and multi-class cyberattack identification mapped directly to actionable Linux `iptables` mitigation commands.

Every model operates strictly on lightweight, bidirectional network flow metadata—ports, packet counts, byte volumes, duration, and protocol statistics—eliminating the need for deep packet inspection (DPI). Consequently, the firewall preserves user privacy, maintains low inference latency, and functions reliably even when application payloads are encrypted.

### 1.1 Project Positioning & Class Uniqueness

An audit of all 25 class submissions established heavy concentration in phishing/URL detection (3 teams), passive network intrusion/anomaly detection (5 teams), Android malware classification (2 teams), and recommendation engines (2 teams). To eliminate topic and dataset collision while delivering superior engineering depth, this project differentiates itself along four axes:

- **Active Enforcement Over Passive Alerting:** Focuses on predicting exact firewall policy actions and synthesizing deployable `iptables` rules rather than merely printing binary alert flags.
- **Bidirectional Traffic Telemetry:** Explicitly monitors outbound (`Bytes Sent` / `sbytes`, `pkts_sent` / `spkts`) alongside inbound traffic (`Bytes Received` / `dbytes`, `pkts_received` / `dpkts`) to expose asymmetric threats such as outbound data exfiltration and inbound packet floods.
- **Firewall Misconfiguration Auditing:** Introduces an Audit Mode that scans historical firewall logs to detect policy loopholes where legacy static rules permitted dangerous flows.
- **Rationale for Abandoning Kitsune:** An earlier proposal (Team 11) explored the Kitsune Network Attack dataset (~17.7 GB archive, ~27.17 million packets, 115 abstract damped-window statistical features across separate per-attack archives). Kitsune was formally replaced with the UCI Internet Firewall and Kaggle UNSW-NB15 datasets because flow-level features train rapidly on consumer hardware, produce clear SHAP visual explanations for evaluators, and align natively with firewall enforcement logic.

> **Non-Negotiable Architectural & Safety Constraints**
>
> 1. **Zero Dataset Merging:** Never concatenate UCI `log2.csv` and UNSW-NB15 CSVs into a single training table; their schemas, flow extractors, and target semantics are incompatible. Run them as two independent models coordinated by a unified FastAPI orchestration layer.
> 2. **Safe Live Simulation Over Kernel Hooks:** Do not hook into Windows OS network drivers (e.g., WinDivert or raw Scapy inline dropping), which risk freezing host connectivity during live grading. Use a deterministic FastAPI **Live Traffic Replay Streamer** feeding unseen test-set flows alongside one-click synthetic attack injectors.

---

## 2. Complete Dataset Specifications & Data Integrity Audit

The project utilizes two verified public cybersecurity benchmarks: one from the UCI Machine Learning Repository (satisfying the mandatory UCI dataset requirement) and one from Kaggle to supply modern, labeled multi-class cyberattack traffic.

### 2.1 Dataset 1 (Stage 1 — Policy Engine): UCI Internet Firewall Data

Collected from a production university firewall at Firat University and published by **Ertam & Kaya (2018)** and hosted on the **UCI Machine Learning Repository (ID 542)** under a CC BY 4.0 license (DOI: `10.24432/C5131M`), this dataset consists of a single 2.7 MB file (`log2.csv`) containing exactly **65,532 flow records, 12 columns** (11 numeric features + 1 categorical target), and **zero missing values**.

| Column Name | Data Type | Traffic Direction | Operational Meaning & Security Relevance |
| --- | --- | --- | --- |
| `Source Port` | Integer | Outbound / Client | Originating TCP/UDP port; ephemeral ports vs. hijacked system ports. |
| `Destination Port` | Integer | Inbound / Service | Targeted service port (e.g., 80 HTTP, 443 HTTPS, 22 SSH, 445 SMB, 53 DNS). |
| `NAT Source Port` | Integer | Translated Outbound | Post-NAT source port assigned by gateway; `0` indicates blocked before translation. |
| `NAT Destination Port` | Integer | Translated Inbound | Post-NAT destination port; `0` strongly correlates with dropped probes/scans. |
| `Bytes` | Integer | Bidirectional Total | Combined byte volume transferred across the entire connection lifecycle. |
| `Bytes Sent` | Integer | Outbound | Bytes transmitted from source; extreme spikes indicate outbound data exfiltration. |
| `Bytes Received` | Integer | Inbound | Bytes returned by destination; `0` on probes signals unanswered scan packets. |
| `Packets` | Integer | Bidirectional Total | Total packets exchanged during the logged session. |
| `pkts_sent` | Integer | Outbound | Count of outbound packets; rapid bursts indicate DoS or flood behavior. |
| `pkts_received` | Integer | Inbound | Count of inbound response packets returned by remote endpoint. |
| `Elapsed Time (sec)` | Integer | Session Duration | Connection duration in seconds; near-zero duration with high packets indicates bursts. |
| `Action (Target)` | Categorical | Policy Output | Firewall decision label: `allow`, `deny`, `drop`, or `reset-both`. |

### 2.2 UCI Target Distribution & Known Data Pitfalls

A critical discovery during exploratory analysis is the severe class imbalance in `log2.csv`, alongside a minor documentation discrepancy and exact duplicate rows that must be documented and handled cleanly:

| Action Class | Raw Count | Raw Share | Post-Dedup Notes | Firewall Enforcement Semantics |
| --- | --- | --- | --- | --- |
| `allow` | 37,640 | 57.44% | Majority baseline | Permits session traversal; used to train the unsupervised Zero-Day Guard. |
| `deny` | 14,987 | 22.87% | Drops to 8,042 unique | Actively rejects traffic and returns an explicit denial notice to sender. |
| `drop` | 12,851 | 19.61% | Drops to 11,635 unique | Silently discards packets without reply, concealing open/closed ports from scanners. |
| `reset-both` | 54 | 0.08% | Remains 54 unique | Sends TCP RST packets to both endpoints to forcibly sever active malicious sessions. |

- **Documentation Discrepancy Note:** The UCI repository description text contains a well-known typographical error listing the four classes as `allow`, `action`, `drop`, and `reset-both`. Inside `log2.csv`, the true label string is `deny`.
- **Deduplication & Leakage Protocol:** Log files naturally contain repeated identical probe rows. Document both raw and deduplicated counts in EDA, perform a stratified train/test split (80/20) **before** applying SMOTE oversampling, and never let synthetic samples cross into the holdout evaluation split.

### 2.3 Dataset 2 (Stage 2 — Attack Classifier): Kaggle UNSW-NB15

Created by the Australian Centre for Cyber Security (ACCS) using the IXIA PerfectStorm generator and Argus/Bro-IDS flow extractors (**Moustafa & Slay, 2015; Moustafa & Slay, 2016**), UNSW-NB15 blends realistic modern benign network traffic with contemporary synthetic cyberattacks. Rather than ingesting the full 2.54-million-record raw dump, this project uses the official pre-configured partitions hosted on **Kaggle (UNSW-NB15)**: **175,341 training records** and **82,332 testing records** across **45 columns**.

| Feature Group | Count | Representative Attributes in Pre-Split CSVs |
| --- | --- | --- |
| Identifier *(Drop)* | 1 | `id` — Row index; must be dropped immediately to prevent index-memorization leakage. |
| Basic Flow Features | 15 | `dur`, `proto`, `service`, `state`, `spkts`, `dpkts`, `sbytes`, `dbytes`, `rate`, `sttl`, `dttl`, `sload`, `dload`, `sloss`, `dloss` |
| Content Features | 8 | `swin`, `dwin`, `stcpb`, `dtcpb`, `smean`, `dmean`, `trans_depth`, `response_body_len` |
| Time Features | 7 | `sinpkt`, `dinpkt`, `sjit`, `djit`, `tcprtt`, `synack`, `ackdat` |
| General Purpose | 5 | `is_sm_ips_ports`, `ct_state_ttl`, `ct_flw_http_mthd`, `is_ftp_login`, `ct_ftp_cmd` |
| Connection / Window | 7 | `ct_srv_src`, `ct_srv_dst`, `ct_dst_ltm`, `ct_src_ltm`, `ct_src_dport_ltm`, `ct_dst_sport_ltm`, `ct_dst_src_ltm` |
| Target Labels | 2 | `attack_cat` (10 classes: Normal + 9 attacks) and `label` (binary: `0` Normal, `1` Attack) |

### 2.4 UNSW-NB15 Preprocessing Safeguards (Mandatory Code Checks)

- **Filename-Swap Guard:** Certain Kaggle mirrors inadvertently swap the filenames of `UNSW_NB15_training-set.csv` and `UNSW_NB15_testing-set.csv` (placing 82,332 rows in the training filename and 175,341 rows in the testing filename). The loader script must assert row counts automatically: `if len(train_df) < len(test_df): train_df, test_df = test_df, train_df`.
- **Strict Target Isolation:** Always drop `id` immediately. When training the multi-class `attack_cat` classifier, drop `label` from the feature matrix; when training the binary detector, drop `attack_cat`.
- **Sentinel & Unseen Category Handling:** Clean whitespace and normalize case across categorical strings. Replace sentinel hyphens (`"-"`) in the `service` column with `"unknown"`. Because rare TCP states such as `ACC` and `CLO` appear only in the test partition and not in training, fit `OneHotEncoder(handle_unknown="ignore")` strictly on the training set.
- **Attack Taxonomy Coverage:** The 9 attack families—`DoS`, `Exploits`, `Fuzzers`, `Reconnaissance`, `Backdoors`, `Generic`, `Analysis`, `Shellcode`, and `Worms`—exhibit steep imbalance (especially `Worms`, `Shellcode`, `Backdoors`, and `Analysis`, each representing under 2% of records), requiring class-weighted boosting and targeted SMOTE experiments evaluated by per-class recall.

---

## 3. Unified System Architecture (Two-Stage NGFW Pipeline)

Rather than forcing incompatible datasets into one brittle table, the architecture models an enterprise Next-Generation Firewall where a fast policy-enforcement engine operates alongside a deep attack-diagnosis classifier, both feeding a unified risk-scoring, explainability, and mitigation control plane.

```text
INBOUND / OUTBOUND NETWORK FLOW TELEMETRY (Replay Stream / Manual Tester / Batch CSV)
   |
   +---> [ STAGE 1: AI POLICY & ZERO-DAY GATE ] (Trained on UCI Firewall: log2.csv)
   |        |-- Behavioral Feature Enrichment: Byte_Ratio, Bytes_Per_Packet, Packets_Per_Sec, NAT_Mismatch
   |        |-- Supervised Policy Classifier (XGBoost / LightGBM + SMOTE / Class Weights)
   |        |     -> Predicted Action: allow | deny | drop | reset-both + Probabilities
   |        +-- Unsupervised Zero-Day Shield (IsolationForest trained ONLY on 'allow')
   |              -> Outlier Flag (-1 / +1) + Continuous Anomaly Score
   |
   +---> [ STAGE 2: DEEP MULTI-CLASS ATTACK ENGINE ] (Trained on Kaggle UNSW-NB15)
   |        |-- Preprocessing ColumnTransformer (Numeric + OHE handle_unknown='ignore')
   |        |-- Binary Threat Gate: Normal (0) vs. Attack (1)
   |        |-- Multi-Class Classifier (LightGBM / XGBoost): 9 Named Attack Families
   |        +-- Playbook Mapper: Translates Attack Family -> Recommended Firewall Action
   |
   +---> [ STAGE 3: RISK SCORING, EXPLAINABILITY & SOC CONTROL LAYER ] (FastAPI + React)
            |-- Confidence-Gated Risk Engine: Unified 0-100 Threat Score
            |-- Local SHAP Attribution (TreeExplainer): Top 3 Feature Contributions
            |-- Mitigation Synthesizer: Copy-ready Linux iptables block/rate-limit rules
            |-- Deterministic Incident Brief Layer: Template-based 2-sentence plain-English SOC summary
            +-- Firewall Policy Auditor: Detects static-rule loopholes in batch CSV logs
```

---

## 4. Machine Learning Methodology & Research Rigor

To ensure this project meets graduate-level analytical rigor rather than functioning as a default script, the training workflow directly confronts class imbalance, feature engineering, model comparison, and zero-day generalization.

### 4.1 Solving the "Accuracy Trap" on UCI Firewall Data

Because `reset-both` represents only 0.08% (54 of 65,532) of UCI logs, an unadjusted Random Forest classifier routinely reports ~99.8% overall accuracy while silently misclassifying roughly 77% of `reset-both` flows—failing precisely on the emergency session-termination cases that matter most. The methodology exposes and resolves this trap through four disciplined steps:

1. **Leakage-Free Splitting:** Apply an 80/20 stratified train-test split on raw/cleaned UCI data before any scaling or resampling.
2. **Pipeline-Wrapped Resampling:** Wrap SMOTE / Borderline-SMOTE inside an `imblearn.pipeline.Pipeline` so synthetic minority generation executes strictly within training folds during 5-fold stratified cross-validation.
3. **Four-Model Benchmark Matrix:** Compare a baseline **Decision Tree / Logistic Regression** against **Random Forest**, **XGBoost**, and **LightGBM** under three imbalance strategies: (a) Default Unweighted, (b) Balanced Class Weights, and (c) SMOTE + Class Weights.
4. **Imbalance-Sensitive Metrics:** Select the production champion model using **Macro-F1**, **Per-Class Recall on `reset-both`**, **Precision-Recall AUC (PR-AUC)**, and full normalized confusion matrices—never raw accuracy alone.

### 4.2 Engineered Attack-Aware Behavioral Features (Stage 1)

Four derived ratios transform raw port and counter logs into directional security signals capable of exposing flooding, scanning, and covert exfiltration (using small stabilizing constants to prevent division by zero):

> **1. Outbound Asymmetry:** Byte_Ratio = Bytes Sent ÷ (Bytes Received + 1)
>
> **2. Packet Density:** Bytes_Per_Packet = Bytes ÷ (Packets + 10⁻⁶)
>
> **3. Burst Velocity:** Packets_Per_Sec = Packets ÷ (Elapsed Time + 10⁻³)
>
> **4. Translation Anomaly:** NAT_Mismatch = 1 if (NAT Destination Port = 0) or (NAT Destination Port ≠ Destination Port), else 0

- High `Byte_Ratio` over standard port 443/80 exposes stealthy **Outbound Data Exfiltration** (massive upload, negligible server reply).
- High `Packets_Per_Sec` paired with low `Bytes_Per_Packet` pinpoints header-only **SYN / DoS Packet Floods**.
- `NAT_Mismatch = 1` paired with `Packets ≤ 2` and `Bytes Received = 0` identifies **Stealth Port Scanning and Probing**.

### 4.3 Unsupervised Zero-Day Shield (Dual-Layer Defense)

Supervised classifiers can be evaded when attackers mimic permitted ports or craft unfamiliar traffic shapes. To close this gap, Stage 1 fits an unsupervised `IsolationForest` (`contamination=0.02`, tuned via validation false-alarm rate) exclusively on verified normal `allow` training records. During live inference, whenever the supervised classifier predicts `allow` yet the `IsolationForest` flags the flow as an outlier (score below threshold), the engine overrides blind permission and escalates the flow to **Suspected Zero-Day / Exfiltration Quarantine**.

---

## 5. Novelty Features, Threat Scoring & Active Defense Playbooks

### 5.1 Confidence-Gated Tiered Response (0–100 Threat Score)

Instead of triggering hard network blocks on uncertain edge cases, Stage 3 computes a composite **Threat Score (0–100)** combining the supervised non-allow probability (`P_threat = 1 − P(allow)`), Stage 2 attack probability (when available), and the normalized `IsolationForest` anomaly penalty:

| Threat Score | Severity Tier | Automated Firewall & SOC Workflow Action |
| --- | --- | --- |
| **85 – 100** | **Critical / Auto-Block** | Immediately enforces predicted `drop` or `reset-both`, synthesizes a deployable Linux `iptables` rule, logs SHAP top-3 factors, and raises a high-priority red SOC alert. |
| **50 – 84** | **Medium / Quarantine** | Routes ambiguous predictions or Zero-Day `IsolationForest` overrides into an Admin Review Queue to prevent false-positive outages while blocking unverified escalation. |
| **0 – 49** | **Low / Permitted** | Permits connection (`allow`) and streams flow telemetry into baseline inbound/outbound throughput graphs. |

### 5.2 Attack-to-Enforcement Playbook Matrix

When Stage 2 classifies a malicious flow into one of UNSW-NB15's nine attack families—or Stage 1 flags a zero-day behavioral outlier—the Playbook Mapper converts the threat label into an exact firewall enforcement stance and Linux `iptables` rule:

| Detected Threat | Observed Flow Behavior | Enforcement | Auto-Generated Mitigation Rule |
| --- | --- | --- | --- |
| `DoS` / `Worms` | High packet velocity flooding or rapid lateral self-propagation | `drop` (Silent) | `iptables -A INPUT -s <SRC_IP> -j DROP` + connection rate-limit recommendation |
| `Exploits` / `Backdoors` / `Shellcode` | Active payload exploitation, reverse shell, or unauthorized C2 channel | `reset-both` (Kill) | `iptables -A INPUT -p tcp -s <SRC_IP> -j REJECT --reject-with tcp-reset` + immediate SOC alert |
| `Reconnaissance` / `Analysis` | Port sweeps, OS fingerprinting, and service enumeration probes | `drop` (Stealth) | `iptables -A INPUT -s <SRC_IP> -p tcp --dport <DPORT> -j DROP` (hides port state) |
| `Fuzzers` / `Generic` | Malformed protocol inputs or block-cipher probing bursts | `deny` + Cooldown | `iptables -A INPUT -s <SRC_IP> -j REJECT` + temporary quarantine cooldown |
| **Zero-Day Anomaly** (Stage 1 Guard) | Classifier predicts `allow`, but `IsolationForest` flags abnormal outbound `Byte_Ratio` | **Quarantine** | Flag as suspected **Data Exfiltration / Evasion**; isolate endpoint and alert administrator |

### 5.3 Firewall Misconfiguration Auditor (Audit Mode)

Administrators can upload any historical firewall CSV matching the UCI schema into the dashboard's Audit Mode. The backend runs batch inference and isolates every **Policy Mismatch**—flows where the static firewall logged `Action = allow` yet the AI Policy Engine predicts `drop`, `deny`, or `reset-both` with confidence exceeding 85%. The module outputs an audit summary count, highlights the vulnerable destination ports, and allows CSV export of remediated rule recommendations.

### 5.4 SHAP Explainability & Deterministic Incident Brief

Black-box security alerts suffer from low analyst trust. Every flagged connection invokes **SHAP (`TreeExplainer`)** to compute exact local feature attributions in milliseconds, surfacing the top 3 numerical drivers (e.g., *+42% risk from `Byte_Ratio`, +31% from `NAT_Mismatch`, +18% from `Packets_Per_Sec`*). When an administrator clicks **Generate Incident Brief**, the backend uses a deterministic template-based summary built from the predicted label, threat score, severity tier, and top 3 SHAP drivers to produce a two-sentence plain-English SOC brief—requiring no external LLM APIs so the system runs completely offline.

---

## 6. Frameworks, Technology Stack & Repository Blueprint

| Layer | Frameworks & Libraries | Role in System |
| --- | --- | --- |
| Data & ML Training | Python 3.10+, `pandas`, `numpy`, `scikit-learn`, `imbalanced-learn` | ETL pipelines, stratified splitting, SMOTE resampling, `IsolationForest`, baseline models, and serialization via `joblib`. |
| Gradient Boosting & XAI | `xgboost`, `lightgbm`, `shap`, `matplotlib`, `seaborn` | High-accuracy tabular classification for Stage 1 & Stage 2, fast tree-path SHAP explainability, and report-ready PNG figures. |
| Backend API Server | `FastAPI`, `uvicorn`, `pydantic`, `python-multipart` | Low-latency async REST/WebSocket inference server, schema validation, CSV upload auditing, live traffic replay, and deterministic template-based incident briefs. |
| Frontend SOC Dashboard | `React.js` (Vite), `Tailwind CSS`, `Recharts`, `lucide-react`, `axios` | Dark-mode SOC interface displaying live inbound/outbound throughput graphs, color-coded alert logs, SHAP bars, manual flow tester, and auditor. |
| Development Environment | Windows 10/11, Visual Studio Code, Python `venv`, Node.js 18+ | Isolated virtual environments, reproducible `requirements.txt`, and zero host network-driver modifications. |

### 6.1 Complete Target Repository Structure

```text
ai-firewall-ngfw/
├── data/
│   ├── raw/
│   │   ├── log2.csv                        # UCI Internet Firewall Data (ID 542)
│   │   ├── UNSW_NB15_training-set.csv      # Kaggle UNSW-NB15 (175,341 rows)
│   │   └── UNSW_NB15_testing-set.csv       # Kaggle UNSW-NB15 (82,332 rows)
│   └── sample_demo_flows.json              # Curated test flows for live simulator & attack presets
├── ml/
│   ├── preprocess_uci.py                   # Cleaning, dedup audit, 4 engineered behavioral features
│   ├── train_policy_engine.py              # Stage 1: 4-model benchmark + SMOTE + IsolationForest + SHAP
│   ├── train_attack_classifier.py          # Stage 2: UNSW-NB15 cleaner, swap-guard, Binary & Multi-Class
│   ├── evaluate_and_plots.py               # Confusion matrices, Macro-F1 tables, PR-AUC, SHAP summary plots
│   └── artifacts/                          # Saved .joblib pipelines, encoders, explainers, metrics.json
├── backend/
│   ├── main.py                             # FastAPI application, CORS config, REST & WebSocket routes
│   ├── schemas.py                          # Pydantic request/response contracts for Stage 1 & Stage 2
│   ├── engine.py                           # Model loader, Threat Score calculation, SHAP top-3 extractor
│   ├── mitigation.py                       # Playbook mapper, iptables builder, deterministic incident brief
│   └── simulator.py                        # Live test-set flow streamer & one-click attack injector
├── frontend/
│   ├── package.json                        # React, Vite, Tailwind CSS, Recharts, Lucide, Axios
│   └── src/
│       ├── App.jsx                         # Main SOC navigation shell & global alert state
│       ├── components/
│       │   ├── LiveMonitor.jsx             # KPI cards, Inbound/Outbound chart, Alert Feed, Inject Bar
│       │   ├── InspectorDrawer.jsx         # Threat gauge, SHAP bar chart, iptables box, AI Brief button
│       │   ├── ManualTester.jsx            # Interactive Stage 1 (UCI) & Stage 2 (UNSW) form testers
│       │   └── PolicyAuditor.jsx           # Drag-and-drop CSV batch auditor & mismatch export table
│       └── services/api.js                 # Axios client & WebSocket stream helper
├── reports/
│   └── figures/                            # High-DPI PNG charts for academic report & viva slides
├── requirements.txt                        # Pinned Python dependencies
```

---

## 7. Backend API Contracts & Frontend SOC Dashboard Design

### 7.1 FastAPI Endpoint Specification

| Endpoint | Input Payload | JSON Response Output |
| --- | --- | --- |
| `POST /api/v1/predict-policy` | 11 raw UCI numeric flow fields (ports, bytes, packets, duration) | `predicted_action`, class probabilities, `is_zero_day_anomaly`, `threat_score` (0–100), `tier`, `shap_top3`, `iptables_rule`. |
| `POST /api/v1/classify-attack` | 42 UNSW-NB15 flow attributes (or preset attack profile) | `is_attack`, `attack_family`, confidence, mapped `recommended_action`, `threat_score`, `shap_top3`, `iptables_rule`. |
| `GET /api/v1/stream/next-flow` (or `WS /ws/live-monitor`) | Optional speed parameter (default 1–2 flows/sec) | Streams unseen holdout flows mixing normal and malicious records with full Stage 1/2 enrichment and directional byte metrics. |
| `POST /api/v1/simulate-attack/{type}` | Path param: `dos`, `port_scan`, `exfiltration`, or `backdoor` | Injects a realistic synthetic threat vector into the live stream and returns its live detection, SHAP rationale, and generated mitigation rule. |
| `POST /api/v1/audit-logs` | Multipart CSV upload matching UCI 12-column schema | `total_scanned`, `mismatch_count`, top risky ports, and itemized array of static `allow` flows flagged by AI as high-confidence threats. |
| `POST /api/v1/explain-incident` | Flagged flow JSON + predicted label + `threat_score` + `tier` + `shap_top3` | 2-sentence plain-English executive summary and remediation checklist via deterministic template engine. |

### 7.2 Frontend SOC Dashboard Views (React.js)

1. **Live Inbound / Outbound Monitor:** Displays four top-level operational metrics (Total Flows Inspected, Blocked Rate %, Critical Alerts, Zero-Day Anomalies), a dual-series Recharts area chart plotting real-time **Inbound vs. Outbound Bytes**, a scrollable color-coded Threat Decision Feed (Green = `allow`, Amber = Quarantine/`deny`, Red = `drop`/`reset-both`), and a four-button **Attack Injection Control Bar** (`Inject DoS Flood`, `Inject Port Scan`, `Inject Data Exfiltration`, `Inject Exploit/Backdoor`).
2. **Inspector & Explainability Drawer:** Clicking any alert row opens a slide-over detail drawer featuring the 0–100 Threat Score gauge, a horizontal Recharts bar graph of the top 3 SHAP feature drivers, a one-click copyable Linux `iptables` block command, and a **Generate Incident Brief** button.
3. **Manual Flow Tester (Stage 1 & Stage 2 Tabs):** Allows evaluators to load normal or attack presets, adjust individual inputs (such as raising `Bytes Sent` or setting `NAT Destination Port = 0`), and observe instantaneous changes in predicted policy action, anomaly override, and SHAP bars.
4. **Firewall Policy Auditor:** Provides drag-and-drop CSV log inspection that renders detected static-firewall loopholes in a filterable table with one-click CSV report download.

---

## 8. Step-by-Step Build & Implementation Guide

### Step 0: Local Environment & Dataset Setup (Windows + VS Code)

1. Create the project folder `ai-firewall-ngfw` and download `log2.csv` from UCI ID 542 plus `UNSW_NB15_training-set.csv` and `UNSW_NB15_testing-set.csv` from Kaggle into `data/raw/`.
2. Create and activate a Python virtual environment inside VS Code terminal:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install pandas numpy scikit-learn imbalanced-learn xgboost lightgbm shap joblib matplotlib seaborn fastapi uvicorn pydantic python-multipart
```

3. Scaffold the React.js frontend inside `frontend/` using Vite and install charting/icon libraries:

```powershell
npm create vite@latest frontend -- --template react
cd frontend && npm install tailwindcss @tailwindcss/vite recharts lucide-react axios
```

### Phase 1: Data Pipeline, Model Training & Benchmarks (`ml/`)

1. Implement `ml/preprocess_uci.py` to load `log2.csv`, log raw vs. deduplicated class counts, engineer the 4 behavioral features (`Byte_Ratio`, `Bytes_Per_Packet`, `Packets_Per_Sec`, `NAT_Mismatch`), and export a clean stratified 80/20 split (`random_state=42`).
2. Implement `ml/train_policy_engine.py` to train Decision Tree, Random Forest, XGBoost, and LightGBM across Default vs. Class-Weighted vs. SMOTE-Pipeline configurations. Save the top Macro-F1 / `reset-both` recall champion model (`stage1_policy_model.joblib`), fit and save the `allow`-only `IsolationForest` (`stage1_anomaly_guard.joblib`), and persist a pre-initialized SHAP `TreeExplainer`.
3. Implement `ml/train_attack_classifier.py` with the automated UNSW-NB15 filename-swap guard, drop `id`, replace `service == "-"` with `"unknown"`, build a scikit-learn `ColumnTransformer` using `OneHotEncoder(handle_unknown="ignore")` for `proto`, `service`, and `state`, and train both the binary detector (`stage2_binary_model.joblib`) and 10-class attack classifier (`stage2_multiclass_model.joblib`) using class-weighted LightGBM/XGBoost.
4. Run `ml/evaluate_and_plots.py` to export high-resolution PNG figures into `reports/figures/` (UCI Before/After SMOTE Confusion Matrices, Model Macro-F1 Comparison Bar Chart, UNSW-NB15 Per-Class Recall Heatmap, and Global SHAP Feature Importance Summary) plus `data/sample_demo_flows.json` (100 curated unseen test rows for the live simulator).

### Phase 2: FastAPI Inference & Mitigation Backend (`backend/`)

1. Define strict Pydantic schemas in `backend/schemas.py` validating port ranges (0–65535), non-negative counters, and response structures.
2. Build `backend/engine.py` to load all `.joblib` artifacts once at startup (via FastAPI lifespan events), compute engineered features on the fly, merge classifier probabilities with the `IsolationForest` score into the 0–100 Threat Score, and extract the top 3 SHAP contributions per prediction.
3. Build `backend/mitigation.py` implementing the Attack-to-Enforcement Playbook table, Linux `iptables` rule string formatting, and a deterministic template-based incident brief built from the predicted label, threat score, tier, and top 3 SHAP drivers.
4. Build `backend/simulator.py` and wire all endpoints in `backend/main.py` with CORS enabled for `http://localhost:5173`. Start the backend with `uvicorn backend.main:app --reload` and verify every route via interactive Swagger UI at `http://localhost:8000/docs`.

### Phase 3: React.js SOC Dashboard (`frontend/`)

1. Configure API helpers in `frontend/src/services/api.js` pointing to `http://localhost:8000/api/v1`.
2. Build `LiveMonitor.jsx` with Play/Pause live stream controls, KPI counters, a dual-line Recharts Inbound vs. Outbound graph, the scrolling color-coded alert feed, and the four one-click Attack Injection buttons.
3. Build `InspectorDrawer.jsx` displaying the Threat Score gauge, SHAP horizontal bar chart, copy-to-clipboard `iptables` snippet, and Incident Brief panel.
4. Build `ManualTester.jsx` and `PolicyAuditor.jsx`, run `npm run dev`, and validate end-to-end latency (<150 ms per flow) and clean error handling when the backend toggles or is unavailable.

### Phase 4: Verification Checklist & 5-Minute Viva Demo Script

Before final GitHub submission and live demonstration, verify all technical milestones and rehearse this structured walkthrough:

- **Minute 1 — Architecture & Dataset Rigor:** Open `reports/figures/` to show the UCI 0.08% `reset-both` accuracy trap and the dramatic Macro-F1 / recall improvement achieved after SMOTE and class-weighted XGBoost/LightGBM, alongside UNSW-NB15's 9-attack benchmark chart.
- **Minute 2 — Live Bidirectional Monitoring:** Start the live traffic stream in the React SOC dashboard, pointing out normal inbound/outbound bandwidth patterns permitted at low Threat Scores.
- **Minute 3 — Live Attack Injection & Explainability:** Click **Inject Data Exfiltration** to demonstrate the Zero-Day `IsolationForest` catching an outbound spike over standard port 443, then click **Inject Exploit/Backdoor** to show Stage 2 classifying the exact attack family, triggering `reset-both`, displaying top-3 SHAP drivers, and outputting a ready-to-deploy `iptables` rule + 2-sentence incident brief.
- **Minute 4 — Manual Sensitivity Test:** Switch to the Manual Flow Tester, manually zero out `NAT Destination Port` or spike `Packets`, and let the evaluator watch the predicted firewall action flip live.
- **Minute 5 — Policy Misconfiguration Audit:** Upload a sample firewall CSV in Audit Mode to expose hidden static-rule loopholes where legacy `allow` entries are caught as high-confidence threats by the AI engine.

---

## 9. References

1. Ertam, F., & Kaya, M. (2018). Classification of firewall log files with multiclass support vector machine. *2018 6th International Symposium on Digital Forensic and Security (ISDFS)*, IEEE, pp. 1–4.
2. Ertam, F. (2019). *Internet Firewall Data* [Dataset]. UCI Machine Learning Repository (ID 542). DOI: 10.24432/C5131M. Available at: [https://archive.ics.uci.edu/dataset/542/internet+firewall+data](https://archive.ics.uci.edu/dataset/542/internet+firewall+data)
3. Moustafa, N., & Slay, J. (2015). UNSW-NB15: A comprehensive data set for network intrusion detection systems (UNSW-NB15 network data set). *2015 Military Communications and Information Systems Conference (MilCIS)*, IEEE, pp. 1–6. DOI: [10.1109/MilCIS.2015.7348942](https://doi.org/10.1109/MilCIS.2015.7348942)
4. Moustafa, N., & Slay, J. (2016). The evaluation of Network Anomaly Detection Systems: Statistical analysis of the UNSW-NB15 dataset and the comparison with the KDD99 dataset. *Information Security Journal: A Global Perspective*, pp. 1–14.
5. Australian Centre for Cyber Security (ACCS) / UNSW Canberra. *UNSW-NB15 Pre-Split Training and Testing Datasets* [Dataset]. Kaggle. Available at: [https://www.kaggle.com/datasets/mrwellsdavid/unsw-nb15](https://www.kaggle.com/datasets/mrwellsdavid/unsw-nb15)
