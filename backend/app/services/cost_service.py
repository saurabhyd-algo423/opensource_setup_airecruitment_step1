import json
import logging
import os
import re
import time
from datetime import datetime, timedelta, date
from typing import Dict, Any, Optional, List

import httpx
from azure.identity import DefaultAzureCredential

from config import (
    AZURE_SUBSCRIPTION_ID,
    AZURE_RESOURCE_GROUP,
    AZURE_TENANT_ID,
    AZURE_CLIENT_ID,
    AZURE_CLIENT_SECRET,
)

logger = logging.getLogger(__name__)

COST_MANAGEMENT_API_VERSION = "2023-03-01"
MANAGEMENT_TOKEN_SCOPE = "https://management.azure.com/.default"

FRIENDLY_SERVICE_NAMES = {
    "Azure Cosmos DB": "Cosmos DB",
    "Storage": "Blob Storage",
    "Bandwidth": "Bandwidth",
    "Virtual Machines": "Container Apps",
    "Container Apps": "Container Apps",
    "Container Registries": "Container Registry",
    "Cognitive Services": "Azure AI (OpenAI/Speech/DocIntel)",
    "Azure App Service": "App Service",
    "Log Analytics": "Log Analytics",
    "Azure Monitor": "Azure Monitor",
}

_credential = None


def _is_configured() -> bool:
    return all([AZURE_SUBSCRIPTION_ID, AZURE_RESOURCE_GROUP])


def _get_credential() -> DefaultAzureCredential:
    """
    DefaultAzureCredential resolves credentials in order:
      - Locally / Docker: AZURE_TENANT_ID + AZURE_CLIENT_ID + AZURE_CLIENT_SECRET env vars (service principal)
      - Container Apps: system-assigned managed identity (no env vars needed)
    """
    global _credential
    if _credential is None:
        # Normalise env values (docker --env-file may keep leading spaces after '=')
        # so DefaultAzureCredential reads clean values from os.environ.
        for var in ("AZURE_TENANT_ID", "AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET"):
            value = (os.environ.get(var) or "").strip()
            if value:
                os.environ[var] = value
        _credential = DefaultAzureCredential(
            exclude_interactive_browser_credential=True
        )
    return _credential


def _resolve_timeframe(timeframe: str, from_date: Optional[str], to_date: Optional[str]) -> Dict[str, Any]:
    """Map a friendly timeframe string to Cost Management query time spec."""
    if timeframe == "week":
        return {"timeframe": "WeekToDate"}
    if timeframe == "month":
        return {"timeframe": "MonthToDate"}
    if timeframe == "custom" and from_date and to_date:
        return {
            "timeframe": "Custom",
            "timePeriod": {
                "from": f"{from_date}T00:00:00+00:00",
                "to": f"{to_date}T23:59:59+00:00",
            },
        }
    # Default: last 30 days as custom range
    end = date.today()
    start = end - timedelta(days=29)
    return {
        "timeframe": "Custom",
        "timePeriod": {
            "from": f"{start.isoformat()}T00:00:00+00:00",
            "to": f"{end.isoformat()}T23:59:59+00:00",
        },
    }


def _friendly_name(service_name: str) -> str:
    return FRIENDLY_SERVICE_NAMES.get(service_name, service_name or "Other")


