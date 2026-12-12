from azure.cosmos import CosmosClient, PartitionKey, exceptions
from config import (
    COSMOS_URL, COSMOS_KEY, COSMOS_DB, 
    COSMOS_USER_CONTAINER, COSMOS_RESUME_CONTAINER, COSMOS_JD_CONTAINER,
    COSMOS_SCREENING_CONTAINER, COSMOS_EVALUATIONS_CONTAINER
)
from passlib.context import CryptContext
from typing import Dict, Any, Optional, List
import json
from datetime import datetime, timedelta, timezone
from config import DEFAULT_AVATAR, SESSION_TIMEOUT_MINUTES

# Cost tracking metrics
COSMOS_OPERATION_COUNT = 0
COSMOS_COST_PER_RU = 0.0025  # $0.0025 per 1000 RU

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
client = CosmosClient(COSMOS_URL, credential=COSMOS_KEY)


def hash_password(password: str):
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def initialize_cosmos():
    try:
        database = client.create_database_if_not_exists(id=COSMOS_DB)
        containers = {}
        
        user_container = database.create_container_if_not_exists(
            id=COSMOS_USER_CONTAINER,
            partition_key=PartitionKey(path="/id")
        )
        containers['users'] = user_container
        
        try:
            admin_user = user_container.read_item(item="admin", partition_key="admin")
            if not admin_user.get("role"):
                admin_user["role"] = "admin"
                user_container.upsert_item(admin_user)
        except exceptions.CosmosResourceNotFoundError:
            admin_user = {
                "id": "admin",
                "username": "admin",
                "password": hash_password("admin@123"),
                "role": "admin",
                "token_version": 0,
                "is_active": False,
                "last_active": None
            }
            user_container.create_item(admin_user)
            print("Admin user created successfully")
        
        resume_container = database.create_container_if_not_exists(
            id=COSMOS_RESUME_CONTAINER,
            partition_key=PartitionKey(path="/id")
        )
        containers['resumes'] = resume_container
        print(f"Resume container '{COSMOS_RESUME_CONTAINER}' initialized")
        
        jd_container = database.create_container_if_not_exists(
            id=COSMOS_JD_CONTAINER,
            partition_key=PartitionKey(path="/id")
        )
        containers['jds'] = jd_container
        print(f"JD container '{COSMOS_JD_CONTAINER}' initialized")
        
        screening_container = database.create_container_if_not_exists(
            id=COSMOS_SCREENING_CONTAINER,
            partition_key=PartitionKey(path="/jd_id")
        )
        containers['screening'] = screening_container
        print(f"Screening results container '{COSMOS_SCREENING_CONTAINER}' initialized")
        
        evaluations_container = database.create_container_if_not_exists(
            id=COSMOS_EVALUATIONS_CONTAINER,
            partition_key=PartitionKey(path="/id")
        )
        containers['evaluations'] = evaluations_container
        print(f"Evaluations container '{COSMOS_EVALUATIONS_CONTAINER}' initialized")
        
        return containers
    except Exception as e:
        print(f"Error initializing Cosmos DB: {str(e)}")
        raise


containers = initialize_cosmos()
user_container = containers['users']
resume_container = containers['resumes']
jd_container = containers['jds']
screening_container = containers['screening']
evaluations_container = containers['evaluations']


def create_user(username: str, password: str, role: str = "viewer"):
    global COSMOS_OPERATION_COUNT
    COSMOS_OPERATION_COUNT += 1
    user = {
        "id": username,
        "username": username,
        "password": hash_password(password),
        "role": role,
        "token_version": 0,
        "is_active": False,
        "last_active": None
    }
    user_container.create_item(user)


def update_token_version(username: str, token_version: int):
    global COSMOS_OPERATION_COUNT
    COSMOS_OPERATION_COUNT += 1
    user = get_user(username)
    user["token_version"] = token_version
    user_container.upsert_item(user)


def get_user(username: str):
    global COSMOS_OPERATION_COUNT
    COSMOS_OPERATION_COUNT += 1
    try:
        return user_container.read_item(item=username, partition_key=username)
    except exceptions.CosmosResourceNotFoundError:
        return None


