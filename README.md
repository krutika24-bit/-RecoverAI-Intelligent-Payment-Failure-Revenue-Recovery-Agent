# RecoverAI — Intelligent Payment Failure & Revenue Recovery Agent

RecoverAI identifies failed or at-risk payments, analyzes the likely reason for
failure, prioritizes customers by recovery probability, and recommends or
executes a **bounded** recovery action — retry, personalized reminder, or
escalation to a human — with a full explanation and audit trail for every
decision.

Every recommendation is explainable and every autonomous action is bounded by
guardrails (confidence thresholds, retry caps, cooldowns, amount limits).
Nothing fires without either clearing those guardrails or going through a
human reviewer.

## What problem this solves

Payment failures and checkout drop-offs quietly cost merchants recoverable
revenue. Not every failure deserves the same response — a network timeout
often just needs a retry, an expired card needs the customer to act, and a
fraud flag should never be touched automatically. RecoverAI's job is to make
that triage decision automatically wherever it's safe to do so, explain why,
and hand anything uncertain to a human — instead of either ignoring failed
payments or blindly retrying everything.

## Who this is for / how to read this repo

- **Want to understand what it does and try it in 10 minutes?** → read
  "Quickstart" below.
- **Want the full step-by-step data → model → decision pipeline?** → read
  "Running the full pipeline from scratch".
- **Want to understand the safety design?** → read "How guardrails work"
  and `docs/ARCHITECTURE.md`.
- **Want to know what's real vs. simulated before trusting any numbers?**
  → read `docs/LIMITATIONS.md` — read this before quoting any accuracy
  figure from this project.

## Technology used

