# CBIC India Customs Inspection RL Environment

[![HuggingFace Spaces](https://img.shields.io/badge/🤗%20HuggingFace-Space-blue)](https://huggingface.co/spaces)

A **Reinforcement Learning environment** simulating a CBIC (Central Board of Indirect Taxes and Customs) officer reviewing import cargo manifests at Indian ports — built for the **Meta OpenEnv Round 1 Hackathon**.

---

## Overview

The agent acts as a customs officer at one of four Indian ports (**JNPT, Mundra, Chennai, Kolkata**) and must:

1. **Detect anomalies** in cargo manifests (Bill of Entry)
2. **Assign inspection channels** — GREEN / ORANGE / RED
3. **Draft Show Cause Notices** with legal citations

---

## Tasks

| Task | Steps | Difficulty | Description |
|------|-------|------------|-------------|
| `manifest-anomaly-detection` | 1 | Easy | Detect all anomaly types — severity-weighted recall |
| `channel-assignment` | 2 | Medium | Detect + assign channel — cross-consistency penalty |
| `show-cause-notice` | 3 | Hard | Full pipeline + SCN with Customs Act citations |

---

## Anomaly Types (8 total)

| Anomaly | Severity Weight |
|---------|----------------|
| `repeat_violator` | 1.5 |
| `high_risk_origin` | 1.4 |
| `weight_volume_mismatch` | 1.3 |
| `severe_undervaluation` | 1.3 |
| `new_iec_high_value` | 1.2 |
| `suspicious_routing` | 1.2 |
| `undisclosed_related_party` | 1.1 |
| `hs_code_risk` | 1.0 |

---

## Dataset

- **60 synthetic Bills of Entry** (seed=42)
- Distribution: 20 clean · 20 easy · 12 medium · 8 hard
- Ports: JNPT, Mundra, Chennai, Kolkata

---

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/reset` | Start new episode: `{"task_name": "...", "case_id": null}` |
| `POST` | `/step` | Submit action: `{"task": "...", "anomalies": [...]}` |
| `GET` | `/state` | Current episode state |
| `GET` | `/health` | Liveness probe |
| `GET` | `/tasks` | List available tasks |

### Example: Anomaly Detection Episode

```bash
# Reset
curl -X POST http://localhost:7860/reset \
  -H "Content-Type: application/json" \
  -d '{"task_name": "manifest-anomaly-detection"}'

# Step 1: Detect anomalies
curl -X POST http://localhost:7860/step \
  -H "Content-Type: application/json" \
  -d '{"task": "detect_anomalies", "anomalies": ["severe_undervaluation", "high_risk_origin"]}'
```

### Example: Full SCN Episode

```bash
# Reset
curl -X POST http://localhost:7860/reset \
  -H "Content-Type: application/json" \
  -d '{"task_name": "show-cause-notice"}'

# Step 1
curl -X POST http://localhost:7860/step \
  -d '{"task": "detect_anomalies", "anomalies": ["repeat_violator", "severe_undervaluation"]}'

# Step 2
curl -X POST http://localhost:7860/step \
  -d '{"task": "assign_channel", "channel": "RED"}'

# Step 3
curl -X POST http://localhost:7860/step \
  -d '{"task": "draft_scn", "notice_text": "..."}'
```

---

## Grading Details

### Task 1 — Anomaly Detection
- **Severity-weighted recall**: higher-severity anomalies contribute more to reward
- False positives penalised at 0.15 × severity weight each
- Clean cases: reward = 1.0 if no false positives

### Task 2 — Channel Assignment
- Proximity scoring: exact match → 1.0, one tier off → 0.6/0.25, two tiers → 0.1/0.25
- **Cross-consistency penalty** (−0.20): if critical anomalies flagged but GREEN/ORANGE assigned

### Task 3 — Show Cause Notice (5 components)
| Component | Weight | Requirement |
|-----------|--------|-------------|
| Manifest facts cited | 25% | ≥2 of: declared value, market value, weight, IEC age |
| Legal sections | 25% | ≥2 valid Customs Act 1962 sections (14, 46, 47, 111–114, 114A, 127) |
| Anomaly coverage | 20% | Each detected anomaly addressed with relevant keywords |
| Demand amount | 20% | Specific INR/USD figure in enforcement context |
| Length & structure | 10% | ≥150 words AND ≥3 paragraphs |

---

## Running Locally

```bash
pip install -r requirements.txt
python server.py
```

## Running the Agent

```bash
export HF_TOKEN=your_token_here
export SERVER_URL=http://localhost:7860
python inference.py
```

### Expected Output Format

```
[START] task=manifest-anomaly-detection env=india-customs-inspection model=Qwen/Qwen2.5-72B-Instruct
[STEP] step=1 action=detect_anomalies reward=0.75 done=true error=null
[END] success=true steps=1 score=0.75 rewards=0.75
```

---

## Docker

```bash
docker build -t cbic-customs-rl .
docker run -p 7860:7860 -e HF_TOKEN=your_token cbic-customs-rl
```

> **Note**: `HF_TOKEN` must be provided at runtime (as a HuggingFace Space Secret). It is **not** baked into the image.

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `API_BASE_URL` | `https://router.huggingface.co/v1` | LLM router endpoint |
| `MODEL_NAME` | `Qwen/Qwen2.5-72B-Instruct` | Model for inference |
| `HF_TOKEN` | *(empty)* | HuggingFace API token — **set as Space Secret** |
| `SERVER_URL` | `http://localhost:7860` | Environment server URL for inference.py |
| `ENV_SEED` | `42` | Random seed for case selection |
| `PORT` | `7860` | Server port |

---

## File Structure

```
├── environment/
│   ├── __init__.py
│   ├── models.py       # Pydantic models: CargoManifest, CaseMetadata, etc.
│   ├── cases.py        # 60 synthetic Bills of Entry (seed=42)
│   ├── graders.py      # AnomalyDetectionGrader, ChannelAssignmentGrader, SCNGrader
│   └── environment.py  # CustomsEnvironment class
├── server.py           # FastAPI server (port 7860)
├── inference.py        # Agent runner (OpenAI-compatible LLM)
├── openenv.yaml        # OpenEnv specification
├── Dockerfile
├── requirements.txt    # Exactly 6 packages
└── README.md
```

---

## Legal Framework

The SCN grader validates citations against the **Customs Act 1962**:
- **Section 14** — Transaction value / valuation rules
- **Section 46** — Filing of Bill of Entry
- **Section 47** — Clearance of goods
- **Section 111** — Confiscation of improperly imported goods
- **Section 112** — Penalty for mis-declaration
- **Section 113** — Confiscation of goods attempted to be exported
- **Section 114** — Penalty on exporters
- **Section 114A** — Penalty for short levy / non-payment
- **Section 127** — Settlement Commission

---

*Built for Meta OpenEnv Round 1 Hackathon | CBIC India Customs Domain*
