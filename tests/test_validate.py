import pandas as pd

from src.ingestion.validate import validate_dataframe


def _base_row(**overrides):
    row = {
        "transaction_id": "txn_test_001",
        "customer_id": "cust_001",
        "amount": "100.0",
        "currency": "INR",
        "payment_method": "card",
        "status": "failed",
        "failure_code": "network_error",
        "failure_reason": "",
        "attempted_at": "2026-01-01T10:00:00",
        "retry_count": "0",
        "customer_tenure_days": "30",
        "previous_successful_payments": "5",
        "is_subscription": "False",
    }
    row.update(overrides)
    return row


def test_valid_row_passes():
    df = pd.DataFrame([_base_row()])
    clean, rejected, report = validate_dataframe(df)
    assert len(clean) == 1
    assert len(rejected) == 0
    assert report["rows_clean"] == 1


def test_missing_amount_rejected():
    df = pd.DataFrame([_base_row(amount="")])
    clean, rejected, report = validate_dataframe(df)
    assert len(clean) == 0
    assert len(rejected) == 1
    assert "missing_or_invalid_amount" in rejected.iloc[0]["_reject_reason"]


def test_malformed_date_rejected():
    df = pd.DataFrame([_base_row(attempted_at="not-a-date")])
    clean, rejected, report = validate_dataframe(df)
    assert len(clean) == 0
    assert "malformed_attempted_at" in rejected.iloc[0]["_reject_reason"]


def test_duplicate_ids_deduplicated_keeping_latest():
    row1 = _base_row(transaction_id="dup_1", attempted_at="2026-01-01T10:00:00", amount="100")
    row2 = _base_row(transaction_id="dup_1", attempted_at="2026-01-02T10:00:00", amount="200")
    df = pd.DataFrame([row1, row2])
    clean, rejected, report = validate_dataframe(df)
    assert len(clean) == 1
    assert clean.iloc[0]["amount"] == 200.0


def test_unknown_payment_method_rejected():
    df = pd.DataFrame([_base_row(payment_method="carrier_pigeon")])
    clean, rejected, report = validate_dataframe(df)
    assert len(clean) == 0
    assert "unknown_payment_method" in rejected.iloc[0]["_reject_reason"]


def test_missing_customer_id_rejected():
    df = pd.DataFrame([_base_row(customer_id="")])
    clean, rejected, report = validate_dataframe(df)
    assert len(clean) == 0
    assert "missing_customer_id" in rejected.iloc[0]["_reject_reason"]
