from typing import Any, Dict, Optional


def get_pipeline_stage(resume_doc: Optional[Dict[str, Any]]) -> str:
    doc = resume_doc or {}

    if doc.get("rejected_at") or doc.get("state") == "rejected":
        return "rejected"

    state = doc.get("state")
    if state == "completed":
        if doc.get("final_decision") == "hired":
            return "hired"
        return "interviewed"
    if state == "scheduled":
        return "scheduled"
    return "review"


def not_rejected_cosmos_condition(alias: str = "c") -> str:
    return f"(NOT IS_DEFINED({alias}.rejected_at) OR IS_NULL({alias}.rejected_at))"
