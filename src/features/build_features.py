"""
Feature engineering for RecoverAI risk scoring.

Rationale for each engineered feature:

- days_since_last_failure: recency of the customer's last failed payment.
  Customers who just failed again (short gap) are behaving differently
  from a customer whose failure is an isolated event.
- failure_rate_30d: proportion of a customer's attempts in the last 30
  days that failed. A high rate suggests a systemic issue (e.g. an
  expired card being retried repeatedly) rather than a one-off blip,
  which changes which recovery action is appropriate.
- retry_success_rate_by_code: historically, how often does a retry
  actually succeed for this specific failure_code? network_error retries
  succeed far more often than fraud_suspected retries, for example.
- amount_vs_customer_avg: ratio of this transaction's amount to the
  customer's historical average. Unusually large amounts relative to a
  customer's norm are both higher-value to recover AND more likely to
  need human review (fraud, card limits).
- is_high_risk_failure_code: flags failure codes where blind retries are
  ineffective or risky (card_expired, fraud_suspected) versus codes that
  often resolve on their own (network_error, bank_decline).
- hour_of_day / day_of_week: timing context — used to time reminders
  for when a customer is more likely to act, and to detect patterns
  (e.g. failures clustering during bank maintenance windows).
- clv_bucket: a coarse customer-lifetime-value bucket (low/medium/high)
  from previous_successful_payments and average amount, used to
  prioritize recovery effort where it matters most.
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["attempted_at"] = pd.to_datetime(df["attempted_at"])
    df = df.sort_values(["customer_id", "attempted_at"])

    df["hour_of_day"] = df["attempted_at"].dt.hour
    df["day_of_week"] = df["attempted_at"].dt.dayofweek

    # Per-customer historical average amount (computed before this row, but
    # for a lightweight offline feature set we use the full-customer mean —
    # documented as a simplification, not leakage-safe for a live system)
    cust_avg_amount = df.groupby("customer_id")["amount"].transform("mean")
    df["amount_vs_customer_avg"] = (df["amount"] / cust_avg_amount.replace(0, np.nan)).fillna(1.0)

    # days_since_last_failure: gap to this customer's previous failed attempt
    df["is_failed"] = (df["status"] == "failed").astype(int)

    def _days_since_last_failure(group: pd.DataFrame) -> pd.Series:
        last_failure_time = None
        out = []
        for _, row in group.iterrows():
            if last_failure_time is None:
                out.append(np.nan)
            else:
                out.append((row["attempted_at"] - last_failure_time).total_seconds() / 86400)
            if row["is_failed"]:
                last_failure_time = row["attempted_at"]
        return pd.Series(out, index=group.index)

    df["days_since_last_failure"] = (
        df.groupby("customer_id", group_keys=False).apply(_days_since_last_failure)
    )
    df["days_since_last_failure"] = df["days_since_last_failure"].fillna(9999)

    # failure_rate_30d: rolling failure rate per customer over trailing 30 days
    def _failure_rate_30d(group: pd.DataFrame) -> pd.Series:
        times = group["attempted_at"].values
        fails = group["is_failed"].values
        out = np.zeros(len(group))
        for i in range(len(group)):
            window_start = times[i] - np.timedelta64(30, "D")
            mask = (times <= times[i]) & (times >= window_start)
            window_fails = fails[mask]
            out[i] = window_fails.mean() if len(window_fails) else 0.0
        return pd.Series(out, index=group.index)

    df["failure_rate_30d"] = (
        df.groupby("customer_id", group_keys=False).apply(_failure_rate_30d)
    )

    # retry_success_rate_by_code: global historical rate that a failure_code
    # eventually shows a successful attempt from the same customer afterward
    code_success_rate = {}
    for code, group in df[df["failure_code"].notna()].groupby("failure_code"):
        successes = 0
        total = 0
        for _, row in group.iterrows():
            total += 1
            later = df[
                (df["customer_id"] == row["customer_id"])
                & (df["attempted_at"] > row["attempted_at"])
                & (df["status"] == "success")
            ]
            if len(later) > 0:
                successes += 1
        code_success_rate[code] = successes / total if total else 0.0

    df["retry_success_rate_by_code"] = df["failure_code"].map(code_success_rate).fillna(0.0)

    high_risk_codes = {"card_expired", "fraud_suspected"}
    df["is_high_risk_failure_code"] = df["failure_code"].isin(high_risk_codes).astype(int)

    # CLV bucket
    clv_score = df["previous_successful_payments"] * cust_avg_amount.fillna(0)
    q1, q2 = clv_score.quantile([0.33, 0.66])

    def _bucket(v):
        if v <= q1:
            return "low"
        elif v <= q2:
            return "medium"
        return "high"

    df["clv_bucket"] = clv_score.apply(_bucket)

    # failure_code is legitimately absent for success/pending transactions —
    # represent that explicitly rather than leaving a NaN in the feature set
    df["failure_code"] = df["failure_code"].fillna("none")

    feature_cols = [
        "transaction_id", "customer_id", "amount", "currency", "payment_method",
        "status", "failure_code", "retry_count", "customer_tenure_days",
        "previous_successful_payments", "is_subscription",
        "hour_of_day", "day_of_week", "amount_vs_customer_avg",
        "days_since_last_failure", "failure_rate_30d",
        "retry_success_rate_by_code", "is_high_risk_failure_code", "clv_bucket",
    ]
    return df[feature_cols]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--in", dest="in_path", type=str, default="data/processed/transactions_clean.csv")
    parser.add_argument("--out", dest="out_path", type=str, default="data/processed/features.csv")
    args = parser.parse_args()

    df = pd.read_csv(args.in_path)
    features = build_features(df)

    n_nan = features.isna().sum().sum()
    assert n_nan == 0, f"Found {n_nan} NaNs in final feature set — check build_features()"

    Path(args.out_path).parent.mkdir(parents=True, exist_ok=True)
    features.to_csv(args.out_path, index=False)
    print(f"Wrote {len(features)} rows x {len(features.columns)} features to {args.out_path}")


if __name__ == "__main__":
    main()
