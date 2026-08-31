"""
Validates and cleans raw transaction CSVs against the Transaction schema.

Usage:
    python -m src.ingestion.validate --in data/raw/transactions_sample.csv
"""

import argparse
import json
from datetime import datetime
from pathlib import Path

import pandas as pd
from pydantic import ValidationError

from src.ingestion.schema import Transaction, VALID_PAYMENT_METHODS

FAILURE_REASON_FALLBACK = {
    "insufficient_funds": "Customer's account had insufficient balance",
    "card_expired": "Card on file has expired",
    "bank_decline": "Issuing bank declined the transaction",
    "network_error": "Gateway/network timeout during processing",
    "fraud_suspected": "Transaction flagged by fraud detection rules",
}


def _coerce_row(raw: dict) -> dict:
    """Light coercion before schema validation (types come in as strings from CSV)."""
    row = dict(raw)
    if row.get("amount") not in (None, ""):
        try:
            row["amount"] = float(row["amount"])
        except ValueError:
            row["amount"] = None
    else:
        row["amount"] = None

    for int_field in ("retry_count", "customer_tenure_days", "previous_successful_payments"):
        try:
            row[int_field] = int(float(row.get(int_field) or 0))
        except (ValueError, TypeError):
            row[int_field] = 0

    row["is_subscription"] = str(row.get("is_subscription", "")).strip().lower() in ("true", "1", "yes")

    row["failure_code"] = row.get("failure_code") or None
    row["failure_reason"] = row.get("failure_reason") or None
    if row["failure_code"] and not row["failure_reason"]:
        row["failure_reason"] = FAILURE_REASON_FALLBACK.get(row["failure_code"], "Unknown reason")

    return row


def validate_dataframe(df: pd.DataFrame):
    """Returns (clean_df, rejected_df, quality_report_dict)."""
    clean_rows = []
    rejected_rows = []
    seen_ids = {}

    for _, raw in df.iterrows():
        raw = raw.to_dict()
        reasons = []

        row = _coerce_row(raw)

        if row["amount"] is None:
            reasons.append("missing_or_invalid_amount")

        if not row.get("customer_id"):
            reasons.append("missing_customer_id")

        pm = str(row.get("payment_method", "")).strip().lower()
        if pm not in VALID_PAYMENT_METHODS:
            reasons.append(f"unknown_payment_method:{pm}")

        try:
            datetime.fromisoformat(str(row.get("attempted_at")))
        except (ValueError, TypeError):
            reasons.append("malformed_attempted_at")

        if reasons:
            raw["_reject_reason"] = ";".join(reasons)
            rejected_rows.append(raw)
            continue

        try:
            txn = Transaction(**row)
        except ValidationError as e:
            raw["_reject_reason"] = f"schema_validation_failed:{e.errors()[0]['msg']}"
            rejected_rows.append(raw)
            continue

        # Deduplicate: keep the latest attempted_at per transaction_id
        existing = seen_ids.get(txn.transaction_id)
        if existing is None or txn.attempted_at > existing.attempted_at:
            seen_ids[txn.transaction_id] = txn

    clean_rows = [t.model_dump() for t in seen_ids.values()]
    clean_df = pd.DataFrame(clean_rows)
    rejected_df = pd.DataFrame(rejected_rows)

    n_in = len(df)
    n_out = len(clean_df)
    n_rejected = len(rejected_df)
    missing_pct = {}
    if n_out > 0:
        for col in clean_df.columns:
            missing_pct[col] = round(float(clean_df[col].isna().mean()) * 100, 2)

    quality_report = {
        "rows_in": n_in,
        "rows_clean": n_out,
        "rows_rejected": n_rejected,
        "rejection_rate_pct": round((n_rejected / n_in) * 100, 2) if n_in else 0,
        "missing_pct_by_column": missing_pct,
    }

    return clean_df, rejected_df, quality_report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--in", dest="in_path", type=str, default="data/raw/transactions_sample.csv")
    parser.add_argument("--out-dir", type=str, default="data/processed")
    parser.add_argument("--rejected-dir", type=str, default="data/rejected")
    args = parser.parse_args()

    df = pd.read_csv(args.in_path, dtype=str, keep_default_na=False)
    clean_df, rejected_df, report = validate_dataframe(df)

    out_dir = Path(args.out_dir)
    rejected_dir = Path(args.rejected_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rejected_dir.mkdir(parents=True, exist_ok=True)

    clean_df.to_csv(out_dir / "transactions_clean.csv", index=False)
    rejected_df.to_csv(rejected_dir / "rejected_rows.csv", index=False)
    with open(out_dir / "quality_report.json", "w") as f:
        json.dump(report, f, indent=2)

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
