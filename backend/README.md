# AI-Based Recruitment Backend

This backend powers the AI recruitment platform for resume screening, job description management, interview processing, evaluation, and report generation.

## Overview

The service is built with FastAPI and provides APIs for:
- user authentication and session management
- resume and job description upload
- candidate screening and ranking
- interview-related workflows
- evaluation and report generation
- integration with Azure Storage, Cosmos DB, OpenAI, and Document Intelligence

## Project Structure

- app/main.py - FastAPI application entry point
- app/auth.py - authentication and JWT helpers
- app/config.py - environment variables and service configuration
- app/models/ - Pydantic models for tasks, evaluations, and related entities
- app/services/ - integrations for Azure Blob, Cosmos DB, OpenAI, resumes, and evaluations

## Cost Dashboard

The recruiter UI has two cost views. They answer different questions and use
different backends:

1. **Cost Dashboard** (`/cost-dashboard`) shows Azure resource-group costs for a
   selected date range. It is intended for historical/actual Azure spend, but
   can show estimates if Azure Cost Management is unavailable.
2. **Live Cost** (`/live-cost`) shows recent AI token usage reported by the
   separate Step 2 interview backend. It estimates LLM cost from token counts
   and configured per-token prices; it is not an Azure invoice.

Both pages are intended for admins. The frontend routes are guarded by
`ProtectedRoute`, and the Cost Dashboard API requires a valid bearer token.

### Historical Cost Dashboard: where the numbers come from

The page in `frontend/src/pages/CostDashboard.tsx` calls the Step 1 backend:

```text
GET {VITE_API_BASE_URL}/api/costs?timeframe=custom&from_date=YYYY-MM-DD&to_date=YYYY-MM-DD
Authorization: Bearer <login token>
```

The page initially selects the current month. Its date picker also offers
relative ranges, calendar ranges, and a custom range; the UI calculates these
dates using India Standard Time. The backend endpoint is `GET /api/costs` in
`backend/app/main.py`.

The backend first calls `get_azure_costs()` in
`backend/app/services/cost_service.py`. This queries the Azure Cost Management
`ActualCost` API at this scope:

```text
/subscriptions/{AZURE_SUBSCRIPTION_ID}/resourceGroups/{AZURE_RESOURCE_GROUP}
```

Azure returns daily costs grouped by `ServiceName`. The service code sums those
rows into:

- **Actual Cost**: the sum of service costs for the requested period.
- **Cost by Service**: each service's summed cost. Some Azure names are
  presented with friendlier labels, such as `Storage` as `Blob Storage` and
  `Cognitive Services` as `Azure AI (OpenAI/Speech/DocIntel)`.
- **Cost Trend**: the sum of costs for each usage date.

The API response includes `costs` (service, amount, unit, and change), `total`,
`currency`, `trends` (date and cost), `timeframe`, and `source`. The page uses
these fields for the total, service donut chart, and daily trend chart. Azure
cost data can be delayed by the provider, so it may not reflect the latest
activity. The `change` field is currently returned as `0` (no comparison
period is calculated). The trend chart's vertical-axis labels are currently
prefixed with `₹`, while the total and tooltip use the API currency; use
`currency` as the authoritative currency.

For Azure data, configure `AZURE_SUBSCRIPTION_ID` and `AZURE_RESOURCE_GROUP`.
Authentication uses `DefaultAzureCredential`: locally or in Docker this can
use `AZURE_TENANT_ID`, `AZURE_CLIENT_ID`, and `AZURE_CLIENT_SECRET`; in Azure
Container Apps it can use managed identity. The identity needs permission to
query Cost Management for the subscription/resource group.

If the Azure query fails or these settings are missing, `/api/costs` returns
`source: "estimate"` instead. These estimates are calculated from in-memory
operation counters using fixed multipliers:

- Cosmos DB operations x `$0.0025`
- Blob Storage operations x `$0.0004`
- OpenAI operations x `$0.50`

These are rough application estimates, not provider-reported spend. The
counters are process-local, are not persisted, and are not filtered by the
selected date range. The fallback also returns no trend points. Check the
response's `source` field (and the note displayed in the UI) before treating a
number as actual Azure cost.

### Reading Live Cost values from Step 2

