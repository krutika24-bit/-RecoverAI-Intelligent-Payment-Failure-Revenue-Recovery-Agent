"""
Escalate-to-human action executor.

Writes a self-contained escalation ticket (all context attached) to
data/escalations/ as JSON, so a human reviewer has everything they need
without digging through logs.
"""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

ESCALATIONS_DIR = Path("data/escalations")


def execute(
    transaction: Dict[str, Any],
    scores: Optional[Dict[str, Any]] = None,
    guardrail_reason: Optional[str] = None,
) -> Dict[str, Any]:
    try:
        ESCALATIONS_DIR.mkdir(parents=True, exist_ok=True)
        ticket_id = f"esc_{transaction.get('transaction_id')}_{int(datetime.now().timestamp())}"
        ticket = {
            "ticket_id": ticket_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "transaction": transaction,
            "scores": scores or {},
            "reason_for_escalation": guardrail_reason or "Routed to human by agent policy.",
            "status": "open",
        }
        with open(ESCALATIONS_DIR / f"{ticket_id}.json", "w") as f:
            json.dump(ticket, f, indent=2, default=str)

        return {
            "success": True,
            "action_type": "escalate_to_human",
            "timestamp": ticket["created_at"],
            "details": {"ticket_id": ticket_id, "transaction_id": transaction.get("transaction_id")},
            "error": None,
        }
    except Exception as e:
        return {
            "success": False,
            "action_type": "escalate_to_human",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "details": {"transaction_id": transaction.get("transaction_id")},
            "error": str(e),
        }