def list_users() -> List[Dict[str, Any]]:
    global COSMOS_OPERATION_COUNT
    COSMOS_OPERATION_COUNT += 1
    query = "SELECT c.id, c.username, c.role, c.is_active, c.last_active FROM c"
    users = list(user_container.query_items(
        query=query,
        enable_cross_partition_query=True,
    ))
    for user in users:
        user["role"] = user.get("role", "viewer")
    return users


def delete_user(username: str) -> bool:
    try:
        user_container.delete_item(item=username, partition_key=username)
        return True
    except exceptions.CosmosResourceNotFoundError:
        return False


def create_resume(
    resume_id: str,
    metadata: Dict[str, Any],
    jd_id: str = None,
    resume_uploaded_at: Optional[str] = None,
):
    global COSMOS_OPERATION_COUNT
    COSMOS_OPERATION_COUNT += 1
    document = {
        "id": resume_id,
        "metadata": json.dumps(metadata) if isinstance(metadata, dict) else metadata,
        "state": "screening",
        "interview_link": None,
        "jd_id": jd_id,
        "avatar": dict(DEFAULT_AVATAR),
        "resume_uploaded_at": resume_uploaded_at,
        "interview_scheduled_at": None,
        "interview_taken_at": None,
    }
    resume_container.upsert_item(document)
    return document


def get_resume(resume_id: str, raise_on_error: bool = False) -> Optional[Dict[str, Any]]:
    global COSMOS_OPERATION_COUNT
    COSMOS_OPERATION_COUNT += 1
    try:
        item = resume_container.read_item(item=resume_id, partition_key=resume_id)
        if isinstance(item.get("metadata"), str):
            item["metadata"] = json.loads(item["metadata"])
        return item
    except exceptions.CosmosResourceNotFoundError:
        return None
    except Exception as e:
        print(f"Error getting resume {resume_id}: {str(e)}")
        if raise_on_error:
            raise
        return None


def set_resume_event_date_if_missing(resume_id: str, field: str, value: Optional[str]) -> bool:
    allowed_fields = {
        "resume_uploaded_at",
        "interview_scheduled_at",
        "interview_taken_at",
    }
    if field not in allowed_fields:
        raise ValueError(f"Unsupported resume event date field: {field}")

    try:
        resume_container.patch_item(
            item=resume_id,
            partition_key=resume_id,
            patch_operations=[{"op": "set", "path": f"/{field}", "value": value}],
            filter_predicate=f"FROM c WHERE NOT IS_DEFINED(c.{field}) OR IS_NULL(c.{field})",
        )
        return True
    except Exception as e:
        if getattr(e, "status_code", None) == 412:
            return True
        print(f"Error setting {field} for resume {resume_id}: {str(e)}")
        return False

def get_resumes_by_jd(jd_id: str) -> List[Dict[str, Any]]:
    global COSMOS_OPERATION_COUNT
    COSMOS_OPERATION_COUNT += 1
    try:
        query = "SELECT * FROM c WHERE c.jd_id = @jd_id"
        parameters = [{"name": "@jd_id", "value": jd_id}]
        items = list(resume_container.query_items(
            query=query,
            parameters=parameters,
            enable_cross_partition_query=True
        ))
        for item in items:
            if isinstance(item.get("metadata"), str):
                item["metadata"] = json.loads(item["metadata"])
        return items
    except Exception as e:
        print(f"Error getting resumes by JD {jd_id}: {str(e)}")
        return []


def get_candidate_details_from_resume(resume: Dict[str, Any]) -> Dict[str, Any]:
    try:
        metadata = resume.get("metadata", {})
        if isinstance(metadata, str):
            metadata = json.loads(metadata)
        
        extracted_data = metadata.get("extracted_data", {})
        contact = extracted_data.get("contact", {})
        
        name = contact.get("name") or extracted_data.get("candidate_name") or resume.get("id", "Unknown")
        
        email = contact.get("email")
        phone = contact.get("phone")
        location = contact.get("location")
        
        return {
            "id": resume.get("id"),
            "name": name,
            "email": email,
            "phone": phone,
            "location": location,
            "resume_uploaded_at": resume.get("resume_uploaded_at"),
            "interview_scheduled_at": resume.get("interview_scheduled_at"),
            "interview_taken_at": resume.get("interview_taken_at"),
        }
    except Exception as e:
        return {
            "id": resume.get("id", "Unknown"),
            "name": resume.get("id", "Unknown"),
            "email": None,
            "phone": None,
            "location": None,
            "resume_uploaded_at": resume.get("resume_uploaded_at"),
            "interview_scheduled_at": resume.get("interview_scheduled_at"),
            "interview_taken_at": resume.get("interview_taken_at"),
        }