The Live Cost page calls Step 2 directly; it does not read the Step 1
`/api/costs` endpoint. The frontend expects Step 2 to provide:

```text
GET {VITE_NOTIFICATION_API}/api/costDashboard?minutes=60
```

`VITE_NOTIFICATION_API` takes precedence. If it is unset,
`VITE_INTERVIEW_API` is used instead. Set the selected value to the Step 2 API
base URL (for local development, commonly `http://localhost:5000`), with no
trailing slash. For example, in the frontend environment:

```dotenv
VITE_NOTIFICATION_API=http://localhost:5000
```

Use `minutes=15`, `30`, or `60` to choose the reporting window. The Live Cost
page refreshes every 30 seconds and also has a manual refresh button. To read
the raw response outside the UI, request the endpoint directly:

```bash
curl "http://localhost:5000/api/costDashboard?minutes=60"
```

The page expects a JSON response with these main fields:

- `totals`: `calls`, `prompt_tokens`, `completion_tokens`, `total_tokens`, and
  `cost_usd` across the selected window.
- `by_purpose`, `by_model`, and `by_session`: maps whose values contain those
  usage totals and cost; session values may also contain `resume_id`.
- `recent`: individual calls with `ts`, `purpose`, `model`, `session_id`,
  `prompt_tokens`, `completion_tokens`, `cost_usd`, `latency_ms`, and `stream`.
- `window_minutes` and `rates`: the effective window and pricing details.
  `rates` includes `default_input_per_1m_usd`,
  `default_output_per_1m_usd`, and `model_rates`.

The page displays total estimated USD cost and token/call totals, then breaks
cost down by function, interview session, model, and recent call. The
`cost_usd` values are estimates derived by Step 2 from recorded token usage and
its configured model rates, not actual Azure Cost Management charges. The
Step 1 repository contains the frontend integration and expected response
shape; the Step 2 backend is responsible for recording usage, calculating
these values, and serving `/api/costDashboard`. The Live Cost request does not
send the Step 1 login token; configure the Step 2 endpoint's access policy
accordingly.

## Prerequisites

- Python 3.11+
- pip
- Docker (optional)
- Azure credentials for:
  - Azure Blob Storage
  - Azure Cosmos DB
  - Azure OpenAI
  - Azure Document Intelligence
  - Azure Speech Services

## Environment Setup

1. Create a .env file in this folder.
2. Add the required environment variables for the services used in app/config.py.
3. Example variables include:
   - JWT_SECRET_KEY
   - JWT_ALGORITHM
   - AZURE_STORAGE_CONNECTION_STRING
   - AZURE_RESUME_CONTAINER
   - AZURE_JD_CONTAINER
   - AZURE_BLOB_EVALUATIONS_CONTAINER (defaults to `algo-evaluations`)
   - COSMOS_URL
   - COSMOS_KEY
   - COSMOS_DB
   - COSMOS_EVALUATIONS_CONTAINER (defaults to `algo-evaluations`)
   - AZURE_OPENAI_CHAT_ENDPOINT
   - AZURE_OPENAI_CHAT_KEY
   - AZURE_OPENAI_CHAT_DEPLOYMENT
   - AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT
   - AZURE_DOCUMENT_INTELLIGENCE_KEY

## Installation

```bash
pip install -r requirements.txt
```

## Run Locally

```bash
cd app
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

The API documentation will be available at:
- http://localhost:8000/docs
- http://localhost:8000/redoc

## Test Azure OpenAI chat

From the repository root, run:

```bash
python backend/test_llm.py
```

The script loads the root `.env`, checks the four `AZURE_OPENAI_CHAT_*` settings,
sends a short request to the configured deployment, and verifies the response.
It exits with status 0 on success and 1 on configuration, connection, or response
failure. It does not print the API key.

## Run with Docker

```bash
docker compose up --build
```

## Notes

- The backend expects the frontend to call the API at the configured base URL.
- Interview evaluation metadata and PDFs use the `algo-evaluations` Cosmos DB and Blob Storage containers by default. Legacy Cosmos `evaluations` and interview-file containers remain readable.
- Ensure your Azure resources are reachable and credentials are valid before starting the service.
- For local development, make sure the required environment variables are loaded correctly.
