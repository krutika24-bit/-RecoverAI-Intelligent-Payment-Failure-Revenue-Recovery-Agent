"""
RecoverAI FastAPI application.

Run from project root:
    uvicorn src.api.main:app --reload --port 8000

Auth: every endpoint requires header  X-API-Key: <RECOVERAI_API_KEY>
"""

import os
from pathlib import Path
from typing import List, Optional

import pandas as pd
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, UploadFile, File
from pydantic import BaseModel

from src.agent import orchestrator
from src.audit import audit_log
from src.features.build_features import build_features
from src.scoring.ml_model import load_model

load_dotenv()

API_KEY = os.getenv("RECOVERAI_API_KEY", "change-me-local-dev-key")
AUDIT_DB_PATH = os.getenv("AUDIT_DB_PATH", "src/audit/audit.db")
MODEL_PATH = os.getenv("MODEL_PATH", "models/risk_model.joblib")

app = FastAPI(
    title="RecoverAI",
    description="Intelligent Payment Failure & Revenue Recovery Agent — "
                 "explainable risk scoring with bounded, auditable recovery actions.",
    version="0.1.0",
)

_model = None


def get_model():
    global _model
    if _model is None and Path(MODEL_PATH).exists():
        _model = load_model(MODEL_PATH)
    return _model


def get_conn():
    return audit_log.get_connection(AUDIT_DB_PATH)


def verify_api_key(x_api_key: Optional[str] = Header(default=None)):
    if x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key header.")
    return True


class IngestResponse(BaseModel):
    rows_processed: int
    decisions: dict
    actions: dict


class ReviewActionRequest(BaseModel):
    reviewed_by: str
    notes: Optional[str] = None


@app.post("/transactions/ingest", response_model=IngestResponse, dependencies=[Depends(verify_api_key)])
async def ingest_transactions(file: UploadFile = File(...)):
    """
    Upload a CSV of already-cleaned transactions (schema matching
    data/processed/transactions_clean.csv). Builds features and runs
    the full agent pipeline, writing every decision to the audit trail.
    """
    tmp_path = Path("data/raw/_uploaded.csv")
    tmp_path.parent.mkdir(parents=True, exist_ok=True)
    content = await file.read()
    tmp_path.write_bytes(content)

    df = pd.read_csv(tmp_path)
    features = build_features(df)

    conn = get_conn()
    model = get_model()
    results = orchestrator.process_batch(features, conn, ml_model=model)

    return IngestResponse(
        rows_processed=len(results),
        decisions=results["decision"].value_counts().to_dict(),
        actions=results["action_taken"].value_counts().to_dict(),
    )


@app.get("/transactions/{transaction_id}/audit", dependencies=[Depends(verify_api_key)])
def get_transaction_audit(transaction_id: str):
    conn = get_conn()
    trail = audit_log.get_audit_trail(conn, transaction_id)
    if not trail:
        raise HTTPException(status_code=404, detail="No audit trail found for this transaction_id.")
    return {"transaction_id": transaction_id, "events": trail}


@app.get("/transactions/{transaction_id}/score", dependencies=[Depends(verify_api_key)])
def get_transaction_score(transaction_id: str):
    conn = get_conn()
    trail = audit_log.get_audit_trail(conn, transaction_id)
    if not trail:
        raise HTTPException(status_code=404, detail="No score found for this transaction_id.")
    latest = trail[-1]
    return {
        "transaction_id": transaction_id,
        "combined_confidence": latest["combined_confidence"],
        "recommended_action": latest["recommended_action"],
        "explanation": latest["explanation_text"],
        "guardrail_status": latest["guardrail_status"],
    }


@app.get("/reviews/pending", dependencies=[Depends(verify_api_key)])
def list_pending_reviews():
    conn = get_conn()
    return {"pending": audit_log.get_pending_reviews(conn)}


@app.post("/reviews/{event_id}/approve", dependencies=[Depends(verify_api_key)])
def approve_review(event_id: int, body: ReviewActionRequest):
    conn = get_conn()
    row = conn.execute("SELECT * FROM audit_events WHERE event_id = ?", (event_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Review event not found.")

    audit_log.mark_reviewed(conn, event_id, reviewed_by=body.reviewed_by)

    # Re-run the originally recommended action now that a human has approved it
    action_name = row["recommended_action"]
    executed = None
    if action_name in orchestrator.ACTION_EXECUTORS:
        txn = {
            "transaction_id": row["transaction_id"],
            "customer_id": row["customer_id"],
            "amount": 0,  # limited context available from audit row alone in this simplified endpoint
            "failure_code": "none",
        }
        executed = str(orchestrator.ACTION_EXECUTORS[action_name](txn))

    return {
        "event_id": event_id,
        "status": "approved",
        "action_name": action_name,
        "execution_result": executed,
        "note": body.notes,
    }


@app.post("/reviews/{event_id}/reject", dependencies=[Depends(verify_api_key)])
def reject_review(event_id: int, body: ReviewActionRequest):
    conn = get_conn()
    row = conn.execute("SELECT * FROM audit_events WHERE event_id = ?", (event_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Review event not found.")
    audit_log.mark_reviewed(conn, event_id, reviewed_by=body.reviewed_by)
    return {"event_id": event_id, "status": "rejected", "note": body.notes}


@app.get("/dashboard/summary", dependencies=[Depends(verify_api_key)])
def dashboard_summary():
    conn = get_conn()
    return audit_log.summary_stats(conn)


@app.get("/health")
def health():
    return {"status": "ok"}
