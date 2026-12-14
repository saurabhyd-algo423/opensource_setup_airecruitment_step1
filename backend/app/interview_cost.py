"""
Admin-only proxy to the Step 2 interview app's cost API.

Separate from GET /api/costs (Azure Cost Management). Nothing is stored.
The Step 2 key is sent server-to-server only and never logged or returned.
"""
import logging
import re
from typing import List

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, StrictStr

from auth import require_admin
from config import STEP2_API_BASE_URL, COST_API_KEY

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/interview-cost", dependencies=[Depends(require_admin)])

_TIMEOUT_SECONDS = 10.0
_MAX_RESUME_IDS = 100
_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


class ResumeIdsRequest(BaseModel):
    resume_ids: List[StrictStr]


def _unavailable() -> HTTPException:
    return HTTPException(status_code=502, detail="Cost service unavailable")


async def _call_step2(method: str, path: str, params: dict = None, json_body: dict = None):
    if not STEP2_API_BASE_URL or not COST_API_KEY:
        logger.warning("[INTERVIEW_COST] STEP2_API_BASE_URL or COST_API_KEY not configured")
        raise _unavailable()
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT_SECONDS) as client:
            resp = await client.request(
                method,
                f"{STEP2_API_BASE_URL}{path}",
                params=params,
                json=json_body,
                headers={"X-Cost-Api-Key": COST_API_KEY},
            )
        if resp.status_code != 200:
            logger.warning("[INTERVIEW_COST] Step 2 %s returned %s", path, resp.status_code)
            raise _unavailable()
        return resp.json()
    except HTTPException:
        raise
    except Exception as e:
        logger.warning("[INTERVIEW_COST] Step 2 %s failed: %s", path, type(e).__name__)
        raise _unavailable()


@router.post("/by-resumes")
async def interview_cost_by_resumes(body: ResumeIdsRequest):
    resume_ids = body.resume_ids
    if len(resume_ids) > _MAX_RESUME_IDS:
        raise HTTPException(status_code=400, detail=f"resume_ids must contain no more than {_MAX_RESUME_IDS} ids")
    if any(not rid.strip() for rid in resume_ids):
        raise HTTPException(status_code=400, detail="resume_ids must contain non-empty strings")
    return await _call_step2("POST", "/api/interviewCostByResumes", json_body={"resume_ids": resume_ids})


@router.get("/monthly")
async def interview_cost_monthly(month: str = Query(...)):
    if not _MONTH_RE.match(month):
        raise HTTPException(status_code=400, detail="month must be in YYYY-MM format")
    return await _call_step2("GET", "/api/monthlyCost", params={"month": month})


@router.get("/estimate")
async def interview_cost_estimate():
    return await _call_step2("GET", "/api/costEstimate", params={"minutes": "20,30,40"})
