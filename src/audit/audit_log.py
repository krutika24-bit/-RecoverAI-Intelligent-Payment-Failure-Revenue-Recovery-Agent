"""
Append-only audit trail for every decision RecoverAI's agent makes.

Every transaction processed by the orchestrator results in exactly one
row here — regardless of whether an action was taken, blocked, or
escalated. Rows are never deleted; the only permitted update is marking
a pending review as reviewed.
"""

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

DEFAULT_DB_PATH = "src/audit/audit.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS audit_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    transaction_id TEXT NOT NULL,
    customer_id TEXT,
    timestamp TEXT NOT NULL,
    rule_based_score REAL,
    ml_score REAL,
    combined_confidence REAL,
    recommended_action TEXT,
    guardrail_status TEXT,
    guardrail_reason TEXT,
    action_taken TEXT,
    action_result TEXT,
    explanation_text TEXT,
    requires_human_review INTEGER DEFAULT 0,
    reviewed_by TEXT,
    reviewed_at TEXT
);
"""


def get_connection(db_path: str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute(SCHEMA)
    conn.commit()
    return conn


def log_decision(
    conn: sqlite3.Connection,
    transaction_id: str,
    customer_id: str,
    rule_based_score: float,
    ml_score: Optional[float],
    combined_confidence: float,
    recommended_action: str,
    guardrail_status: str,
    guardrail_reason: str,
    action_taken: Optional[str],
    action_result: Optional[str],
    explanation_text: str,
    requires_human_review: bool = False,
) -> int:
    cur = conn.execute(
        """
        INSERT INTO audit_events (
            transaction_id, customer_id, timestamp, rule_based_score, ml_score,
            combined_confidence, recommended_action, guardrail_status, guardrail_reason,
            action_taken, action_result, explanation_text, requires_human_review
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            transaction_id, customer_id, datetime.now(timezone.utc).isoformat(),
            rule_based_score, ml_score, combined_confidence, recommended_action,
            guardrail_status, guardrail_reason, action_taken, action_result,
            explanation_text, int(requires_human_review),
        ),
    )
    conn.commit()
    return cur.lastrowid


def get_audit_trail(conn: sqlite3.Connection, transaction_id: str) -> List[Dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM audit_events WHERE transaction_id = ? ORDER BY timestamp ASC",
        (transaction_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def get_pending_reviews(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM audit_events WHERE requires_human_review = 1 AND reviewed_at IS NULL "
        "ORDER BY timestamp ASC"
    ).fetchall()
    return [dict(r) for r in rows]


def mark_reviewed(conn: sqlite3.Connection, event_id: int, reviewed_by: str) -> None:
    conn.execute(
        "UPDATE audit_events SET reviewed_by = ?, reviewed_at = ? WHERE event_id = ?",
        (reviewed_by, datetime.now(timezone.utc).isoformat(), event_id),
    )
    conn.commit()


def get_customer_history(conn: sqlite3.Connection, customer_id: str) -> List[Dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM audit_events WHERE customer_id = ? ORDER BY timestamp ASC",
        (customer_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def summary_stats(conn: sqlite3.Connection) -> Dict[str, Any]:
    total = conn.execute("SELECT COUNT(*) as c FROM audit_events").fetchone()["c"]
    by_action = conn.execute(
        "SELECT action_taken, COUNT(*) as c FROM audit_events GROUP BY action_taken"
    ).fetchall()
    pending = conn.execute(
        "SELECT COUNT(*) as c FROM audit_events WHERE requires_human_review = 1 AND reviewed_at IS NULL"
    ).fetchone()["c"]
    return {
        "total_events": total,
        "by_action_taken": {r["action_taken"] or "none": r["c"] for r in by_action},
        "pending_reviews": pending,
    }