def get_resumes_grouped_by_state_for_jd(jd_id: str) -> Dict[str, Any]:
    all_resumes = get_resumes_by_jd(jd_id)
    grouped = {
        "screening": [],
        "scheduled": [],
        "completed": []
    }
    for resume in all_resumes:
        state = resume.get("state", "unknown")

        if state == "completed":
            evaluation = get_evaluation(resume["id"])
            if not evaluation:
                print(f"Skipping completed resume {resume['id']} - no evaluation found")
                continue
            overall_score = evaluation.get("overall_score", 0) or 0
            hiring_recommendation = get_hiring_recommendation(float(overall_score))

            if state in grouped:
                candidate_details = get_candidate_details_from_resume(resume)
                candidate_details["evaluation_score"] = round(float(overall_score), 2)
                candidate_details["hiring_recommendation"] = hiring_recommendation
                grouped[state].append(candidate_details)
            continue

        if state in grouped:
            candidate_details = get_candidate_details_from_resume(resume)
            grouped[state].append(candidate_details)

    return grouped

def get_resumes_by_state(state: str) -> List[Dict[str, Any]]:
    try:
        query = "SELECT * FROM c WHERE c.state = @state"
        parameters = [{"name": "@state", "value": state}]
        items = list(resume_container.query_items(
            query=query,
            parameters=parameters,
            enable_cross_partition_query=True
        ))
        for item in items:
            if isinstance(item.get("metadata"), str):
                item["metadata"] = json.loads(item["metadata"])
        return items
    except Exception as e:
        print(f"Error getting resumes by state {state}: {str(e)}")
        return []

def get_resumes_for_evaluation() -> List[Dict[str, Any]]:
    try:
        query = (
            "SELECT * FROM c WHERE "
            "(c.state = @state AND "
            "(NOT IS_DEFINED(c.rejected_at) OR IS_NULL(c.rejected_at))) "
            "OR c.rejected_stage = @rejected_stage"
        )
        parameters = [
            {"name": "@state", "value": "completed"},
            {"name": "@rejected_stage", "value": "completed"},
        ]
        items = list(resume_container.query_items(
            query=query,
            parameters=parameters,
            enable_cross_partition_query=True
        ))
        for item in items:
            if isinstance(item.get("metadata"), str):
                item["metadata"] = json.loads(item["metadata"])
        return items
    except Exception as e:
        print(f"Error getting evaluation list resumes: {str(e)}")
        return []


def get_hiring_recommendation(overall_score: float) -> str:
    if overall_score >= 81:
        return "Strongly Recommended"
    elif overall_score >= 61:
        return "Recommended"
    elif overall_score >= 41:
        return "Moderate Fit"
    else:
        return "Not Recommended"


def update_resume_state(resume_id: str, new_state: str, interview_link: str = None):
    try:
        resume = get_resume(resume_id)
        if not resume:
            raise ValueError(f"Resume {resume_id} not found")
        
        document = {
            "id": resume_id,
            "metadata": resume.get("metadata"),
            "state": new_state,
            "jd_id": resume.get("jd_id"),
            "avatar": {**DEFAULT_AVATAR, **(resume.get("avatar") if isinstance(resume.get("avatar"), dict) else {})},
            "resume_uploaded_at": resume.get("resume_uploaded_at"),
            "interview_scheduled_at": (
                datetime.now(timezone.utc).isoformat()
                if new_state == "scheduled"
                else resume.get("interview_scheduled_at")
            ),
            "interview_taken_at": resume.get("interview_taken_at"),
        }
        
        if interview_link is not None:
            document["interview_link"] = interview_link.strip() if interview_link.strip() else None
        else:
            document["interview_link"] = resume.get("interview_link")
        
        resume_container.upsert_item(document)
        
        return {
            "id": resume_id,
            "state": document["state"],
            "interview_link": document.get("interview_link"),
            "jd_id": document.get("jd_id")
        }
    except Exception as e:
        print(f"Error updating resume state for {resume_id}: {str(e)}")
        raise


