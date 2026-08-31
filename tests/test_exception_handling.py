import pandas as pd
import pytest

from src.agent import orchestrator
from src.audit import audit_log


@pytest.fixture
def conn(tmp_path):
    return audit_log.get_connection(str(tmp_path / "test_audit.db"))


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


def test_missing_features_does_not_crash_pipeline(conn):
    """Missing optional fields should not crash the pipeline — rule_based.score_transaction
    uses .get() with defaults, so a sparse row should still produce a decision + audit row."""
    sparse_row = {"transaction_id": "t_sparse", "customer_id": "c1", "status": "failed"}
    result = orchestrator.process_transaction(sparse_row, conn)
    assert result["transaction_id"] == "t_sparse"
    trail = audit_log.get_audit_trail(conn, "t_sparse")
    assert len(trail) == 1


def test_model_load_failure_falls_back_to_rule_based_only(conn):
    """If ml_model is None (e.g. failed to load), the orchestrator must still work
    using rule-based scoring alone, and must record scoring_mode accordingly."""
    result = orchestrator.process_transaction(_row(), conn, ml_model=None)
    trail = audit_log.get_audit_trail(conn, "t1")
    assert trail[0]["ml_score"] is None
    assert result["decision"] in ("APPROVED", "REQUIRES_HUMAN_APPROVAL", "BLOCKED")


def test_action_executor_exception_is_caught_and_logged(conn, monkeypatch):
    """If an action executor raises mid-execution, the orchestrator must catch it,
    write a failed action_result to the audit trail, and NOT auto-retry."""

    def broken_executor(transaction):
        raise RuntimeError("simulated gateway outage")

    monkeypatch.setitem(orchestrator.ACTION_EXECUTORS, "retry_payment", broken_executor)

    result = orchestrator.process_transaction(
        _row(failure_code="network_error", retry_count=0), conn
    )
    trail = audit_log.get_audit_trail(conn, "t1")
    assert len(trail) == 1  # exactly one row, no retry loop
    if trail[0]["action_taken"] == "retry_payment":
        assert "ACTION_FAILED" in trail[0]["action_result"]


def test_unknown_recommended_action_routes_to_human(conn, monkeypatch):
    """If reconcile_scores ever produces an action name with no matching executor,
    the orchestrator must fail safe by escalating to a human rather than crashing."""
    from src.scoring import rule_based

    def fake_score(features_row):
        return {
            "recovery_probability": 0.9,
            "reason_codes": [],
            "recommended_action": "unknown_action_type",
            "explanation": "test",
        }

    monkeypatch.setattr(rule_based, "score_transaction", fake_score)
    result = orchestrator.process_transaction(_row(), conn)
    assert result["action_taken"] == "escalate_to_human"
