import os

import pytest
from fastapi.testclient import TestClient

os.environ["AUDIT_DB_PATH"] = ":memory:"  # overridden per-test below via fixture instead


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("AUDIT_DB_PATH", str(tmp_path / "api_test_audit.db"))
    monkeypatch.setenv("RECOVERAI_API_KEY", "test-key-123")
    from src.api import main as api_main
    api_main.AUDIT_DB_PATH = str(tmp_path / "api_test_audit.db")
    api_main.API_KEY = "test-key-123"
    return TestClient(api_main.app)


def test_health_no_auth_required(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_protected_endpoint_rejects_missing_key(client):
    r = client.get("/reviews/pending")
    assert r.status_code == 401


def test_protected_endpoint_rejects_wrong_key(client):
    r = client.get("/reviews/pending", headers={"X-API-Key": "wrong"})
    assert r.status_code == 401


def test_ingest_and_dashboard_summary(client, tmp_path):
    csv_content = (
        "transaction_id,customer_id,amount,currency,payment_method,status,failure_code,"
        "failure_reason,attempted_at,retry_count,customer_tenure_days,"
        "previous_successful_payments,is_subscription\n"
        "txn_a,cust_1,100.0,INR,card,failed,network_error,timeout,2026-01-01T10:00:00,0,30,5,False\n"
        "txn_b,cust_2,200.0,INR,card,success,,,2026-01-02T10:00:00,0,10,2,False\n"
    )
    csv_path = tmp_path / "sample.csv"
    csv_path.write_text(csv_content)

    with open(csv_path, "rb") as f:
        r = client.post(
            "/transactions/ingest",
            headers={"X-API-Key": "test-key-123"},
            files={"file": ("sample.csv", f, "text/csv")},
        )
    assert r.status_code == 200
    body = r.json()
    assert body["rows_processed"] == 2

    r = client.get("/dashboard/summary", headers={"X-API-Key": "test-key-123"})
    assert r.status_code == 200
    assert r.json()["total_events"] == 2


def test_audit_endpoint_404_for_unknown_transaction(client):
    r = client.get("/transactions/does_not_exist/audit", headers={"X-API-Key": "test-key-123"})
    assert r.status_code == 404