def delete_from_screening(jd_id: str, resume_id: str):
    try:
        screening = get_screening_results(jd_id)
        if not screening:
            return
        
        screened_resumes = screening.get("screened_resumes", [])
        updated_resumes = [r for r in screened_resumes if r.get("resume_id") != resume_id]
        
        if len(updated_resumes) != len(screened_resumes):
            save_screening_results(jd_id, updated_resumes)
    except Exception as e:
        print(f"Error deleting from screening: {str(e)}")


def update_resumes_state_bulk(resume_ids: List[str], new_state: str) -> Dict[str, Any]:
    success_count = 0
    failed_ids = []
    
    for resume_id in resume_ids:
        try:
            resume = get_resume(resume_id)
            if not resume:
                failed_ids.append({"id": resume_id, "reason": "Resume not found"})
                continue
            
            document = {
                "id": resume_id,
                "metadata": resume.get("metadata"),
                "state": new_state,
                "interview_link": resume.get("interview_link"),
                "jd_id": resume.get("jd_id"),
                "avatar": {**DEFAULT_AVATAR, **(resume.get("avatar") if isinstance(resume.get("avatar"), dict) else {})},
                "resume_uploaded_at": resume.get("resume_uploaded_at"),
                "interview_scheduled_at": resume.get("interview_scheduled_at"),
                "interview_taken_at": resume.get("interview_taken_at"),
            }
            resume_container.upsert_item(document)
            success_count += 1
        except Exception as e:
            failed_ids.append({"id": resume_id, "reason": str(e)})
    
    return {
        "success_count": success_count,
        "failed_count": len(failed_ids),
        "failed_ids": failed_ids
    }


REJECT_STAGE_BY_PIPELINE = {
    "review": "screening",
    "scheduled": "scheduled",
    "interviewed": "completed",
    "hired": "completed",
}


def reject_resume(resume_id: str, reason: Optional[str], rejected_by: Optional[str]) -> bool:
    from services.pipeline_stage import get_pipeline_stage

    resume = get_resume(resume_id, raise_on_error=True)
    if not resume:
        return False

    stage = get_pipeline_stage(resume)
    if stage == "rejected":
        return False

    patch_operations = [
        {"op": "set", "path": "/rejected_at", "value": datetime.now(timezone.utc).isoformat()},
        {"op": "set", "path": "/rejected_stage", "value": REJECT_STAGE_BY_PIPELINE.get(stage, "screening")},
        {"op": "set", "path": "/reject_reason", "value": reason},
        {"op": "set", "path": "/rejected_by", "value": rejected_by},
    ]
    if stage == "hired":
        patch_operations.extend([
            {"op": "set", "path": "/final_decision", "value": None},
            {"op": "set", "path": "/decision_at", "value": None},
            {"op": "set", "path": "/decision_by", "value": None},
        ])

    try:
        resume_container.patch_item(
            item=resume_id,
            partition_key=resume_id,
            patch_operations=patch_operations,
        )
        return True
    except Exception as e:
        print(f"Error rejecting resume {resume_id}: {str(e)}")
        raise


def undo_reject_resume(resume_id: str) -> str:
    resume = get_resume(resume_id, raise_on_error=True)
    if not resume:
        return "not_found"
    if not resume.get("rejected_at"):
        return "not_rejected"

    try:
        resume_container.patch_item(
            item=resume_id,
            partition_key=resume_id,
            patch_operations=[
                {"op": "set", "path": "/rejected_at", "value": None},
                {"op": "set", "path": "/rejected_stage", "value": None},
                {"op": "set", "path": "/reject_reason", "value": None},
                {"op": "set", "path": "/rejected_by", "value": None},
            ],
        )
        return "ok"
    except Exception as e:
        print(f"Error undoing reject for resume {resume_id}: {str(e)}")
        raise


