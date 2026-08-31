"""
Retry-payment action executor.

TODO (production): replace the simulated gateway call with a real call to
the payment gateway's retry/charge API (e.g. Razorpay's payment retry or
recurring charge endpoint), including idempotency keys and proper error
mapping.
"""

import random
from datetime import datetime, timezone
from typing import Any, Dict


def execute(transaction: Dict[str, Any]) -> Dict[str, Any]:
    """
    Simulates retrying a failed payment via the gateway.

    Returns an ActionResult-shaped dict:
        { success, action_type, timestamp, details, error }
    """
    try:
        failure_code = transaction.get("failure_code", "none")
        # Simulated success likelihood depends loosely on failure_code, purely
        # for demo realism — a real integration would call the actual gateway.
        success_odds = {
            "network_error": 0.75,
            "bank_decline": 0.4,
            "insufficient_funds": 0.25,
        }.get(failure_code, 0.3)

        succeeded = random.random() < success_odds

        return {
            "success": True,  # the ACTION EXECUTION succeeded (we successfully attempted it)
            "action_type": "retry_payment",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "details": {
                "transaction_id": transaction.get("transaction_id"),
                "gateway_retry_result": "payment_succeeded" if succeeded else "payment_failed_again",
                "simulated": True,
            },
            "error": None,
        }
    except Exception as e:  # never raise out of an action executor
        return {
            "success": False,
            "action_type": "retry_payment",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "details": {"transaction_id": transaction.get("transaction_id")},
            "error": str(e),
        }
