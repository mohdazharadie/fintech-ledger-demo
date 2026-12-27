# Fintech Ledger Demo (ChangeGate Dogfood Repo)

Lightweight FastAPI microservice used to test **ChangeGate** end-to-end across all 8 compliance scenarios (SOC 2 CC8.1, ISO/IEC 27001 A.8.32, PCI-DSS v4.0 Req. 6.5, BNM RMiT, MAS TRM).

## 7 Core Endpoints
- `GET /health`
- `GET /accounts`, `GET /accounts/{account_id}`
- `POST /transfers`
- `POST /kyc/verify`
- `POST /payouts/settle`
- `POST /webhooks/gateway`
- `POST /refund`

## Run Locally in Docker
```bash
docker build --target test -t fintech-test .
docker run --rm fintech-test pytest -q
docker compose up -d --build
```

## GitHub Secrets & Variables Required
- **Secret:** `CHANGEGATE_API_KEY` (`cg_live_...` from `changegate-dogfood` org)
- **Variable:** `CHANGEGATE_API_URL` (e.g. `https://api.usechangegate.com`)
- **Variable:** `ORG_TIMEZONE` (`Asia/Kuala_Lumpur`)