def get_azure_costs(timeframe: str = "month", from_date: Optional[str] = None, to_date: Optional[str] = None) -> Dict[str, Any]:
    """
    Query actual costs from Azure Cost Management API scoped to the resource group.

    Returns:
        {
          "services": [{"service": ..., "amount": ..., "currency": ...}],
          "trend": [{"date": "YYYY-MM-DD", "cost": ...}],
          "total": float,
          "currency": "USD",
        }
    Raises ValueError when not configured or the API call fails.
    """
    if not _is_configured():
        raise ValueError("Azure Cost Management is not configured (AZURE_SUBSCRIPTION_ID / AZURE_RESOURCE_GROUP / service principal vars missing)")

    scope = f"/subscriptions/{AZURE_SUBSCRIPTION_ID}/resourceGroups/{AZURE_RESOURCE_GROUP}"
    url = (
        f"https://management.azure.com{scope}"
        f"/providers/Microsoft.CostManagement/query?api-version={COST_MANAGEMENT_API_VERSION}"
    )

    query_body: Dict[str, Any] = {
        "type": "ActualCost",
        **_resolve_timeframe(timeframe, from_date, to_date),
        "dataset": {
            "granularity": "Daily",
            "aggregation": {
                "totalCost": {"name": "Cost", "function": "Sum"}
            },
            "grouping": [
                {"type": "Dimension", "name": "ServiceName"}
            ],
        },
    }

    token_obj = _get_credential().get_token(MANAGEMENT_TOKEN_SCOPE)
    if not token_obj or not token_obj.token:
        raise ValueError("Failed to acquire Azure AD token for Cost Management API")

    print(f"[COST] Querying Azure Cost Management: scope={scope}, timeframe={timeframe}")

    # Retry with backoff on 429 (Cost Management API rate limits aggressively)
    response = None
    for attempt in range(3):
        response = httpx.post(
            url,
            headers={
                "Authorization": f"Bearer {token_obj.token}",
                "Content-Type": "application/json",
            },
            json=query_body,
            timeout=30,
        )
        if response.status_code == 429 and attempt < 2:
            wait = 15 * (attempt + 1)
            print(f"[COST] Rate limited (429), retrying in {wait}s (attempt {attempt + 1}/3)")
            time.sleep(wait)
            continue
        break

    if response is None or response.status_code != 200:
        status_code = response.status_code if response is not None else 0
        error_body = response.text[:300] if response is not None else "no response"
        print(f"[COST] Cost Management API error {status_code}: {error_body}")
        raise ValueError(f"Azure Cost Management API returned {status_code}")

    data = response.json()
    columns = [c["name"] for c in data.get("properties", {}).get("columns", [])]
    rows = data.get("properties", {}).get("rows", [])
    print(f"[COST] Response columns: {columns}")
    if rows:
        print(f"[COST] First row sample: {rows[0]}")

    try:
        cost_idx = columns.index("Cost")
    except ValueError:
        cost_idx = 0
    date_idx = None
    for col_name in ("UsageDateTime", "UsageDate", "Date"):
        if col_name in columns:
            date_idx = columns.index(col_name)
            break
    svc_idx = columns.index("ServiceName") if "ServiceName" in columns else None

    currency = data.get("properties", {}).get("currency", "")
    currency_idx = columns.index("Currency") if "Currency" in columns else None
    if not currency and currency_idx is not None and rows:
        currency = str(rows[0][currency_idx])

    service_totals: Dict[str, float] = {}
    trend_by_date: Dict[str, float] = {}

    def _parse_row_date(raw) -> str:
        """UsageDate may be an int (20261001) or ISO string — normalise to YYYY-MM-DD."""
        s = str(raw).strip()[:10] if raw is not None else ""
        if re.fullmatch(r"\d{8}", s):
            return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
        return s

    for row in rows:
        cost = float(row[cost_idx] or 0)
        svc = _friendly_name(str(row[svc_idx]) if svc_idx is not None else "Other")
        day = _parse_row_date(row[date_idx]) if date_idx is not None else "total"

        service_totals[svc] = service_totals.get(svc, 0.0) + cost
        trend_by_date[day] = trend_by_date.get(day, 0.0) + cost

    services = [
        {"service": svc, "amount": round(amount, 4), "currency": currency}
        for svc, amount in sorted(service_totals.items(), key=lambda kv: kv[1], reverse=True)
    ]
    trend = [
        {"date": day, "cost": round(cost, 4)}
        for day, cost in sorted(trend_by_date.items())
        if day != "total"
    ]
    total = round(sum(s["amount"] for s in services), 4)

    print(f"[COST] Azure costs retrieved: total={total} {currency}, {len(services)} services, {len(trend)} days")
    return {"services": services, "trend": trend, "total": total, "currency": currency}
