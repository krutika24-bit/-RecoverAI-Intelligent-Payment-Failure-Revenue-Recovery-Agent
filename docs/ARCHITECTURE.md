# RecoverAI — Architecture

## Data flow

1. **Ingestion & validation** (`src/ingestion/`)
   Raw transaction CSVs are validated against a strict `Transaction`
   pydantic schema. Malformed rows (bad dates, missing required fields,
   unknown payment methods) are quarantined to `data/rejected/` with a
   reason code rather than silently dropped or silently accepted.
   Duplicate `transaction_id`s are deduplicated, keeping the most recent
   attempt.

2. **Feature engineering** (`src/features/build_features.py`)
   Cleaned transactions are turned into risk-relevant features: recency
   and rate of recent failures per customer, historical retry-success
   rate by failure code, transaction amount relative to the customer's
   own norm, a coarse customer-lifetime-value bucket, and timing
   features. Every feature has a documented rationale in the module
   docstring.

3. **Scoring — two independent signals**
   - `src/scoring/rule_based.py`: a fully transparent, hand-written rule
     engine. Every output includes the specific reason codes and a
     plain-English explanation. This is the system of record for *which
     action* is recommended, because its logic is auditable.
   - `src/scoring/ml_model.py`: a GradientBoostingClassifier trained on
     (currently synthetic) labeled outcomes, providing a second,
     independent confidence estimate and its own top contributing
     features.

4. **Reconciliation** (`src/agent/orchestrator.py::reconcile_scores`)
   The two scores are averaged into a combined confidence. The
   *action* recommendation comes from the rule engine (for
   auditability); the ML score is used primarily as a confidence
   check and disagreement signal, not to silently override the
   explainable logic.

5. **Guardrails** (`src/agent/guardrails.py`)
   This is where "bounded action" is enforced. See the README's
   "How guardrails work" section for the six checks applied. The
   guardrail function returns one of three verdicts:
   - `APPROVED` — safe to execute autonomously
   - `REQUIRES_HUMAN_APPROVAL` — an escalation ticket is created and a
     human must approve before the underlying action executes
   - `BLOCKED` — no action is taken at all (e.g. retry cap already hit)

6. **Action executors** (`src/actions/`)
   Three executors: `retry_payment` (stubbed gateway call),
   `send_reminder` (personalized message generation), and
   `escalate_to_human` (writes a self-contained JSON ticket with all
   context attached, to `data/escalations/`). All three catch their own
   exceptions and return a structured result rather than raising.

7. **Audit trail** (`src/audit/audit_log.py`)
   Every transaction processed — regardless of outcome — gets exactly
   one row in an append-only SQLite table: both scores, the combined
   confidence, the guardrail verdict and reason, the action taken (if
   any), its result, and the human-readable explanation. Rows are never
   deleted; the only permitted mutation is marking a pending review as
   reviewed.

8. **API & dashboard** (`src/api/`, `src/dashboard/`)
   FastAPI exposes ingestion, scoring lookup, audit trail lookup, and
   the human-review queue (approve/reject). The Streamlit dashboard is a
   thin client over these endpoints for a merchant ops team.

## Where a human fits into the loop

A human is never bypassed for anything that doesn't clear every guardrail.
Concretely:

- **Always escalated**: fraud-suspected transactions, regardless of any
  score.
- **Escalated on low confidence**: anything below the configured
  confidence floor.
- **Escalated on disagreement**: cases where the rule engine and the ML
  model give meaningfully different answers — this is treated as a
  signal of genuine uncertainty, not averaged away.
- **Escalated on scale**: transactions above the per-action amount cap,
  or customers who've already had several autonomous touches that day.

When a human reviews a pending item via `POST /reviews/{id}/approve`, the
originally recommended action is then executed and the review is logged
with who approved it and when.

## Reconciling two disagreeing models

Rather than picking a "winner" between the rule engine and the ML model,
RecoverAI treats disagreement itself as information: if they land far
apart, that in itself routes the case to a human rather than trying to
algorithmically resolve which one is "right." This is a deliberate
design choice to avoid an ML model silently overriding an interpretable,
audited rule engine's action logic.
