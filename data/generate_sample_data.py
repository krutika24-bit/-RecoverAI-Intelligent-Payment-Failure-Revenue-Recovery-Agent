"""
Generates synthetic transaction data for RecoverAI development/testing.

IMPORTANT: This data is entirely SYNTHETIC. It is useful for building and
smoke-testing the pipeline, but it is NOT real payment behavior and must
never be used to make claims about real-world model accuracy.

Usage:
    python data/generate_sample_data.py [--n 2000] [--seed 42] [--messy]
"""

import argparse
import csv
import random
import uuid
from datetime import datetime, timedelta
from pathlib import Path

FAILURE_CODES = [
    "insufficient_funds",
    "card_expired",
    "bank_decline",
    "network_error",
    "fraud_suspected",
]

FAILURE_REASON_TEXT = {
    "insufficient_funds": "Customer's account had insufficient balance",
    "card_expired": "Card on file has expired",
    "bank_decline": "Issuing bank declined the transaction",
    "network_error": "Gateway/network timeout during processing",
    "fraud_suspected": "Transaction flagged by fraud detection rules",
}

PAYMENT_METHODS = ["card", "upi", "netbanking", "wallet", "emi"]
CURRENCIES = ["INR", "USD"]


def gen_row(i: int, n_customers: int, messy: bool) -> dict:
    customer_id = f"cust_{random.randint(1, n_customers):05d}"
    status_roll = random.random()
    if status_roll < 0.65:
        status = "success"
        failure_code = ""
        failure_reason = ""
    elif status_roll < 0.95:
        status = "failed"
        failure_code = random.choice(FAILURE_CODES)
        failure_reason = FAILURE_REASON_TEXT[failure_code]
    else:
        status = "pending"
        failure_code = ""
        failure_reason = ""

    amount = round(random.lognormvariate(6, 1.1), 2)  # skewed amounts
    attempted_at = datetime(2026, 1, 1) + timedelta(
        days=random.randint(0, 240), hours=random.randint(0, 23), minutes=random.randint(0, 59)
    )

    row = {
        "transaction_id": f"txn_{uuid.uuid4().hex[:12]}",
        "customer_id": customer_id,
        "amount": amount,
        "currency": random.choice(CURRENCIES),
        "payment_method": random.choice(PAYMENT_METHODS),
        "status": status,
        "failure_code": failure_code,
        "failure_reason": failure_reason,
        "attempted_at": attempted_at.isoformat(),
        "retry_count": random.choice([0, 0, 0, 1, 1, 2]),
        "customer_tenure_days": random.randint(0, 1500),
        "previous_successful_payments": random.randint(0, 60),
        "is_subscription": random.random() < 0.3,
    }

    if messy and random.random() < 0.05:
        # Inject deliberate messiness for validation testing
        glitch = random.choice(["missing_amount", "bad_date", "dup_id", "unknown_method", "missing_customer"])
        if glitch == "missing_amount":
            row["amount"] = ""
        elif glitch == "bad_date":
            row["attempted_at"] = "not-a-date"
        elif glitch == "dup_id":
            row["transaction_id"] = "txn_DUPLICATE_TEST_ID"
        elif glitch == "unknown_method":
            row["payment_method"] = "carrier_pigeon"
        elif glitch == "missing_customer":
            row["customer_id"] = ""

    return row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--messy", action="store_true", default=True)
    parser.add_argument("--out", type=str, default="data/raw/transactions_sample.csv")
    args = parser.parse_args()

    random.seed(args.seed)
    n_customers = max(50, args.n // 8)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "transaction_id", "customer_id", "amount", "currency", "payment_method",
        "status", "failure_code", "failure_reason", "attempted_at", "retry_count",
        "customer_tenure_days", "previous_successful_payments", "is_subscription",
    ]

    with open(out_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for i in range(args.n):
            writer.writerow(gen_row(i, n_customers, args.messy))

    print(f"Wrote {args.n} synthetic rows to {out_path}")


if __name__ == "__main__":
    main()
