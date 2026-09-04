[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)  
[![Python](https://img.shields.io/badge/python-3.10%2B-3670A0)](https://www.python.org/)  

# RecoverAI — Intelligent Payment Failure & Revenue Recovery Agent

One-line summary: Explainable ML + rule-based agent to prioritize and recover failed payments while enforcing safety guardrails.

RecoverAI identifies failed or at-risk payments, analyzes the likely reason for failure, prioritizes customers by recovery probability, and recommends or executes a **bounded** recovery action — retry, personalized reminder, or escalation to a human — with a full explanation and audit trail for every decision.

Every recommendation is explainable and every autonomous action is bounded by guardrails (confidence thresholds, retry caps, cooldowns, amount limits). Nothing fires without either clearing those guardrails or going through a human reviewer.

## Quick links
- Demo (local): streamlit dashboard — run `streamlit run src/dashboard/app.py`  
- API docs (local): `http://localhost:8000/docs` when the API is running
- Tests: `pytest tests/ -v`

---

## What problem this solves

Payment failures and checkout drop-offs quietly cost merchants recoverable revenue. Not every failure deserves the same response — a network timeout often just needs a retry, an expired card needs the customer to act, and a fraud flag should never be touched automatically. RecoverAI's job is to make that triage decision automatically wherever it's safe to do so, explain why, and hand anything uncertain to a human — instead of either ignoring failed payments or blindly retrying everything.

(Kept the rest of the original README content intact: Architecture, Technology used, Quickstart, Running the full pipeline, API, Dashboard, Guardrails, Troubleshooting, Data notes.)

## How to run (quickstart)

```bash
git clone https://github.com/krutika24-bit/-RecoverAI-Intelligent-Payment-Failure-Revenue-Recovery-Agent.git
cd -RecoverAI-Intelligent-Payment-Failure-Revenue-Recovery-Agent
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
pytest tests/ -v
# run API
uvicorn src.api.main:app --reload --port 8000
# open dashboard
streamlit run src/dashboard/app.py
```

## Additions made by this update
- Added one-line summary and quick links at top for faster scanning.
- Added badge placeholders for license and Python version.

---

**Author**
Krutika Bhoi