def hire_resume(resume_id: str, decision_by: Optional[str]) -> str:
    resume = get_resume(resume_id, raise_on_error=True)
    if not resume:
        return "not_found"
    if resume.get("rejected_at") or resume.get("state") == "rejected":
        return "rejected"
    if resume.get("state") != "completed":
        return "not_completed"
    if not get_evaluation(resume_id):
        return "no_evaluation"

    try:
        resume_container.patch_item(
            item=resume_id,
            partition_key=resume_id,
            patch_operations=[
                {"op": "set", "path": "/final_decision", "value": "hired"},
                {"op": "set", "path": "/decision_at", "value": datetime.now(timezone.utc).isoformat()},
                {"op": "set", "path": "/decision_by", "value": decision_by},
            ],
        )
        return "ok"
    except Exception as e:
        print(f"Error hiring resume {resume_id}: {str(e)}")
        raise


def undo_hire_resume(resume_id: str) -> str:
    resume = get_resume(resume_id, raise_on_error=True)
    if not resume:
        return "not_found"

    try:
        resume_container.patch_item(
            item=resume_id,
            partition_key=resume_id,
            patch_operations=[
                {"op": "set", "path": "/final_decision", "value": None},
                {"op": "set", "path": "/decision_at", "value": None},
                {"op": "set", "path": "/decision_by", "value": None},
            ],
        )
        return "ok"
    except Exception as e:
        print(f"Error undoing hire for resume {resume_id}: {str(e)}")
        raise


def delete_resume(resume_id: str):
    try:
        resume = get_resume(resume_id)
        jd_id = resume.get("jd_id") if resume else None
        
        resume_container.delete_item(item=resume_id, partition_key=resume_id)
        delete_evaluation(resume_id)
        
        if jd_id:
            delete_screening_results(jd_id)
        
        return True
    except exceptions.CosmosResourceNotFoundError:
        return False
    except Exception as e:
        print(f"Error deleting resume: {str(e)}")
        raise


def list_resumes() -> List[Dict[str, Any]]:
    try:
        items = list(resume_container.query_items(
            query="SELECT * FROM c",
            enable_cross_partition_query=True
        ))
        for item in items:
            if isinstance(item.get("metadata"), str):
                item["metadata"] = json.loads(item["metadata"])
        return items
    except Exception as e:
        print(f"Error listing resumes: {str(e)}")
        return []


def backfill_resume_avatars() -> int:
    updated_count = 0
    for resume in list_resumes():
        resume_id = resume.get("id")
        if not resume_id:
            continue

        stored_avatar = resume.get("avatar")
        avatar = {
            **DEFAULT_AVATAR,
            **(stored_avatar if isinstance(stored_avatar, dict) else {}),
        }
        if stored_avatar == avatar:
            continue

        try:
            resume_container.patch_item(
                item=resume_id,
                partition_key=resume_id,
                patch_operations=[{"op": "set", "path": "/avatar", "value": avatar}],
            )
            updated_count += 1
        except Exception as e:
            print(f"Error backfilling avatar for resume {resume_id}: {str(e)}")

    return updated_count


def delete_all_resumes() -> int:
    try:
        items = list_resumes()
        
        for item in items:
            try:
                resume_container.delete_item(item=item["id"], partition_key=item["id"])
                delete_evaluation(item["id"])
                print(f"Deleted resume: {item['id']}")
            except Exception as e:
                print(f"Error deleting resume {item['id']}: {str(e)}")
        
        deleted_screening = delete_all_screening_results()
        
        return len(items)
    except Exception as e:
        print(f"Error deleting all resumes: {str(e)}")
        return 0

def delete_all_screening_results() -> int:
    try:
        items = list(screening_container.query_items(
            query="SELECT * FROM c",
            enable_cross_partition_query=True
        ))
        for item in items:
            try:
                screening_container.delete_item(item=item["id"], partition_key=item["jd_id"])
            except Exception as e:
                print(f"Error deleting screening result {item['id']}: {str(e)}")
        print(f"Deleted {len(items)} screening results")
        return len(items)
    except Exception as e:
        print(f"Error deleting all screening results: {str(e)}")
        return 0

