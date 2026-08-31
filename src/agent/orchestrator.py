"""
Agent orchestrator: the pipeline that turns one transaction into either
an executed action, a human escalation, or a blocked/no-op — with an
audit row written every single time.

Pipeline per transaction:
  1. Score with rule_based
  2. Score with ml_model (if available; else rule-based only)
  3. Reconcile the two into a combined confidence + recommended action
  4. Run through guardrails.evaluate_guardrails()
  5. APPROVED    -> call the matching action executor
     REQUIRES_HUMAN_APPROVAL -> escalate_to_human with explanation
     BLOCKED      -> log only, no action taken
  6. Write everything to the audit trail, no matter what happened
"""

import sqlite3
from typing import Any, Dict, List, Optional

import pandas as pd

from src.actions import escalate_to_human, retry_payment, send_reminder
from src.agent import guardrails
from src.audit import audit_log
from src.scoring import rule_based

ACTION_EXECUTORS = {
    "retry_payment": retry_payment.execute,
    "send_reminder": send_reminder.execute,
}


def reconcile_scores(rule_result: Dict[str, Any], ml_result: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Combines rule-based and ML scores into a single recommendation.
    If ML is unavailable, falls back to rule-based only (and flags this).
    """
    rule_conf = rule_result["recovery_probability"]
    rule_action = rule_result["recommended_action"]

    if ml_result is None:
        return {
            "combined_confidence": rule_conf,
            "rule_based_confidence": rule_conf,
            "ml_confidence": None,
            "recommended_action": rule_action,
            "scoring_mode": "rule_based_only",
            "explanation": rule_result["explanation"],
        }

    ml_conf = ml_result["recovery_probability"]
    combined_confidence = round((rule_conf + ml_conf) / 2, 4)

    return {
        "combined_confidence": combined_confidence,
        "rule_based_confidence": rule_conf,
        "ml_confidence": ml_conf,
        "recommended_action": rule_action,  # action semantics come from the explainable rule engine
        "scoring_mode": "rule_based_plus_ml",
        "explanation": rule_result["explanation"],
        "ml_top_features": ml_result.get("top_contributing_features"),
    }


def process_transaction(
    features_row: Dict[str, Any],
    conn: sqlite3.Connection,
    ml_model=None,
    config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Runs the full pipeline for a single transaction (as a features dict)."""
    txn_id = features_row.get("transaction_id")
    customer_id = features_row.get("customer_id")

    # 1 & 2: score
    rule_result = rule_based.score_transaction(features_row)
    ml_result = None
    if ml_model is not None and features_row.get("status") == "failed":
        try:
            from src.scoring.ml_model import predict as ml_predict
            ml_result = ml_predict(ml_model, features_row)
        except Exception:
            ml_result = None  # fall back gracefully to rule-based only

    # 3: reconcile
    combined = reconcile_scores(rule_result, ml_result)

    # 4: guardrails
    history = audit_log.get_customer_history(conn, customer_id) + audit_log.get_audit_trail(conn, txn_id)
    decision = guardrails.evaluate_guardrails(
        recommendation=combined,
        transaction=features_row,
        history=history,
        config=config,
    )

    action_taken = None
    action_result = None
    requires_review = False

    # 5: act on the guardrail decision
    if decision.status == guardrails.APPROVED:
        action_name = combined["recommended_action"]
        if action_name == "escalate_to_human":
            result = escalate_to_human.execute(features_row, scores=combined, guardrail_reason=decision.reason)
            action_taken, action_result = "escalate_to_human", str(result)
        elif action_name == "no_action":
            action_taken, action_result = "no_action", "No action required."
        else:
            executor = ACTION_EXECUTORS.get(action_name)
            if executor is None:
                result = escalate_to_human.execute(
                    features_row, scores=combined,
                    guardrail_reason=f"Unknown action '{action_name}', routed to human as a safe default.",
                )
                action_taken, action_result = "escalate_to_human", str(result)
            else:
                try:
                    result = executor(features_row)
                    action_taken, action_result = action_name, str(result)
                except Exception as e:
                    # Action executor failed mid-execution — record and DO NOT auto-retry
                    action_taken, action_result = action_name, f"ACTION_FAILED: {e}"

    elif decision.status == guardrails.REQUIRES_HUMAN_APPROVAL:
        result = escalate_to_human.execute(features_row, scores=combined, guardrail_reason=decision.reason)
        action_taken, action_result = "escalate_to_human", str(result)
        requires_review = True

    else:  # BLOCKED
        action_taken, action_result = "no_action", f"BLOCKED: {decision.reason}"

    # 6: audit trail — always written
    event_id = audit_log.log_decision(
        conn,
        transaction_id=txn_id,
        customer_id=customer_id,
        rule_based_score=combined["rule_based_confidence"],
        ml_score=combined["ml_confidence"],
        combined_confidence=combined["combined_confidence"],
        recommended_action=combined["recommended_action"],
        guardrail_status=decision.status,
        guardrail_reason=decision.reason,
        action_taken=action_taken,
        action_result=action_result,
        explanation_text=combined["explanation"],
        requires_human_review=requires_review,
    )

    return {
        "event_id": event_id,
        "transaction_id": txn_id,
        "decision": decision.status,
        "action_taken": action_taken,
        "combined_confidence": combined["combined_confidence"],
        "explanation": combined["explanation"],
    }


def process_batch(
    features_df: pd.DataFrame,
    conn: sqlite3.Connection,
    ml_model=None,
    config: Optional[Dict[str, Any]] = None,
) -> pd.DataFrame:
    results: List[Dict[str, Any]] = []
    for _, row in features_df.iterrows():
        results.append(process_transaction(row.to_dict(), conn, ml_model=ml_model, config=config))
    return pd.DataFrame(results)
