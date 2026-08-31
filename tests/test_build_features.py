import pandas as pd

from src.features.build_features import build_features


def _sample_df():
    return pd.DataFrame([
        {
            "transaction_id": "t1", "customer_id": "c1", "amount": 100.0, "currency": "INR",
            "payment_method": "card", "status": "failed", "failure_code": "network_error",
            "failure_reason": "x", "attempted_at": "2026-01-01T10:00:00", "retry_count": 0,
            "customer_tenure_days": 30, "previous_successful_payments": 5, "is_subscription": False,
        },
        {
            "transaction_id": "t2", "customer_id": "c1", "amount": 150.0, "currency": "INR",
            "payment_method": "card", "status": "success", "failure_code": None,
            "failure_reason": None, "attempted_at": "2026-01-02T10:00:00", "retry_count": 0,
            "customer_tenure_days": 31, "previous_successful_payments": 6, "is_subscription": False,
        },
        {
            "transaction_id": "t3", "customer_id": "c2", "amount": 5000.0, "currency": "INR",
            "payment_method": "upi", "status": "failed", "failure_code": "card_expired",
            "failure_reason": "x", "attempted_at": "2026-01-03T10:00:00", "retry_count": 1,
            "customer_tenure_days": 10, "previous_successful_payments": 0, "is_subscription": True,
        },
    ])


def test_no_nans_in_output():
    features = build_features(_sample_df())
    assert features.isna().sum().sum() == 0


def test_expected_columns_present():
    features = build_features(_sample_df())
    expected = {
        "days_since_last_failure", "failure_rate_30d", "retry_success_rate_by_code",
        "is_high_risk_failure_code", "amount_vs_customer_avg", "clv_bucket",
        "hour_of_day", "day_of_week",
    }
    assert expected.issubset(set(features.columns))


def test_high_risk_failure_code_flag():
    features = build_features(_sample_df())
    row = features[features["transaction_id"] == "t3"].iloc[0]
    assert row["is_high_risk_failure_code"] == 1


def test_failure_code_none_for_success_rows():
    features = build_features(_sample_df())
    row = features[features["transaction_id"] == "t2"].iloc[0]
    assert row["failure_code"] == "none"