| Layer | Technology | Why |
|---|---|---|
| Language | Python 3.12 | Single language across data, ML, and API for a smaller surface area |
| Data validation | Pydantic | Strict schema enforcement on every incoming transaction |
| Data wrangling | pandas, NumPy | Feature engineering and batch processing |
| ML model | scikit-learn (GradientBoostingClassifier) | Simple, interpretable-enough tree ensemble; easy to inspect feature importances |
| Model storage | joblib | Serializes the trained model + preprocessing together as one artifact |
| Rule engine | Plain Python | Fully auditable, no framework — every branch is inspectable |
| Config | YAML (PyYAML) | Guardrail thresholds are edited without touching code |
| Audit trail | SQLite (via Python's built-in `sqlite3`) | Zero-setup, file-based, append-only, good enough for this scale |
| API | FastAPI + Uvicorn | Async, auto-generated OpenAPI docs, built-in request validation |
| Dashboard | Streamlit | Fast to build an internal ops UI without a separate frontend build step |
| Testing | pytest, FastAPI TestClient | Unit + integration + API tests, 39 total |
| Env config | python-dotenv | `.env` file for API keys / paths instead of hardcoding |

Nothing here requires a paid service, external database, or cloud account —
the entire stack runs locally.

## Architecture at a glance

```
Raw transactions (CSV)
        │
        ▼
  Validation & cleaning  ──── rejected rows ──▶ data/rejected/
        │
        ▼
  Feature engineering  (risk signals: failure recency, failure rate,
        │                retry-success history, amount ratio, CLV bucket...)
        ▼
  ┌─────────────────┐     ┌──────────────────┐
  │ Rule-based score │     │  ML model score   │
  │ (explainable)    │     │ (GradientBoosting)│
  └────────┬─────────┘     └────────┬─────────┘
           └──────────┬─────────────┘
                       ▼
              Reconcile scores
                       │
                       ▼
              ┌─────────────────┐
              │    Guardrails    │  confidence threshold, retry cap,
              │  (safety layer)  │  score-disagreement check, amount cap,
              └────────┬─────────┘  cooldown, daily action cap
        ┌──────────────┼──────────────────┐
        ▼               ▼                  ▼
   APPROVED     REQUIRES_HUMAN_APPROVAL   BLOCKED
        │               │                  │
        ▼               ▼                  ▼
  Action executor   Escalation ticket   No action taken
  (retry / reminder / escalate)              │
        │               │                  │
        └───────────────┴──────────────────┘
                       ▼
              Audit trail (SQLite, append-only)
                       │
                       ▼
         FastAPI  ──▶  Streamlit dashboard
```

See `docs/ARCHITECTURE.md` for the detailed data flow and `docs/LIMITATIONS.md`
for what is real vs. simulated in this build.

## Project structure

```
recoverai/
  data/                     synthetic data generators + processed outputs
  src/
    ingestion/               schema + validation/cleaning
    features/                feature engineering
    scoring/                 rule_based.py (explainable) + ml_model.py
    agent/                   guardrails.py + orchestrator.py
    actions/                 retry / reminder / escalate executors
    audit/                   SQLite audit trail
    api/                     FastAPI app
    dashboard/                Streamlit merchant UI
  tests/                     unit + integration tests, evaluation script
  config/guardrails.yaml     safety boundaries (edit this to tune autonomy)
  models/                    trained model artifact + eval report
  scripts/train_model.py     training entry point
```

## Prerequisites

- Python 3.10+ (built and tested on 3.12)
- pip
- No database, API keys, or external accounts needed — everything runs
  locally with simulated data and stubbed external calls.

## Quickstart (fastest path to seeing it work)

```bash
git clone <this-repo>   # or unzip the project
cd recoverai
python3 -m venv venv && source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
pytest tests/ -v                                    # 39 tests should pass
```

That confirms everything is wired correctly. From there, follow "Running the
full pipeline from scratch" below to actually generate data, train the model,
and see the agent make decisions.

## Setup

```bash
python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env              # edit RECOVERAI_API_KEY etc.
```

## Running the full pipeline from scratch

```bash
# 1. Generate synthetic sample data (replace with real exports in production)
python data/generate_sample_data.py --n 2000

# 2. Validate & clean
python -m src.ingestion.validate --in data/raw/transactions_sample.csv

# 3. Build features
python -m src.features.build_features

# 4. Generate synthetic labels (stand-in for real recovery outcomes)
python data/generate_labels.py

# 5. Train the ML risk model
python scripts/train_model.py

# 6. Run the evaluation on a FRESH unseen synthetic batch
python tests/evaluation/run_eval.py
```

## Running the API

```bash
uvicorn src.api.main:app --reload --port 8000
```

Docs at `http://localhost:8000/docs`. All endpoints require header
`X-API-Key: <value from .env>`.

Key endpoints:
- `POST /transactions/ingest` — upload a cleaned CSV, runs the full agent pipeline
- `GET /transactions/{id}/score` — latest score + plain-English explanation
- `GET /transactions/{id}/audit` — full decision history for a transaction
- `GET /reviews/pending` — items awaiting human approval
- `POST /reviews/{id}/approve` / `POST /reviews/{id}/reject`
- `GET /dashboard/summary` — aggregate stats

## Running the dashboard

With the API running separately:

```bash
streamlit run src/dashboard/app.py
```

## Running tests

```bash
pytest tests/ -v
```

39 tests cover validation, feature engineering, the rule-based scorer,
guardrail boundary conditions, orchestrator integration paths, exception
handling, and the API layer.

## How guardrails work (plain language)

RecoverAI never lets a score alone trigger a customer-facing or money-moving
action. Every recommendation must clear all of the following before it's
allowed to run on its own:

1. **Minimum confidence** — below `min_confidence_for_autonomous_action`
   (default 0.70), it goes to a human.
2. **Rule vs. ML agreement** — if the explainable rule engine and the ML
   model disagree by more than `max_score_disagreement` (default 0.35), it
   goes to a human, because that disagreement itself is a signal something
   unusual is happening.
3. **Retry caps** — a transaction that has already been retried
   `max_retry_attempts_per_transaction` times is never auto-retried again.
4. **Amount caps** — each action type has its own ceiling on transaction
   value it's allowed to touch autonomously; anything larger goes to a human.
5. **Cooldown** — the same transaction can't be acted on twice within
   `cooldown_period_hours`.
6. **Daily cap per customer** — no customer gets more than
   `max_autonomous_actions_per_customer_per_day` autonomous touches.

`escalate_to_human` and `no_action` are always allowed, because they never
move money or (in the case of escalation) always add a human into the loop.

All of these are tunable in `config/guardrails.yaml` without touching code.

## Troubleshooting

- **`ModuleNotFoundError: No module named 'src'`** — run commands from the
  project root (`recoverai/`), not from inside `src/`. Most scripts use
  `python -m src.x.y` for this reason.
- **`joblib.load` fails with `Can't get attribute 'RiskModel'`** — this
  happens if you train the model by running `src/scoring/ml_model.py`
  directly instead of through `scripts/train_model.py`. Always retrain with
  `python scripts/train_model.py`.
- **`422`/`401` from the API** — check the `X-API-Key` header matches
  `RECOVERAI_API_KEY` in your `.env` file (copy `.env.example` first).
- **Streamlit dashboard shows API errors** — make sure `uvicorn` is running
  in a separate terminal first, and that the API URL/key in the dashboard
  sidebar match your `.env`.

## Note on data

This project ships with **synthetic** transaction and label generators
(`data/generate_sample_data.py`, `data/generate_labels.py`) so the full
pipeline can be built, run, and evaluated without real payment data. See
`docs/LIMITATIONS.md` — this must not be mistaken for validated real-world
performance.

## Author 
Krutika Bhoi