def create_jd(
    jd_id: str,
    metadata: Dict[str, Any],
    recruiter_comments: str = None,
    jd_uploaded_at: Optional[str] = None,
):
    document = {
        "id": jd_id,
        "metadata": json.dumps(metadata) if isinstance(metadata, dict) else metadata,
        "recruiter_comments": recruiter_comments,
        "jd_uploaded_at": jd_uploaded_at,
    }
    jd_container.upsert_item(document)
    return document


def get_jd(jd_id: str) -> Optional[Dict[str, Any]]:
    try:
        item = jd_container.read_item(item=jd_id, partition_key=jd_id)
        if isinstance(item.get("metadata"), str):
            item["metadata"] = json.loads(item["metadata"])
        return item
    except exceptions.CosmosResourceNotFoundError:
        return None
    except Exception as e:
        print(f"Error getting JD: {str(e)}")
        return None


def delete_jd(jd_id: str):
    try:
        jd_container.delete_item(item=jd_id, partition_key=jd_id)
        return True
    except exceptions.CosmosResourceNotFoundError:
        return False
    except Exception as e:
        print(f"Error deleting JD: {str(e)}")
        raise


def list_jds() -> List[Dict[str, Any]]:
    try:
        items = list(jd_container.query_items(
            query="SELECT * FROM c",
            enable_cross_partition_query=True
        ))
        for item in items:
            if isinstance(item.get("metadata"), str):
                item["metadata"] = json.loads(item["metadata"])
        return items
    except Exception as e:
        print(f"Error listing JDs: {str(e)}")
        return []


def delete_all_jds() -> int:
    try:
        items = list_jds()
        for item in items:
            try:
                jd_container.delete_item(item=item["id"], partition_key=item["id"])
            except Exception as e:
                print(f"Error deleting JD: {str(e)}")
        return len(items)
    except Exception as e:
        print(f"Error deleting all JDs: {str(e)}")
        return 0


def save_evaluation(resume_id: str, evaluation: Dict[str, Any]) -> bool:
    try:
        document = {
            "id": resume_id,
            "resume_id": resume_id,
            "evaluation": evaluation,
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat()
        }
        evaluations_container.upsert_item(document)
        return True
    except Exception as e:
        print(f"Error saving evaluation: {str(e)}")
        return False


def get_evaluation(resume_id: str) -> Optional[Dict[str, Any]]:
    containers_to_search = [evaluations_container]
    if COSMOS_EVALUATIONS_CONTAINER != "evaluations":
        containers_to_search.append(
            client.get_database_client(COSMOS_DB).get_container_client("evaluations")
        )

    for container in containers_to_search:
        try:
            item = container.read_item(item=resume_id, partition_key=resume_id)
            return item.get("evaluation")
        except exceptions.CosmosResourceNotFoundError:
            try:
                query = "SELECT * FROM c WHERE c.id = @id OR c.resume_id = @resume_id"
                params = [
                    {"name": "@id", "value": resume_id},
                    {"name": "@resume_id", "value": resume_id}
                ]
                items = list(container.query_items(
                    query=query,
                    parameters=params,
                    enable_cross_partition_query=True
                ))
                if items:
                    return items[0].get("evaluation")
            except Exception as e:
                print(f"Fallback query failed for evaluation {resume_id}: {str(e)}")
        except Exception as e:
            print(f"Error getting evaluation: {str(e)}")
            return None
    return None

def delete_evaluation(resume_id: str) -> bool:
    try:
        evaluations_container.delete_item(item=resume_id, partition_key=resume_id)
        return True
    except exceptions.CosmosResourceNotFoundError:
        return False
    except Exception as e:
        print(f"Error deleting evaluation: {str(e)}")
        return False


