import pandas as pd
import pytest

from src.agent import orchestrator
from src.audit import audit_log


@pytest.fixture
def conn(tmp_path):
    db_path = tmp_path / "test_audit.db"
    return audit_log.get_connection(str(db_path))


def _row(**overrides):
    row = {
        "transaction_id": "t1", "customer_id": "c1", "amount": 100.0, "currency": "INR",
        "payment_method": "card", "status": "failed", "failure_code": "network_error",
        "retry_count": 0, "customer_tenure_days": 30, "previous_successful_payments": 5,
        "is_subscription": False, "hour_of_day": 10, "day_of_week": 2,
        "amount_vs_customer_avg": 1.0, "days_since_last_failure": 9999,
        "failure_rate_30d": 0.1, "retry_success_rate_by_code": 0.6,
        "is_high_risk_failure_code": 0, "clv_bucket": "medium",
    }
    row.update(overrides)
    return row


def test_approved_retry_writes_audit_row(conn):
    result = orchestrator.process_transaction(_row(), conn)
    assert result["decision"] in (
        "APPROVED", "REQUIRES_HUMAN_APPROVAL"
    )  # rule-based-only mode can go either way depending on confidence
    trail = audit_log.get_audit_trail(conn, "t1")
    assert len(trail) == 1


def test_low_confidence_escalates(conn):
    result = orchestrator.process_transaction(
        _row(failure_code="insufficient_funds", failure_rate_30d=0.9), conn
    )
    trail = audit_log.get_audit_trail(conn, "t1")
    assert len(trail) == 1
    assert result["action_taken"] in ("escalate_to_human",)


def test_max_retries_escalates_via_rule_engine_and_logs_once(conn):
    """rule_based already forces escalate_to_human once retry_count hits the cap,
    and escalate_to_human is an always-allowed guardrail action — so this resolves
    as APPROVED (of the escalation), not BLOCKED. Guardrails' own independent
    retry-cap check is covered directly in test_guardrails.py as defense in depth."""
    result = orchestrator.process_transaction(
        _row(failure_code="network_error", retry_count=2), conn
    )
    assert result["action_taken"] == "escalate_to_human"
    trail = audit_log.get_audit_trail(conn, "t1")
    assert len(trail) == 1


def test_fraud_always_escalates_end_to_end(conn):
    result = orchestrator.process_transaction(
        _row(failure_code="fraud_suspected", is_high_risk_failure_code=1), conn
    )
    assert result["action_taken"] == "escalate_to_human"


def test_batch_processing_writes_one_row_per_transaction(conn):
    df = pd.DataFrame([_row(transaction_id="t1"), _row(transaction_id="t2", customer_id="c2")])
    results = orchestrator.process_batch(df, conn)
    assert len(results) == 2
    assert len(audit_log.get_audit_trail(conn, "t1")) == 1
    assert len(audit_log.get_audit_trail(conn, "t2")) == 1
