from decimal import Decimal
from fastapi.testclient import TestClient

from app.main import ACCOUNTS, LEDGER, WEBHOOK_EVENTS, app

client = TestClient(app)


def setup_function():
    ACCOUNTS["acc_treasury"]["balance"] = Decimal("250000.00")
    ACCOUNTS["acc_merchant_01"]["balance"] = Decimal("45200.50")
    ACCOUNTS["acc_user_01"]["balance"] = Decimal("3800.00")
    ACCOUNTS["acc_user_02"]["balance"] = Decimal("1250.00")
    ACCOUNTS["acc_user_02"]["kyc_status"] = "pending"
    ACCOUNTS["acc_user_02"]["status"] = "pending_kyc"
    LEDGER.clear()
    WEBHOOK_EVENTS.clear()


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_accounts_list_and_get():
    r = client.get("/accounts")
    assert r.status_code == 200
    assert len(r.json()["data"]) >= 4
    s = client.get("/accounts/summary")
    assert s.status_code == 200
    assert s.json()["total_accounts"] == len(r.json()["data"])
    assert s.json()["currency"] == "MYR"
    r2 = client.get("/accounts/acc_merchant_01")
    assert r2.status_code == 200
    assert r2.json()["currency"] == "MYR"


def test_transfer_and_refund_roundtrip():
    t = client.post(
        "/transfers",
        json={
            "source_account_id": "acc_user_01",
            "destination_account_id": "acc_merchant_01",
            "amount": "250.00",
            "reference": "INV-1001",
        },
    )
    assert t.status_code == 201
    tx_id = t.json()["transaction_id"]
    assert client.get("/accounts/acc_user_01").json()["balance"] == "3550.00"

    rf = client.post("/refund", json={"transaction_id": tx_id, "reason": "Customer requested cancellation"})
    assert rf.status_code == 201
    assert client.get("/accounts/acc_user_01").json()["balance"] == "3800.00"

    rf_dup = client.post("/refund", json={"transaction_id": tx_id, "reason": "Duplicate refund attempt"})
    assert rf_dup.status_code == 409


def test_kyc_verify():
    r = client.post(
        "/kyc/verify",
        json={
            "account_id": "acc_user_02",
            "document_type": "mykad",
            "document_ref": "900101-14-0001",
            "sanctions_screen_passed": True,
        },
    )
    assert r.status_code == 200
    assert r.json()["kyc_status"] == "verified"


def test_payout_settle():
    r = client.post(
        "/payouts/settle",
        json={
            "merchant_account_id": "acc_merchant_01",
            "amount": "500.00",
            "bank_code": "MBB",
        },
    )
    assert r.status_code == 201
    assert r.json()["status"] == "submitted"


def test_gateway_webhook():
    r = client.post(
        "/webhooks/gateway",
        json={
            "event_id": "evt_demo_001",
            "event_type": "payment.succeeded",
            "amount": "199.00",
            "currency": "MYR",
        },
    )
    assert r.status_code == 202
    assert r.json()["accepted"] is True