def save_screening_results(jd_id: str, screened_resumes: List[Dict[str, Any]]):
    global COSMOS_OPERATION_COUNT
    COSMOS_OPERATION_COUNT += 1
    try:
        document = {
            "id": jd_id,
            "jd_id": jd_id,
            "screened_resumes": screened_resumes,
            "last_updated": datetime.now().isoformat(),
            "total_screened": len(screened_resumes)
        }
        screening_container.upsert_item(document)
        return document
    except Exception as e:
        print(f"Error saving screening results: {str(e)}")
        raise


def get_screening_results(jd_id: str) -> Optional[Dict[str, Any]]:
    try:
        return screening_container.read_item(item=jd_id, partition_key=jd_id)
    except exceptions.CosmosResourceNotFoundError:
        return None
    except Exception as e:
        print(f"Error getting screening results: {str(e)}")
        return None


def update_screening_results(jd_id: str, new_resumes: List[Dict[str, Any]]):
    global COSMOS_OPERATION_COUNT
    COSMOS_OPERATION_COUNT += 1
    try:
        existing = get_screening_results(jd_id)
        if existing:
            existing_resumes = {r["resume_id"]: r for r in existing.get("screened_resumes", [])}
            for resume in new_resumes:
                existing_resumes[resume["resume_id"]] = resume
            merged_resumes = list(existing_resumes.values())
            return save_screening_results(jd_id, merged_resumes)
        else:
            return save_screening_results(jd_id, new_resumes)
    except Exception as e:
        print(f"Error updating screening results: {str(e)}")
        raise


def delete_screening_results(jd_id: str):
    try:
        screening_container.delete_item(item=jd_id, partition_key=jd_id)
        return True
    except exceptions.CosmosResourceNotFoundError:
        return False
    except Exception as e:
        print(f"Error deleting screening results: {str(e)}")
        raise


def get_active_session_count() -> int:
    try:
        timeout_time = datetime.utcnow() - timedelta(minutes=SESSION_TIMEOUT_MINUTES)
        query = "SELECT VALUE COUNT(1) FROM c WHERE c.is_active = true AND c.last_active > @timeout"
        parameters = [{"name": "@timeout", "value": timeout_time.isoformat()}]
        result = list(user_container.query_items(
            query=query,
            parameters=parameters,
            enable_cross_partition_query=True
        ))
        return result[0] if result else 0
    except Exception as e:
        print(f"Error getting active session count: {str(e)}")
        return 0


def set_user_active(username: str, is_active: bool):
    try:
        user = get_user(username)
        if user:
            user["is_active"] = is_active
            user["last_active"] = datetime.utcnow().isoformat()
            user_container.upsert_item(user)
    except Exception as e:
        print(f"Error setting user active: {str(e)}")


def update_user_last_active(username: str):
    try:
        user = get_user(username)
        if user and user.get("is_active"):
            user["last_active"] = datetime.utcnow().isoformat()
            user_container.upsert_item(user)
    except Exception as e:
        print(f"Error updating last active: {str(e)}")


def cleanup_expired_sessions() -> int:
    try:
        timeout_time = datetime.utcnow() - timedelta(minutes=SESSION_TIMEOUT_MINUTES)
        query = "SELECT * FROM c WHERE c.is_active = true AND c.last_active < @timeout"
        parameters = [{"name": "@timeout", "value": timeout_time.isoformat()}]
        expired_users = list(user_container.query_items(
            query=query,
            parameters=parameters,
            enable_cross_partition_query=True
        ))
        
        for user in expired_users:
            user["is_active"] = False
            user_container.upsert_item(user)
        
        return len(expired_users)
    except Exception as e:
        print(f"Error cleaning expired sessions: {str(e)}")
        return 0


def get_active_users() -> List[str]:
    try:
        timeout_time = datetime.utcnow() - timedelta(minutes=SESSION_TIMEOUT_MINUTES)
        query = "SELECT c.username FROM c WHERE c.is_active = true AND c.last_active > @timeout"
        parameters = [{"name": "@timeout", "value": timeout_time.isoformat()}]
        items = list(user_container.query_items(
            query=query,
            parameters=parameters,
            enable_cross_partition_query=True
        ))
        return [item["username"] for item in items]
    except Exception as e:
        print(f"Error getting active users: {str(e)}")
        return []
