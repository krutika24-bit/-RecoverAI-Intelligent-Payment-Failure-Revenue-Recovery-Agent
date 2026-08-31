"""
Guardrails: the safety layer standing between a scoring recommendation
and an actual executed action.

Nothing in RecoverAI calls an action executor without first passing
through evaluate_guardrails() and getting APPROVED back.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

APPROVED = "APPROVED"
REQUIRES_HUMAN_APPROVAL = "REQUIRES_HUMAN_APPROVAL"
BLOCKED = "BLOCKED"


@dataclass
class GuardrailDecision:
    status: str  # APPROVED | REQUIRES_HUMAN_APPROVAL | BLOCKED
    reason: str
    checked_rules: List[str] = field(default_factory=list)


def load_guardrails_config(path: str = "config/guardrails.yaml") -> Dict[str, Any]:
    with open(path) as f:
        return yaml.safe_load(f)


def evaluate_guardrails(
    recommendation: Dict[str, Any],
    transaction: Dict[str, Any],
    history: Optional[List[Dict[str, Any]]] = None,
    config: Optional[Dict[str, Any]] = None,
    now: Optional[datetime] = None,
) -> GuardrailDecision:
    """
    Args:
        recommendation: dict with combined_confidence, recommended_action,
            rule_based_confidence, ml_confidence (0-1 each)
        transaction: dict with amount, transaction_id, customer_id, retry_count
        history: list of prior audit events for this transaction/customer
            (each dict should have: transaction_id, customer_id, action_taken,
            timestamp)
        config: pre-loaded guardrails config (loaded from yaml if omitted)
        now: current time override, for deterministic testing

    Returns:
        GuardrailDecision
    """
    config = config or load_guardrails_config()
    history = history or []
    now = now or datetime.now(timezone.utc)
    checked = []

    action = recommendation.get("recommended_action")
    combined_conf = float(recommendation.get("combined_confidence", 0.0))
    rule_conf = recommendation.get("rule_based_confidence")
    ml_conf = recommendation.get("ml_confidence")

    checked.append("always_allowed_actions")
    if action in config.get("always_allowed_actions", []):
        return GuardrailDecision(APPROVED, f"Action '{action}' is always permitted.", checked)

    # 1. Score disagreement check
    checked.append("score_disagreement")
    if rule_conf is not None and ml_conf is not None:
        disagreement = abs(float(rule_conf) - float(ml_conf))
        if disagreement > config.get("max_score_disagreement", 0.35):
            return GuardrailDecision(
                REQUIRES_HUMAN_APPROVAL,
                f"Rule-based ({rule_conf}) and ML ({ml_conf}) scores disagree by {disagreement:.2f}, "
                f"exceeding the max_score_disagreement threshold.",
                checked,
            )

    # 2. Minimum confidence check
    checked.append("min_confidence")
    min_conf = config.get("min_confidence_for_autonomous_action", 0.7)
    if combined_conf < min_conf:
        return GuardrailDecision(
            REQUIRES_HUMAN_APPROVAL,
            f"Combined confidence {combined_conf:.2f} is below the autonomous action "
            f"threshold of {min_conf:.2f}.",
            checked,
        )

    # 3. Retry count cap
    checked.append("max_retry_attempts")
    if action == "retry_payment":
        retry_count = int(transaction.get("retry_count", 0))
        max_retries = config.get("max_retry_attempts_per_transaction", 2)
        if retry_count >= max_retries:
            return GuardrailDecision(
                BLOCKED,
                f"Transaction has already been retried {retry_count} time(s), at or above "
                f"the max of {max_retries}. Automated retries are blocked; route to human.",
                checked,
            )

    # 4. Per-action rules (amount cap + per-action min confidence)
    checked.append("per_action_rules")
    action_rules = config.get("action_rules", {}).get(action, {})
    required_conf = action_rules.get("requires_min_confidence")
    if required_conf is not None and combined_conf < required_conf:
        return GuardrailDecision(
            REQUIRES_HUMAN_APPROVAL,
            f"Action '{action}' requires confidence >= {required_conf}, got {combined_conf:.2f}.",
            checked,
        )

    max_amount = action_rules.get("max_amount_for_autonomous_execution")
    amount = float(transaction.get("amount", 0))
    if max_amount is not None and amount > max_amount:
        return GuardrailDecision(
            REQUIRES_HUMAN_APPROVAL,
            f"Transaction amount {amount} exceeds the autonomous execution cap of "
            f"{max_amount} for action '{action}'.",
            checked,
        )

    # 5. Cooldown period on this transaction
    checked.append("cooldown_period")
    cooldown_hours = config.get("cooldown_period_hours", 6)
    txn_id = transaction.get("transaction_id")
    same_txn_events = [h for h in history if h.get("transaction_id") == txn_id and h.get("action_taken")]
    if same_txn_events:
        last_event_time = max(
            datetime.fromisoformat(h["timestamp"]) if isinstance(h["timestamp"], str) else h["timestamp"]
            for h in same_txn_events
        )
        if now - last_event_time < timedelta(hours=cooldown_hours):
            return GuardrailDecision(
                BLOCKED,
                f"An action was already taken on this transaction within the last "
                f"{cooldown_hours}h cooldown window.",
                checked,
            )

    # 6. Per-customer daily action cap
    checked.append("daily_action_cap")
    customer_id = transaction.get("customer_id")
    max_daily = config.get("max_autonomous_actions_per_customer_per_day", 3)
    today_events = [
        h for h in history
        if h.get("customer_id") == customer_id
        and h.get("action_taken")
        and _is_same_day(h.get("timestamp"), now)
    ]
    if len(today_events) >= max_daily:
        return GuardrailDecision(
            REQUIRES_HUMAN_APPROVAL,
            f"Customer has already had {len(today_events)} autonomous action(s) today, "
            f"at the daily cap of {max_daily}.",
            checked,
        )

    return GuardrailDecision(APPROVED, "All guardrail checks passed.", checked)


def _is_same_day(timestamp, now: datetime) -> bool:
    if timestamp is None:
        return False
    ts = datetime.fromisoformat(timestamp) if isinstance(timestamp, str) else timestamp
    return ts.date() == now.date()
