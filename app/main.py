"""Lightweight Fintech Ledger Demo microservice for ChangeGate CI/CD compliance testing.

Covers 7 core simulated financial flows with ZERO real bank/payment connectivity:
1. GET  /health
2. GET  /accounts & GET /accounts/{account_id}
3. POST /transfers
4. POST /kyc/verify
5. POST /payouts/settle
6. POST /webhooks/gateway
7. POST /refund
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="Fintech Ledger Demo", version="1.0.0")

# In-memory simulated accounts & ledger (safe demo data only)
ACCOUNTS: dict[str, dict] = {
    "acc_treasury": {"account_id": "acc_treasury", "owner": "Treasury Ops", "currency": "MYR", "balance": Decimal("250000.00"), "status": "active", "kyc_status": "verified"},
    "acc_merchant_01": {"account_id": "acc_merchant_01", "owner": "Acme Retail Sdn Bhd", "currency": "MYR", "balance": Decimal("45200.50"), "status": "active", "kyc_status": "verified"},
    "acc_user_01": {"account_id": "acc_user_01", "owner": "Daniel Tan", "currency": "MYR", "balance": Decimal("3800.00"), "status": "active", "kyc_status": "verified"},
    "acc_user_02": {"account_id": "acc_user_02", "owner": "Siti Aminah", "currency": "MYR", "balance": Decimal("1250.00"), "status": "pending_kyc", "kyc_status": "pending"},
}
LEDGER: dict[str, dict] = {}
WEBHOOK_EVENTS: list[dict] = []


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class TransferRequest(BaseModel):
    source_account_id: str = Field(min_length=3, max_length=64)
    destination_account_id: str = Field(min_length=3, max_length=64)
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    reference: str = Field(min_length=3, max_length=120)


class KycVerifyRequest(BaseModel):
    account_id: str = Field(min_length=3, max_length=64)
    document_type: Literal["mykad", "passport", "ssm_cert"]
    document_ref: str = Field(min_length=4, max_length=64)
    sanctions_screen_passed: bool = True


class PayoutRequest(BaseModel):
    merchant_account_id: str = Field(min_length=3, max_length=64)
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    bank_code: str = Field(min_length=2, max_length=16)


class GatewayWebhookPayload(BaseModel):
    event_id: str = Field(min_length=4, max_length=64)
    event_type: Literal["payment.succeeded", "payment.failed", "dispute.opened"]
    amount: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    currency: str = Field(default="MYR", min_length=3, max_length=3)


class RefundRequest(BaseModel):
    transaction_id: str = Field(min_length=4, max_length=64)
    reason: str = Field(min_length=5, max_length=200)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "fintech-ledger-demo", "timestamp_utc": _utc_now()}


@app.get("/accounts")
def list_accounts() -> dict:
    return {
        "data": [
            {**acc, "balance": str(acc["balance"])}
            for acc in ACCOUNTS.values()
        ]
    }


@app.get("/accounts/summary")
def accounts_summary() -> dict:
    total_balance = sum((acc["balance"] for acc in ACCOUNTS.values()), Decimal("0.00"))
    return {
        "total_accounts": len(ACCOUNTS),
        "active_accounts": sum(1 for acc in ACCOUNTS.values() if acc["status"] == "active"),
        "currency": "MYR",
        "total_balance": str(total_balance),
        "as_of_utc": _utc_now(),
    }


@app.get("/accounts/{account_id}")
def get_account(account_id: str) -> dict:
    acc = ACCOUNTS.get(account_id)
    if acc is None:
        raise HTTPException(status_code=404, detail="Account not found")
    return {**acc, "balance": str(acc["balance"])}


@app.post("/transfers", status_code=201)
def create_transfer(payload: TransferRequest) -> dict:
    if payload.source_account_id == payload.destination_account_id:
        raise HTTPException(status_code=422, detail="Source and destination must differ")
    src = ACCOUNTS.get(payload.source_account_id)
    dst = ACCOUNTS.get(payload.destination_account_id)
    if src is None or dst is None:
        raise HTTPException(status_code=404, detail="Account not found")
    if src["balance"] < payload.amount:
        raise HTTPException(status_code=409, detail="Insufficient balance")

    src["balance"] -= payload.amount
    dst["balance"] += payload.amount
    tx_id = f"tx_{uuid.uuid4().hex[:12].upper()}"
    entry = {
        "transaction_id": tx_id,
        "type": "transfer",
        "source_account_id": payload.source_account_id,
        "destination_account_id": payload.destination_account_id,
        "amount": str(payload.amount),
        "reference": payload.reference,
        "status": "settled",
        "created_at_utc": _utc_now(),
    }
    LEDGER[tx_id] = entry
    return entry


@app.post("/kyc/verify")
def verify_kyc(payload: KycVerifyRequest) -> dict:
    acc = ACCOUNTS.get(payload.account_id)
    if acc is None:
        raise HTTPException(status_code=404, detail="Account not found")
    status = "verified" if payload.sanctions_screen_passed else "flagged_aml"
    acc["kyc_status"] = status
    acc["status"] = "active" if status == "verified" else "restricted"
    return {
        "account_id": acc["account_id"],
        "document_type": payload.document_type,
        "kyc_status": status,
        "account_status": acc["status"],
        "verified_at_utc": _utc_now(),
    }


@app.post("/payouts/settle", status_code=201)
def settle_payout(payload: PayoutRequest) -> dict:
    merchant = ACCOUNTS.get(payload.merchant_account_id)
    if merchant is None:
        raise HTTPException(status_code=404, detail="Merchant account not found")
    if merchant["kyc_status"] != "verified":
        raise HTTPException(status_code=409, detail="Merchant KYC is not verified")
    if merchant["balance"] < payload.amount:
        raise HTTPException(status_code=409, detail="Insufficient merchant balance")

    merchant["balance"] -= payload.amount
    payout_id = f"po_{uuid.uuid4().hex[:12].upper()}"
    entry = {
        "payout_id": payout_id,
        "type": "payout",
        "merchant_account_id": payload.merchant_account_id,
        "amount": str(payload.amount),
        "bank_code": payload.bank_code.upper(),
        "status": "submitted",
        "settled_at_utc": _utc_now(),
    }
    LEDGER[payout_id] = entry
    return entry


@app.post("/webhooks/gateway", status_code=202)
def receive_gateway_webhook(payload: GatewayWebhookPayload) -> dict:
    record = {
        "event_id": payload.event_id,
        "event_type": payload.event_type,
        "amount": str(payload.amount),
        "currency": payload.currency.upper(),
        "received_at_utc": _utc_now(),
    }
    WEBHOOK_EVENTS.append(record)
    return {"accepted": True, "event_id": payload.event_id}


@app.post("/refund", status_code=201)
def refund_transaction(payload: RefundRequest) -> dict:
    orig = LEDGER.get(payload.transaction_id)
    if orig is None or orig.get("type") != "transfer":
        raise HTTPException(status_code=404, detail="Transfer transaction not found")
    if orig.get("status") == "refunded":
        raise HTTPException(status_code=409, detail="Transaction already refunded")

    amt = Decimal(orig["amount"])
    src = ACCOUNTS[orig["source_account_id"]]
    dst = ACCOUNTS[orig["destination_account_id"]]
    if dst["balance"] < amt:
        raise HTTPException(status_code=409, detail="Destination balance too low for reversal")

    dst["balance"] -= amt
    src["balance"] += amt
    orig["status"] = "refunded"
    refund_id = f"rf_{uuid.uuid4().hex[:12].upper()}"
    entry = {
        "refund_id": refund_id,
        "type": "refund",
        "original_transaction_id": payload.transaction_id,
        "amount": str(amt),
        "reason": payload.reason,
        "status": "completed",
        "refunded_at_utc": _utc_now(),
    }
    LEDGER[refund_id] = entry
    return entry
