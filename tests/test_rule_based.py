from src.scoring.rule_based import score_transaction


def _base(**overrides):
    row = {
        "status": "failed",
        "failure_code": "network_error",
        "retry_count": 0,
        "failure_rate_30d": 0.1,
        "amount_vs_customer_avg": 1.0,
        "is_high_risk_failure_code": 0,
    }
    row.update(overrides)
    return row


def test_non_failed_status_returns_no_action():
    result = score_transaction(_base(status="success"))
    assert result["recommended_action"] == "no_action"
    assert result["recovery_probability"] == 0.0


def test_fraud_always_escalates():
    result = score_transaction(_base(failure_code="fraud_suspected", is_high_risk_failure_code=1))
    assert result["recommended_action"] == "escalate_to_human"
    assert "fraud_flagged" in result["reason_codes"]


def test_network_error_low_retry_recommends_retry():
    result = score_transaction(_base(failure_code="network_error", retry_count=0))
    assert result["recommended_action"] == "retry_payment"
    assert result["recovery_probability"] > 0.5


def test_card_expired_recommends_reminder():
    result = score_transaction(_base(failure_code="card_expired"))
    assert result["recommended_action"] == "send_reminder"
    assert "expired_card" in result["reason_codes"]


def test_max_retries_forces_escalation():
    result = score_transaction(_base(failure_code="network_error", retry_count=2))
    assert result["recommended_action"] == "escalate_to_human"
    assert "max_retries_reached" in result["reason_codes"]


def test_high_failure_rate_lowers_confidence_and_avoids_autonomous_retry():
    result = score_transaction(
        _base(failure_code="network_error", failure_rate_30d=0.8)
    )
    assert result["recommended_action"] != "retry_payment"
    assert "high_recent_failure_rate" in result["reason_codes"]


def test_explanation_always_present():
    result = score_transaction(_base())
    assert isinstance(result["explanation"], str) and len(result["explanation"]) > 0
