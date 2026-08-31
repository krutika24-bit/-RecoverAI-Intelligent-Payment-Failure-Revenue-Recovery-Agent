"""
Rule-based, fully explainable risk & recovery-action scorer.

This is the transparent baseline that runs alongside the ML model. Every
output includes plain-English reasoning — nothing here is a black box.
"""

from typing import Any, Dict

ACTIONS = ("retry_payment", "send_reminder", "escalate_to_human", "no_action")

# Historically-informed base recovery probability by failure code.
# (In production these would be estimated from real recovery outcomes —
# here they're reasonable priors for a baseline rule engine.)
BASE_RECOVERY_PROB = {
    "network_error": 0.80,
    "bank_decline": 0.55,
    "insufficient_funds": 0.35,
    "card_expired": 0.20,
    "fraud_suspected": 0.05,
    "none": 0.0,
}

REASON_TEXT = {
    "high_transient_failure": "Failure code suggests a transient/technical issue that often resolves on retry.",
    "expired_card": "Card has expired — a blind retry will not succeed; the customer needs to update payment details.",
    "fraud_flagged": "Transaction was flagged as suspected fraud — this must always go to a human, never an automated action.",
    "high_recent_failure_rate": "This customer has failed a high proportion of attempts recently, lowering confidence in any single automated action.",
    "max_retries_reached": "Retry count is already at or above the safe automated retry limit.",
    "low_value_no_action": "Transaction status is not 'failed' or amount/risk profile doesn't warrant action.",
    "high_value_review": "Transaction value is high relative to this customer's norm — routed for review rather than fully automated action.",
}


def score_transaction(features_row: Dict[str, Any]) -> Dict[str, Any]:
    """
    Args:
        features_row: dict with at least failure_code, retry_count,
            failure_rate_30d, amount_vs_customer_avg, is_high_risk_failure_code,
            status.

    Returns:
        {
          "recovery_probability": float,
          "reason_codes": [str, ...],
          "recommended_action": str,
          "explanation": str,
        }
    """
    status = features_row.get("status")
    failure_code = features_row.get("failure_code", "none")
    retry_count = int(features_row.get("retry_count", 0))
    failure_rate_30d = float(features_row.get("failure_rate_30d", 0.0))
    amount_ratio = float(features_row.get("amount_vs_customer_avg", 1.0))
    is_high_risk_code = bool(features_row.get("is_high_risk_failure_code", 0))

    reason_codes = []

    if status != "failed":
        return {
            "recovery_probability": 0.0,
            "reason_codes": ["low_value_no_action"],
            "recommended_action": "no_action",
            "explanation": REASON_TEXT["low_value_no_action"],
        }

    base_prob = BASE_RECOVERY_PROB.get(failure_code, 0.3)

    # Fraud is an always-escalate case regardless of everything else
    if failure_code == "fraud_suspected":
        reason_codes.append("fraud_flagged")
        return {
            "recovery_probability": round(base_prob, 3),
            "reason_codes": reason_codes,
            "recommended_action": "escalate_to_human",
            "explanation": REASON_TEXT["fraud_flagged"],
        }

    prob = base_prob

    # High recent failure rate lowers confidence and pushes toward review
    if failure_rate_30d > 0.5:
        reason_codes.append("high_recent_failure_rate")
        prob *= 0.6

    # Large amount relative to customer's norm -> flag for review
    if amount_ratio > 2.5:
        reason_codes.append("high_value_review")
        prob *= 0.8

    # Cap retries
    if retry_count >= 2:
        reason_codes.append("max_retries_reached")
        action = "escalate_to_human"
        explanation = " ".join(REASON_TEXT[r] for r in reason_codes) or REASON_TEXT["max_retries_reached"]
        return {
            "recovery_probability": round(prob, 3),
            "reason_codes": reason_codes,
            "recommended_action": action,
            "explanation": explanation,
        }

    # Decide action based on failure code semantics
    if failure_code == "card_expired":
        reason_codes.append("expired_card")
        action = "send_reminder"
    elif is_high_risk_code:
        action = "escalate_to_human"
    elif failure_code in ("network_error", "bank_decline"):
        reason_codes.append("high_transient_failure")
        action = "retry_payment"
    else:  # insufficient_funds and anything else
        action = "send_reminder"

    if "high_recent_failure_rate" in reason_codes or "high_value_review" in reason_codes:
        # Don't fully automate when confidence has been discounted
        if action == "retry_payment":
            action = "escalate_to_human"

    explanation = " ".join(REASON_TEXT[r] for r in reason_codes) if reason_codes else (
        f"Failure code '{failure_code}' has a moderate historical recovery rate; "
        f"proceeding with {action.replace('_', ' ')}."
    )

    return {
        "recovery_probability": round(max(0.0, min(1.0, prob)), 3),
        "reason_codes": reason_codes,
        "recommended_action": action,
        "explanation": explanation,
    }
