"""
Send-reminder action executor.

TODO (production): wire this into a real email/SMS/push provider. For
now it generates the personalized message and simulates "sending" it.
"""

from datetime import datetime, timezone
from typing import Any, Dict

TEMPLATES = {
    "card_expired": (
        "Hi, we noticed your recent payment of {amount} {currency} didn't go through "
        "because your card on file has expired. Please update your payment method to "
        "avoid any interruption."
    ),
    "insufficient_funds": (
        "Hi, your payment of {amount} {currency} couldn't be completed due to insufficient "
        "balance. Please retry once funds are available, or update your payment method."
    ),
    "bank_decline": (
        "Hi, your bank declined a recent payment of {amount} {currency}. This sometimes "
        "happens due to bank-side limits — please check with your bank or try another "
        "payment method."
    ),
    "default": (
        "Hi, we noticed your recent payment of {amount} {currency} didn't go through. "
        "Please tap here to complete your payment or update your details."
    ),
}


def generate_message(transaction: Dict[str, Any]) -> str:
    failure_code = transaction.get("failure_code", "none")
    template = TEMPLATES.get(failure_code, TEMPLATES["default"])
    return template.format(
        amount=transaction.get("amount"),
        currency=transaction.get("currency", ""),
    )


def execute(transaction: Dict[str, Any]) -> Dict[str, Any]:
    try:
        message = generate_message(transaction)
        return {
            "success": True,
            "action_type": "send_reminder",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "details": {
                "transaction_id": transaction.get("transaction_id"),
                "customer_id": transaction.get("customer_id"),
                "message": message,
                "channel": "email",  # would be configurable in production
                "simulated": True,
            },
            "error": None,
        }
    except Exception as e:
        return {
            "success": False,
            "action_type": "send_reminder",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "details": {"transaction_id": transaction.get("transaction_id")},
            "error": str(e),
        }
