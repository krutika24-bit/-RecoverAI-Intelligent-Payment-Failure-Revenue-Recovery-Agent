from datetime import datetime, timedelta

from src.agent import guardrails


def _config():
    return {
        "min_confidence_for_autonomous_action": 0.70,
        "max_score_disagreement": 0.35,
        "max_retry_attempts_per_transaction": 2,
        "max_autonomous_actions_per_customer_per_day": 3,
        "cooldown_period_hours": 6,
        "always_allowed_actions": ["escalate_to_human", "no_action"],
        "action_rules": {
            "retry_payment": {"max_amount_for_autonomous_execution": 5000, "requires_min_confidence": 0.75},
            "send_reminder": {"max_amount_for_autonomous_execution": 50000, "requires_min_confidence": 0.55},
            "escalate_to_human": {"max_amount_for_autonomous_execution": None, "requires_min_confidence": 0.0},
        },
    }


def _txn(**overrides):
    row = {"transaction_id": "t1", "customer_id": "c1", "amount": 100, "retry_count": 0}
    row.update(overrides)
    return row


def _rec(**overrides):
    row = {
        "recommended_action": "retry_payment",
        "combined_confidence": 0.9,
        "rule_based_confidence": 0.9,
        "ml_confidence": 0.9,
    }
    row.update(overrides)
    return row


def test_always_allowed_action_approved_regardless_of_confidence():
    decision = guardrails.evaluate_guardrails(
        _rec(recommended_action="escalate_to_human", combined_confidence=0.0),
        _txn(), config=_config(),
    )
    assert decision.status == guardrails.APPROVED


def test_low_confidence_requires_human_approval():
    decision = guardrails.evaluate_guardrails(
        _rec(combined_confidence=0.5, rule_based_confidence=0.5, ml_confidence=0.5),
        _txn(), config=_config(),
    )
    assert decision.status == guardrails.REQUIRES_HUMAN_APPROVAL


def test_score_disagreement_forces_human_review():
    decision = guardrails.evaluate_guardrails(
        _rec(combined_confidence=0.8, rule_based_confidence=0.95, ml_confidence=0.4),
        _txn(), config=_config(),
    )
    assert decision.status == guardrails.REQUIRES_HUMAN_APPROVAL
    assert "disagree" in decision.reason


def test_max_retries_blocks_autonomous_retry():
    decision = guardrails.evaluate_guardrails(
        _rec(recommended_action="retry_payment"),
        _txn(retry_count=2), config=_config(),
    )
    assert decision.status == guardrails.BLOCKED


def test_amount_above_cap_requires_human_approval():
    decision = guardrails.evaluate_guardrails(
        _rec(recommended_action="retry_payment"),
        _txn(amount=10000), config=_config(),
    )
    assert decision.status == guardrails.REQUIRES_HUMAN_APPROVAL


def test_cooldown_blocks_repeat_action_within_window():
    now = datetime(2026, 1, 1, 12, 0, 0)
    history = [{
        "transaction_id": "t1", "customer_id": "c1",
        "action_taken": "retry_payment", "timestamp": (now - timedelta(hours=1)).isoformat(),
    }]
    decision = guardrails.evaluate_guardrails(
        _rec(), _txn(), history=history, config=_config(), now=now,
    )
    assert decision.status == guardrails.BLOCKED


def test_daily_action_cap_requires_human_approval():
    now = datetime(2026, 1, 1, 12, 0, 0)
    history = [
        {"transaction_id": f"other_{i}", "customer_id": "c1", "action_taken": "send_reminder",
         "timestamp": now.isoformat()}
        for i in range(3)
    ]
    decision = guardrails.evaluate_guardrails(
        _rec(), _txn(), history=history, config=_config(), now=now,
    )
    assert decision.status == guardrails.REQUIRES_HUMAN_APPROVAL


def test_clean_approval_when_all_checks_pass():
    decision = guardrails.evaluate_guardrails(
        _rec(), _txn(), config=_config(),
    )
    assert decision.status == guardrails.APPROVED
