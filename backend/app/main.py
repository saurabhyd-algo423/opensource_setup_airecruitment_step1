from fastapi import FastAPI, UploadFile, File, Depends, HTTPException, Response, WebSocket, WebSocketDisconnect, Form
from fastapi.responses import Response
import io
import zipfile
import os
import uuid
import json
import asyncio
import re
import secrets
import logging
import traceback
import unicodedata
from typing import List, Optional, Dict, Any, Tuple

logger = logging.getLogger(__name__)
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
from fastapi import Request
from jose import JWTError, jwt
from services.excel_service import excel_export_service
from config import MAX_ACTIVE_SESSIONS, SESSION_TIMEOUT_MINUTES
from auth import create_access_token, verify_token, require_admin, JWT_SECRET_KEY, JWT_ALGORITHM
from config import AVATAR_MAPPING, DEFAULT_AVATAR_CHARACTER, BASE_URL, INTERVIEW_PATH_PREFIX
from services import blob_service
from services import select_resume
from services import openai_service
from services.cosmos_service import (
    get_user, verify_password, create_user, list_users, delete_user, update_token_version,
    create_resume, get_resume as get_resume_cosmos, delete_resume as delete_resume_cosmos,
    list_resumes as list_resumes_cosmos, delete_all_resumes as delete_all_resumes_cosmos,
    update_resume_state, update_resume_avatar, delete_from_screening, update_resumes_state_bulk,
    update_screened_resume_avatar,
    create_jd, get_jd as get_jd_cosmos, delete_jd as delete_jd_cosmos,
    list_jds as list_jds_cosmos, delete_all_jds as delete_all_jds_cosmos,
    get_resumes_by_jd, get_resumes_by_state,
    get_screening_results, update_screening_results, get_active_session_count, 
    set_user_active, update_user_last_active, cleanup_expired_sessions, get_active_users,
    get_evaluation, delete_all_screening_results,
    set_resume_event_date_if_missing,
    get_resumes_grouped_by_state_for_jd 
)
from services.document_intelligence import extract_text_from_document_async
from services.openai_service import resume_extractor
from models.task_models import TaskResponse, ProcessingStage, DeleteAllResponse
from services.task_manager import task_manager
import mimetypes
from spa import setup_spa_serving

RESUME_EVENT_DATE_FIELDS = (
    "resume_uploaded_at",
    "interview_scheduled_at",
    "interview_taken_at",
)

_resume_upload_locks: Dict[str, asyncio.Lock] = {}


def _normalize_candidate_name(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    decomposed = unicodedata.normalize("NFKD", value).casefold()
    without_marks = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join("".join(char if char.isalnum() else " " for char in without_marks).split())


def _candidate_name_from_metadata(metadata: Any) -> str:
    if isinstance(metadata, str):
        try:
            metadata = json.loads(metadata)
        except json.JSONDecodeError:
            return ""
    if not isinstance(metadata, dict):
        return ""

    extracted_data = metadata.get("extracted_data")
    if not isinstance(extracted_data, dict):
        extracted_data = {}
    contact = extracted_data.get("contact", metadata.get("contact", {}))
    if not isinstance(contact, dict):
        contact = {}

    return (
        metadata.get("candidate_name")
        or contact.get("name")
        or extracted_data.get("candidate_name")
        or metadata.get("name")
        or ""
    )


def _resume_event_dates(
    resume: Optional[Dict[str, Any]],
    resume_filename: Optional[str] = None,
) -> Dict[str, Optional[str]]:
    dates = {field: resume.get(field) if resume else None for field in RESUME_EVENT_DATE_FIELDS}
    if resume and not dates["resume_uploaded_at"] and resume_filename:
        uploaded_at = blob_service.get_resume_blob_upload_time(resume_filename)
        if uploaded_at:
            dates["resume_uploaded_at"] = uploaded_at
            set_resume_event_date_if_missing(resume["id"], "resume_uploaded_at", uploaded_at)
    return dates


def _backfill_resume_event_dates() -> None:
    try:
        resumes = list_resumes_cosmos()
        resume_filenames = {
            os.path.splitext(filename)[0]: filename
            for filename in blob_service.list_resume_files()
        }

        for resume in resumes:
            resume_id = resume.get("id")
            if not resume_id:
                continue

            if not resume.get("resume_uploaded_at"):
                filename = resume_filenames.get(resume_id)
                uploaded_at = (
                    blob_service.get_resume_blob_upload_time(filename)
                    if filename else None
                )
                set_resume_event_date_if_missing(resume_id, "resume_uploaded_at", uploaded_at)

            if "interview_scheduled_at" not in resume:
                set_resume_event_date_if_missing(resume_id, "interview_scheduled_at", None)

            if not resume.get("interview_taken_at"):
                interview_taken_at = None
                if resume.get("state") == "completed":
                    interview_taken_at = blob_service.get_interview_transcript_timestamp(resume_id)
                set_resume_event_date_if_missing(resume_id, "interview_taken_at", interview_taken_at)
    except Exception as e:
        print(f"Error backfilling resume event dates: {str(e)}")


app = FastAPI()
app.background_tasks = set()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)


@app.middleware("http")
async def update_last_active_middleware(request: Request, call_next):
    skip_paths = ["/login", "/logout", "/docs", "/openapi.json", "/active-sessions"]
    if request.url.path not in skip_paths:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            try:
                token = auth_header.replace("Bearer ", "")
                payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
                username = payload.get("sub")
                if username:
                    update_user_last_active(username)
            except JWTError:
                pass  # Only catch JWT errors
    return await call_next(request)


@app.on_event("startup")
async def startup_event():
    backfill_task = asyncio.create_task(asyncio.to_thread(_backfill_resume_event_dates))
    app.background_tasks.add(backfill_task)
    backfill_task.add_done_callback(app.background_tasks.discard)

    async def periodic_cleanup():
        while True:
            await asyncio.sleep(60)
            try:
                count = cleanup_expired_sessions()
                if count > 0:
                    print(f"Cleaned up {count} expired sessions")
            except Exception as e:
                print(f"Session cleanup error (non-critical): {e}")
    asyncio.create_task(periodic_cleanup())


class RegisterRequest(BaseModel):
    username: str
    password: str
    role: str = "viewer"


class LoginRequest(BaseModel):
    username: str
    password: str


class SetAvatarRequest(BaseModel):
    avatar_character: str


class RejectCandidatesRequest(BaseModel):
    resume_ids: List[str]


class InterviewResponse(BaseModel):
    resume_id: str
    state: str
    interview_link: Optional[str] = None
    message: str


@app.post("/register")
def register(request: RegisterRequest, user=Depends(require_admin)):
    if request.role not in {"admin", "viewer"}:
        raise HTTPException(status_code=400, detail="Role must be admin or viewer")
    existing_user = get_user(request.username)
    if existing_user:
        raise HTTPException(status_code=400, detail="User already exists")
    create_user(request.username, request.password, request.role)
    return {"message": "User registered successfully"}


@app.post("/login")
def login(request: LoginRequest):
    user = get_user(request.username)
    if not user or not verify_password(request.password, user["password"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    active_count = get_active_session_count()
    if active_count >= MAX_ACTIVE_SESSIONS:
        raise HTTPException(status_code=429, detail=f"Maximum {MAX_ACTIVE_SESSIONS} concurrent users allowed")
    
    set_user_active(user["username"], True)
    role = user.get("role", "viewer")
    access_token = create_access_token(data={"sub": user["username"], "role": role})
    
    return {"access_token": access_token, "token_type": "bearer", "role": role, "username": user["username"]}


@app.get("/users")
def get_users(user=Depends(require_admin)):
    return {"users": list_users()}


@app.delete("/users/{username}")
def remove_user(username: str, user=Depends(require_admin)):
    if username == "admin":
        raise HTTPException(status_code=400, detail="The admin user cannot be deleted")
    if not delete_user(username):
        raise HTTPException(status_code=404, detail="User not found")
    return {"message": f"User '{username}' deleted successfully"}


@app.post("/logout")
def logout(user=Depends(verify_token)):
    username = user.get("username")
    set_user_active(username, False)
    return {"message": "Logged out successfully"}


@app.get("/active-sessions")
def get_active_sessions(user=Depends(verify_token)):
    return {
        "active_count": get_active_session_count(),
        "active_users": get_active_users(),
        "max_allowed": MAX_ACTIVE_SESSIONS,
        "timeout_minutes": SESSION_TIMEOUT_MINUTES
    }


@app.websocket("/ws/task/{task_id}")
async def websocket_task_updates(websocket: WebSocket, task_id: str):
    await websocket.accept()
    await task_manager.register_websocket(task_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass


def is_zip_file(filename: str) -> bool:
    return filename.lower().endswith('.zip')


async def extract_files_from_upload(file: UploadFile) -> List[Tuple[bytes, str]]:
    file_bytes = await file.read()
    filename = file.filename
    if is_zip_file(filename):
        return blob_service.extract_zip_file(file_bytes)
    return [(file_bytes, filename)]


async def process_resume_file(file_bytes: bytes, filename: str, task_id: str, file_id: str, jd_id: str = None):
    try:
        await task_manager.update_progress(task_id, file_id, ProcessingStage.TEXT_EXTRACTION, 25)
        text = await extract_text_from_document_async(file_bytes, filename)
        if not text:
            raise Exception("Could not extract text from document")
        
        await task_manager.update_progress(task_id, file_id, ProcessingStage.METADATA_EXTRACTION, 50)
        structured_response = await resume_extractor.extract_structured_data_async(text, filename)
        structured_response["raw_text"] = text
        
        candidate_name = (
            structured_response.get("candidate_name")
            or (structured_response.get("contact") or {}).get("name", "")
        )
        candidate_name_normalized = _normalize_candidate_name(candidate_name)
        upload_lock = _resume_upload_locks.setdefault(jd_id or "", asyncio.Lock())

        async with upload_lock:
            if jd_id and candidate_name_normalized:
                existing_resumes = get_resumes_by_jd(jd_id)
                for existing_resume in existing_resumes:
                    existing_name = _normalize_candidate_name(
                        _candidate_name_from_metadata(existing_resume.get("metadata"))
                    )
                    if existing_name == candidate_name_normalized:
                        error = f"Duplicate resume: Candidate '{candidate_name}' already exists for this JD"
                        await task_manager.update_progress(
                            task_id,
                            file_id,
                            ProcessingStage.FAILED,
                            0,
                            error=error,
                        )
                        return {"success": False, "error": error, "duplicate": True}

            file_uuid = str(uuid.uuid4())
            file_ext = os.path.splitext(filename)[1].lower()
            if candidate_name and candidate_name.strip():
                safe_name = re.sub(r'[^\w\s-]', '', candidate_name)
                safe_name = re.sub(r'[-\s]+', '_', safe_name)
                resume_filename = f"{safe_name}_{file_uuid}{file_ext}"
            else:
                resume_filename = f"{file_uuid}{file_ext}"

            await task_manager.update_progress(task_id, file_id, ProcessingStage.BLOB_UPLOAD, 75)
            await blob_service.upload_file_to_resume_async(file_bytes, resume_filename)

            document_id = resume_filename.replace(file_ext, "")
            resume_uploaded_at = blob_service.get_resume_blob_upload_time(resume_filename)
            create_resume(document_id, structured_response, jd_id, resume_uploaded_at)
            await task_manager.update_progress(
                task_id,
                file_id,
                ProcessingStage.COMPLETED,
                100,
                resume_id=document_id,
                jd_id=jd_id,
                jd_uploaded_at=resume_uploaded_at,
            )
        
        return {"success": True, "resume_id": document_id, "filename": resume_filename}
    except Exception as e:
        error_msg = str(e)
        logger.error(f"[process_resume_file] Failed processing {filename}: {error_msg}\n{traceback.format_exc()}")
        print(f"[process_resume_file] Failed processing {filename}: {error_msg}\n{traceback.format_exc()}", flush=True)
        await task_manager.update_progress(task_id, file_id, ProcessingStage.FAILED, 0, error=error_msg)
        return {"success": False, "error": error_msg}


@app.post("/upload-resumes")
async def upload_resumes(files: List[UploadFile] = File(...), jd_id: str = None, user=Depends(require_admin)):
    if jd_id:
        jd = get_jd_cosmos(jd_id)
        if not jd:
            raise HTTPException(status_code=404, detail=f"Job description not found")
    
    ALLOWED_EXTENSIONS = {'.pdf', '.doc', '.docx', '.zip'}
    all_file_contents = []
    filenames = []
    
    for file in files:
        file_ext = os.path.splitext(file.filename)[1].lower()
        if file_ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(status_code=400, detail=f"Only PDF, DOC, DOCX, and ZIP files allowed")
        
        extracted_files = await extract_files_from_upload(file)
        for file_bytes, extracted_filename in extracted_files:
            ext = os.path.splitext(extracted_filename)[1].lower()
            if ext in {'.pdf', '.doc', '.docx'}:
                all_file_contents.append((file_bytes, extracted_filename))
                filenames.append(extracted_filename)
    
    if not all_file_contents:
        raise HTTPException(status_code=400, detail="No valid files found to process")
    
    task_id = task_manager.create_task(len(all_file_contents))
    task_manager.update_file_names(task_id, filenames)
    task = asyncio.create_task(process_files_background(all_file_contents, task_id, jd_id))
    app.background_tasks.add(task)
    task.add_done_callback(app.background_tasks.discard)
    
    return TaskResponse(task_id=task_id, message="Resume upload started", total_files=len(all_file_contents))


async def process_files_background(file_contents: list, task_id: str, jd_id: str = None):
    task = task_manager.get_task_status(task_id)
    if not task:
        return
    
    tasks = []
    file_ids = []
    for i, (file_bytes, filename) in enumerate(file_contents):
        if i < len(task.files):
            file_id = task.files[i].file_id
            file_ids.append(file_id)
            tasks.append(process_resume_file(file_bytes, filename, task_id, file_id, jd_id))
    
    if not tasks:
        return
    
    results = await asyncio.gather(*tasks, return_exceptions=True)
    for i, result in enumerate(results):
        if isinstance(result, Exception):
            if i < len(file_ids):
                await task_manager.update_progress(task_id, file_ids[i], ProcessingStage.FAILED, 0, error=str(result))
    
    task_manager.cleanup_task(task_id)


@app.post("/upload-jds")
async def upload_jds(files: List[UploadFile] = File(...), recruiter_comments: Optional[str] = Form(None), user=Depends(require_admin)):
    ALLOWED_EXTENSIONS = {'.pdf', '.doc', '.docx', '.zip'}
    all_file_contents = []
    filenames = []
    
    for file in files:
        file_ext = os.path.splitext(file.filename)[1].lower()
        if file_ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(status_code=400, detail=f"Only PDF, DOC, DOCX, and ZIP files allowed")
        
        extracted_files = await extract_files_from_upload(file)
        for file_bytes, extracted_filename in extracted_files:
            ext = os.path.splitext(extracted_filename)[1].lower()
            if ext in {'.pdf', '.doc', '.docx'}:
                all_file_contents.append((file_bytes, extracted_filename))
                filenames.append(extracted_filename)
    
    if not all_file_contents:
        raise HTTPException(status_code=400, detail="No valid files found to process")
    
    task_id = task_manager.create_task(len(all_file_contents))
    task_manager.update_file_names(task_id, filenames)
    task = asyncio.create_task(process_jds_background(all_file_contents, task_id, recruiter_comments))
    app.background_tasks.add(task)
    task.add_done_callback(app.background_tasks.discard)
    
    return TaskResponse(task_id=task_id, message="Job description upload started", total_files=len(all_file_contents))


async def process_jds_background(file_contents: list, task_id: str, recruiter_comments: str = None):
    task = task_manager.get_task_status(task_id)
    if not task:
        return
    
    tasks = []
    for i, (file_bytes, filename) in enumerate(file_contents):
        if i < len(task.files):
            file_id = task.files[i].file_id
            tasks.append(process_jd_file(file_bytes, filename, task_id, file_id, recruiter_comments))
    
    if not tasks:
        return
    
    await asyncio.gather(*tasks, return_exceptions=True)
    
    async def cleanup():
        await asyncio.sleep(300)
        task_manager.cleanup_task(task_id)
    
    cleanup_task = asyncio.create_task(cleanup())
    app.background_tasks.add(cleanup_task)
    cleanup_task.add_done_callback(app.background_tasks.discard)


async def process_jd_file(file_bytes: bytes, filename: str, task_id: str, file_id: str, recruiter_comments: str = None):
    try:
        await task_manager.update_progress(task_id, file_id, ProcessingStage.TEXT_EXTRACTION, 33)
        text = await extract_text_from_document_async(file_bytes, filename)
        if not text:
            raise Exception("Could not extract text from document")
        
        await task_manager.update_progress(task_id, file_id, ProcessingStage.METADATA_EXTRACTION, 66)
        from services.openai_service import jd_extractor
        structured_response = await jd_extractor.extract_structured_data_async(text, filename)
        
        job_title = structured_response.get("title", "")
        
        # Check for duplicate job title
        if job_title and job_title.strip():
            existing_jds = list_jds_cosmos()
            job_title_normalized = job_title.strip().lower()
            
            # Check if a JD with the same title already exists
            for existing_jd in existing_jds:
                existing_metadata = existing_jd.get("metadata", {})
                if isinstance(existing_metadata, str):
                    existing_metadata = json.loads(existing_metadata)
                existing_job_title = existing_metadata.get("title", "").strip().lower()
                
                if existing_job_title == job_title_normalized:
                    # Duplicate found, skip upload
                    await task_manager.update_progress(
                        task_id,
                        file_id,
                        ProcessingStage.FAILED,
                        0,
                        error=f"Duplicate JD: Job title '{job_title}' already exists"
                    )
                    return {
                        "success": False, 
                        "error": f"Duplicate JD: Job title '{job_title}' already exists",
                        "duplicate": True
                    }
        
        file_uuid = str(uuid.uuid4())
        file_ext = os.path.splitext(filename)[1].lower()
        
        if job_title and job_title.strip():
            safe_title = re.sub(r'[^\w\s-]', '', job_title)
            safe_title = re.sub(r'[-\s]+', '_', safe_title)
            jd_filename = f"{safe_title}_{file_uuid}{file_ext}"
        else:
            jd_filename = f"{file_uuid}{file_ext}"
        
        await task_manager.update_progress(task_id, file_id, ProcessingStage.BLOB_UPLOAD, 100)
        await blob_service.upload_file_to_jd_async(file_bytes, jd_filename)
        jd_uploaded_at = blob_service.get_jd_blob_upload_time(jd_filename)
        
        document_id = jd_filename.replace(file_ext, "")
        create_jd(
            document_id,
            structured_response,
            recruiter_comments,
            None,
            jd_uploaded_at=jd_uploaded_at,
        )
        await task_manager.update_progress(task_id, file_id, ProcessingStage.COMPLETED, 100, resume_id=document_id)
        
        return {"success": True, "jd_id": document_id, "filename": jd_filename}
    except Exception as e:
        error_msg = str(e)
        logger.error(f"[process_jd_file] Failed processing {filename}: {error_msg}\n{traceback.format_exc()}")
        print(f"[process_jd_file] Failed processing {filename}: {error_msg}\n{traceback.format_exc()}", flush=True)
        await task_manager.update_progress(task_id, file_id, ProcessingStage.FAILED, 0, error=str(e))
        return {"success": False, "error": str(e)}


@app.post("/set-avatar/{resume_id}")
async def set_avatar(resume_id: str, request: SetAvatarRequest, user=Depends(require_admin)):
    resume = get_resume_cosmos(resume_id)
    if not resume:
        raise HTTPException(status_code=404, detail=f"Resume not found")
    
    avatar_character = request.avatar_character
    if avatar_character not in AVATAR_MAPPING:
        raise HTTPException(status_code=400, detail=f"Invalid avatar character")
    
    avatar_style = AVATAR_MAPPING[avatar_character]["AVATAR_STYLE"]
    tts_voice = AVATAR_MAPPING[avatar_character]["TTS_VOICE"]
    avatar_data = {"avatar_character": avatar_character, "avatar_style": avatar_style, "tts_voice": tts_voice}
    
    success = update_resume_avatar(resume_id, avatar_character, avatar_style, tts_voice)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to update avatar")
    
    jd_id = resume.get("jd_id")
    if jd_id:
        update_screened_resume_avatar(jd_id, resume_id, avatar_data)
    
    return {"resume_id": resume_id, **avatar_data, "message": "Avatar set successfully"}


def generate_interview_link(resume_id: str) -> str:
    unique_string = secrets.token_urlsafe(16)
    return f"{BASE_URL}{INTERVIEW_PATH_PREFIX}/{resume_id}/{unique_string}"


@app.post("/schedule-interview/{resume_id}", response_model=InterviewResponse)
async def schedule_interview(resume_id: str, user=Depends(require_admin)):
    resume = get_resume_cosmos(resume_id)
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")
    
    if resume.get("state") == "completed":
        raise HTTPException(status_code=400, detail="Interview already completed")
    if resume.get("state") == "rejected":
        raise HTTPException(status_code=400, detail="Cannot schedule interview for rejected candidate")
    
    interview_link = generate_interview_link(resume_id)
    new_state = "scheduled"
    result = update_resume_state(resume_id, new_state, interview_link)
    
    jd_id = resume.get("jd_id")
    if jd_id:
        delete_from_screening(jd_id, resume_id)
    
    return InterviewResponse(resume_id=resume_id, state=result["state"], interview_link=result.get("interview_link"), message="Interview scheduled successfully")



@app.post("/cancel-interview/{resume_id}", response_model=InterviewResponse)
async def cancel_interview(resume_id: str, user=Depends(require_admin)):
    resume = get_resume_cosmos(resume_id)
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")
    
    new_state = "screening"
    result = update_resume_state(resume_id, new_state, "")
    return InterviewResponse(resume_id=resume_id, state=result["state"], interview_link=result.get("interview_link"), message="Interview cancelled")


@app.post("/reject-candidates")
async def reject_candidates(request: RejectCandidatesRequest, user=Depends(require_admin)):
    if not request.resume_ids:
        raise HTTPException(status_code=400, detail="No resume IDs provided")
    
    new_state = "rejected"
    result = update_resumes_state_bulk(request.resume_ids, new_state)
    
    for resume_id in request.resume_ids:
        resume = get_resume_cosmos(resume_id)
        if resume:
            jd_id = resume.get("jd_id")
            if jd_id:
                delete_from_screening(jd_id, resume_id)
    
    return {
        "message": f"Successfully rejected {result['success_count']} candidates",
        "total_processed": len(request.resume_ids),
        "success_count": result["success_count"],
        "failed_count": result["failed_count"],
        "failed_ids": result["failed_ids"]
    }


@app.get("/task/{task_id}")
async def get_task_status(task_id: str, user=Depends(verify_token)):
    task = task_manager.get_task_status(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@app.get("/resume/{resume_id}")
def get_resume(resume_id: str, user=Depends(verify_token)):
    result = get_resume_cosmos(resume_id)
    try:
        filename = blob_service.get_resume_filename(resume_id)
        file_url = blob_service.generate_resume_sas_url(filename) if filename else None
    except Exception:
        file_url = None
    
    if result:
        return {
            "id": result["id"],
            "metadata": result.get("metadata", {}),
            "state": result.get("state", "unknown"),
            "interview_link": result.get("interview_link"),
            "jd_id": result.get("jd_id"),
            "avatar": result.get("avatar"),
            "file_url": file_url,
            "source": "cosmos"
        }
    
    if file_url:
        return {"id": resume_id, "metadata": {}, "state": "unknown", "interview_link": None, "jd_id": None, "avatar": None, "file_url": file_url, "source": "blob_only", "message": "Resume exists in blob but metadata not found"}
    
    raise HTTPException(status_code=404, detail="Resume not found")


def _sanitize_filename_part(text: str, default: str = "document") -> str:
    if not text:
        return default
    cleaned = re.sub(r'[\s_]+', '_', re.sub(r'[^\w\-]', '_', text.strip())).strip('_')
    return cleaned or default


@app.get("/resume/{resume_id}/download")
def download_resume(resume_id: str, user=Depends(verify_token)):
    resume = get_resume_cosmos(resume_id)
    try:
        filename = blob_service.get_resume_filename(resume_id)
        if not filename:
            raise HTTPException(status_code=404, detail="Resume file not found")
        file_bytes = blob_service.get_file_from_resume(filename)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=404, detail=f"Error reading resume file: {str(e)}")

    candidate_name = "Candidate"
    if resume:
        metadata = resume.get("metadata", {})
        extracted_data = metadata.get("extracted_data", {})
        candidate_name = (
            extracted_data.get("candidate_name")
            or extracted_data.get("contact", {}).get("name")
            or metadata.get("name")
            or "Candidate"
        )

    safe_name = _sanitize_filename_part(candidate_name, "Candidate")
    ext = os.path.splitext(filename)[1].lower() or ".pdf"
    download_filename = f"{safe_name}_Resume{ext}"
    media_type, _ = mimetypes.guess_type(filename)

    return Response(
        content=file_bytes,
        media_type=media_type or "application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{download_filename}"'}
    )


@app.get("/resumes/by-jd/{jd_id}")
def get_resumes_by_jd_endpoint(jd_id: str, user=Depends(verify_token)):
    jd = get_jd_cosmos(jd_id)
    if not jd:
        raise HTTPException(status_code=404, detail=f"Job description not found")
    
    resumes = get_resumes_by_jd(jd_id)
    result_resumes = []
    for resume in resumes:
        try:
            filename = blob_service.get_resume_filename(resume["id"])
            file_url = blob_service.generate_resume_sas_url(filename) if filename else None
        except Exception:
            file_url = None
        
        result_resumes.append({
            "id": resume["id"],
            "metadata": resume.get("metadata", {}),
            "state": resume.get("state", "unknown"),
            "interview_link": resume.get("interview_link"),
            "jd_id": resume.get("jd_id"),
            "avatar": resume.get("avatar"),
            **_resume_event_dates(resume, filename),
            "file_url": file_url,
            "source": "cosmos"
        })
    
    return {"jd_id": jd_id, "total_resumes": len(result_resumes), "resumes": result_resumes}


@app.get("/resumes/screening")
def get_screening_resumes(user=Depends(verify_token)):
    """Get all resumes in screening state (from screening cache + resumes container)"""
    try:
        screening_cache_map = {}
        all_jds = list_jds_cosmos()
        
        for jd in all_jds:
            jd_id = jd["id"]
            screening_results = get_screening_results(jd_id)
            if screening_results:
                for resume in screening_results.get("screened_resumes", []):
                    resume_id = resume.get("resume_id")
                    if resume_id:
                        screening_cache_map[resume_id] = resume
        
        resumes_container = get_resumes_by_state("screening")
        
        result_map = {}
        for resume in resumes_container:
            resume_id = resume["id"]
            filename = blob_service.get_resume_filename(resume_id)
            file_url = blob_service.generate_resume_sas_url(filename) if filename else None
            
            result_map[resume_id] = {
                "id": resume_id,
                "filename": filename,
                "metadata": resume.get("metadata", {}),
                "state": resume.get("state"),
                "interview_link": resume.get("interview_link"),
                "jd_id": resume.get("jd_id"),
                "avatar": resume.get("avatar"),
                **_resume_event_dates(resume),
                "file_url": file_url,
                "match_score": None,
                "match_details": None,
                "source": "resumes_container"
            }
        
        for resume_id, screening_data in screening_cache_map.items():
            filename = blob_service.get_resume_filename(resume_id)
            file_url = blob_service.generate_resume_sas_url(filename) if filename else None
            
            if resume_id in result_map:
                result_map[resume_id]["match_score"] = screening_data.get("match_score")
                result_map[resume_id]["match_details"] = screening_data.get("match_details")
                result_map[resume_id]["source"] = "screening_cache"
            else:
                result_map[resume_id] = {
                    "id": resume_id,
                    "filename": filename,
                    "metadata": {},
                    "state": "screening",
                    "interview_link": None,
                    "jd_id": screening_data.get("jd_id"),
                    "avatar": None,
                    **_resume_event_dates(None),
                    "file_url": file_url,
                    "match_score": screening_data.get("match_score"),
                    "match_details": screening_data.get("match_details"),
                    "source": "screening_cache_only"
                }
        
        return {"resumes": list(result_map.values()), "total": len(result_map)}
    except Exception as e:
        print(f"Error getting screening resumes: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error getting screening resumes: {str(e)}")


_JD_ID_UUID_SUFFIX_RE = re.compile(
    r'_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$', re.IGNORECASE
)
_BARE_UUID_RE = re.compile(
    r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$', re.IGNORECASE
)

def _jd_display_name(jd_id: str, jd_doc: Optional[Dict[str, Any]]) -> str:
    """
    Human-readable job role/title for a JD — no UUID.
    jd_id itself is stored as '{safe_title}_{uuid4}' (see process_jd_file),
    so this is the same name the JDs tab is built from, just with the
    trailing unique-id segment stripped off.
    Preference order: metadata.title (clean extracted title) -> jd_id with UUID removed.
    If the JD had no extractable title at all, jd_id is a bare UUID — return ""
    rather than leaking it into the candidate-facing email.
    """
    if jd_doc:
        title = (jd_doc.get("metadata", {}) or {}).get("title", "")
        if title and title.strip():
            return title.strip()
    cleaned = _JD_ID_UUID_SUFFIX_RE.sub("", jd_id or "")
    cleaned = cleaned.replace("_", " ").strip()
    if _BARE_UUID_RE.match(cleaned):
        return ""
    return cleaned


@app.get("/resumes/scheduled")
def get_scheduled_resumes(jd_id: Optional[str] = None, user=Depends(verify_token)):
    """Get all resumes with state 'scheduled'"""
    try:
        scheduled_resumes = get_resumes_by_state("scheduled")
        result = []
        jd_title_cache = {}  # avoid re-fetching the same JD for every resume
        jd_file_cache = {}
        for resume in scheduled_resumes:
            if jd_id and resume.get("jd_id") != jd_id:
                continue
            try:
                filename = blob_service.get_resume_filename(resume["id"])
                file_url = blob_service.generate_resume_sas_url(filename) if filename else None
            except Exception:
                file_url = None
            
            metadata = resume.get("metadata", {})
            extracted_data = metadata.get("extracted_data", {})
            candidate_name = extracted_data.get("candidate_name") or extracted_data.get("contact", {}).get("name", "Unknown")

            # ── Job role/title comes from the JD this resume was matched against ──
            resume_jd_id = resume.get("jd_id")
            job_role = ""
            jd_filename = ""
            if resume_jd_id:
                if resume_jd_id in jd_title_cache:
                    job_role = jd_title_cache[resume_jd_id]
                    jd_filename = jd_file_cache.get(resume_jd_id, "")
                else:
                    jd_doc = get_jd_cosmos(resume_jd_id)
                    job_role = _jd_display_name(resume_jd_id, jd_doc)
                    if not job_role:
                        if jd_doc:
                            job_role = (
                                (jd_doc.get("metadata", {}) or {}).get("name") or
                                (jd_doc.get("metadata", {}) or {}).get("title") or
                                resume_jd_id
                            )
                        else:
                            job_role = resume_jd_id
                    try:
                        jd_filename = blob_service.get_jd_filename(resume_jd_id) or ""
                    except Exception:
                        jd_filename = ""
                    jd_title_cache[resume_jd_id] = job_role
                    jd_file_cache[resume_jd_id] = jd_filename
            print(f"[ScheduledResumes] resume_id={resume['id']} jd_id={resume_jd_id!r} job_role={job_role!r}")

            result.append({
                "id": resume["id"],
                "filename": filename,
                "metadata": metadata,
                "candidate_name": candidate_name,
                "state": resume.get("state"),
                "interview_link": resume.get("interview_link"),
                "jd_id": resume.get("jd_id"),
                "job_role": job_role,
                "jd_name": job_role,
                "jd_filename": jd_filename,
                "avatar": resume.get("avatar"),
                **_resume_event_dates(resume),
                "file_url": file_url
            })
        return {"resumes": result, "total": len(result)}
    except Exception as e:
        print(f"Error getting scheduled resumes: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error getting scheduled resumes: {str(e)}")


@app.get("/resumes/completed")
def get_completed_resumes(jd_id: Optional[str] = None, user=Depends(verify_token)):
    try:
        completed_resumes = get_resumes_by_state("completed")
        result = []
        jd_title_cache = {}
        jd_file_cache = {}
        for resume in completed_resumes:
            if jd_id and resume.get("jd_id") != jd_id:
                continue
            try:
                filename = blob_service.get_resume_filename(resume["id"])
                file_url = blob_service.generate_resume_sas_url(filename) if filename else None
            except Exception:
                file_url = None

            metadata = resume.get("metadata", {})
            extracted_data = metadata.get("extracted_data", {})
            candidate_name = extracted_data.get("candidate_name") or extracted_data.get("contact", {}).get("name", "Unknown")
            evaluation = get_evaluation(resume["id"])

            # Skip resumes with no evaluation
            if not evaluation:
                print(f"Skipping completed resume {resume['id']} - no evaluation found")
                continue

            event_dates = _resume_event_dates(resume, filename)
            if not event_dates["interview_taken_at"]:
                interview_taken_at = blob_service.get_interview_transcript_timestamp(resume["id"])
                if interview_taken_at:
                    event_dates["interview_taken_at"] = interview_taken_at
                    set_resume_event_date_if_missing(
                        resume["id"],
                        "interview_taken_at",
                        interview_taken_at,
                    )

            if evaluation.get("pdf_blob_name"):
                pdf_blob_name = evaluation.get("pdf_blob_name")
                evaluation["pdf_blob_url"] = blob_service.generate_interview_sas_url(pdf_blob_name)

            resume_jd_id = resume.get("jd_id")
            jd_name = ""
            jd_filename = ""
            if resume_jd_id:
                if resume_jd_id in jd_title_cache:
                    jd_name = jd_title_cache[resume_jd_id]
                    jd_filename = jd_file_cache.get(resume_jd_id, "")
                else:
                    jd_doc = get_jd_cosmos(resume_jd_id)
                    jd_name = _jd_display_name(resume_jd_id, jd_doc)
                    if not jd_name:
                        if jd_doc:
                            jd_name = (
                                (jd_doc.get("metadata", {}) or {}).get("name") or
                                (jd_doc.get("metadata", {}) or {}).get("title") or
                                resume_jd_id
                            )
                        else:
                            jd_name = resume_jd_id
                    try:
                        jd_filename = blob_service.get_jd_filename(resume_jd_id) or ""
                    except Exception:
                        jd_filename = ""
                    jd_title_cache[resume_jd_id] = jd_name
                    jd_file_cache[resume_jd_id] = jd_filename

            result.append({
                "id": resume["id"],
                "filename": filename,
                "metadata": metadata,
                "candidate_name": candidate_name,
                "state": resume.get("state"),
                "interview_link": resume.get("interview_link"),
                "jd_id": resume.get("jd_id"),
                "jd_name": jd_name,
                "job_role": jd_name,
                "jd_filename": jd_filename,
                "evaluation": evaluation,
                "avatar": resume.get("avatar"),
                **event_dates,
                "file_url": file_url
            })
        return {"resumes": result, "total": len(result)}
    except Exception as e:
        print(f"Error getting completed resumes: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error getting completed resumes: {str(e)}")

@app.get("/evaluation/{resume_id}")
async def get_evaluation_endpoint(resume_id: str, user=Depends(verify_token)):
    resume = get_resume_cosmos(resume_id)
    if not resume:
        raise HTTPException(status_code=404, detail=f"Resume not found")
    
    evaluation = get_evaluation(resume_id)
    if not evaluation:
        raise HTTPException(status_code=404, detail=f"No evaluation found")
    
    return EvaluationResponse(success=True, resume_id=resume_id, evaluation=evaluation, error=None, processing_time_seconds=0)


@app.get("/interview-status/{resume_id}")
async def get_interview_status(resume_id: str, user=Depends(verify_token)):
    resume = get_resume_cosmos(resume_id)
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")
    return {"resume_id": resume_id, "state": resume.get("state", "unknown"), "interview_link": resume.get("interview_link")}


@app.get("/jd/{jd_id}")
def get_jd(jd_id: str, user=Depends(verify_token)):
    result = get_jd_cosmos(jd_id)
    try:
        filename = blob_service.get_jd_filename(jd_id)
        file_url = blob_service.generate_jd_sas_url(filename) if filename else None
    except Exception:
        file_url = None
    
    if result:
        return {"id": result["id"], "metadata": result.get("metadata", {}), "recruiter_comments": result.get("recruiter_comments"), "file_url": file_url, "source": "cosmos"}
    
    if file_url:
        return {"id": jd_id, "metadata": {}, "recruiter_comments": None, "file_url": file_url, "source": "blob_only", "message": "JD exists in blob but metadata not found"}
    
    raise HTTPException(status_code=404, detail="Job description not found")


@app.get("/jd/{jd_id}/download")
def download_jd(jd_id: str, user=Depends(verify_token)):
    jd = get_jd_cosmos(jd_id)
    try:
        filename = blob_service.get_jd_filename(jd_id)
        if not filename:
            raise HTTPException(status_code=404, detail="Job description file not found")
        file_bytes = blob_service.get_file_from_jd(filename)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=404, detail=f"Error reading JD file: {str(e)}")

    role = _jd_display_name(jd_id, jd) or (jd.get("metadata", {}) if jd else {}).get("title") or "Role"
    safe_role = _sanitize_filename_part(role, "Role")
    ext = os.path.splitext(filename)[1].lower() or ".pdf"
    download_filename = f"{safe_role}_JD{ext}"
    media_type, _ = mimetypes.guess_type(filename)

    return Response(
        content=file_bytes,
        media_type=media_type or "application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{download_filename}"'}
    )


@app.delete("/resume/{resume_id}")
def delete_resume(resume_id: str, user=Depends(require_admin)):
    errors = []
    cosmos_deleted = False
    blob_deleted = False
    cosmos_id = os.path.splitext(resume_id)[0]
    
    try:
        result = delete_resume_cosmos(cosmos_id)
        if result:
            cosmos_deleted = True
    except Exception as e:
        errors.append(f"Failed to delete from Cosmos DB: {str(e)}")
    
    try:
        blob_filename = blob_service.get_resume_filename(cosmos_id)
        if blob_filename:
            blob_service.delete_file_from_resume(blob_filename)
            blob_deleted = True
    except Exception as e:
        errors.append(f"Failed to delete from blob storage: {str(e)}")
    
    if cosmos_deleted and blob_deleted:
        return {"message": "Resume deleted successfully", "resume_id": cosmos_id}
    elif cosmos_deleted:
        return {"message": "Resume deleted from Cosmos DB but blob deletion failed", "resume_id": cosmos_id, "warnings": errors}
    elif blob_deleted:
        return {"message": "Resume deleted from blob storage but Cosmos DB deletion failed", "resume_id": cosmos_id, "warnings": errors}
    else:
        raise HTTPException(status_code=404, detail="Resume not found")


@app.delete("/jd/{jd_id}")
def delete_jd(jd_id: str, user=Depends(require_admin)):
    errors = []
    cosmos_deleted = False
    blob_deleted = False
    cosmos_id = os.path.splitext(jd_id)[0]
    
    try:
        result = delete_jd_cosmos(cosmos_id)
        if result:
            cosmos_deleted = True
    except Exception as e:
        errors.append(f"Failed to delete from Cosmos DB: {str(e)}")
    
    try:
        blob_filename = blob_service.get_jd_filename(cosmos_id)
        if blob_filename:
            blob_service.delete_file_from_jd(blob_filename)
            blob_deleted = True
    except Exception as e:
        errors.append(f"Failed to delete from blob storage: {str(e)}")
    
    if cosmos_deleted and blob_deleted:
        return {"message": "Job description deleted successfully", "jd_id": cosmos_id}
    elif cosmos_deleted:
        return {"message": "JD deleted from Cosmos DB but blob deletion failed", "jd_id": cosmos_id, "warnings": errors}
    elif blob_deleted:
        return {"message": "JD deleted from blob storage but Cosmos DB deletion failed", "jd_id": cosmos_id, "warnings": errors}
    else:
        raise HTTPException(status_code=404, detail="Job description not found")


@app.delete("/resumes", response_model=DeleteAllResponse)
def delete_all_resumes(user=Depends(require_admin)):
    from services.cosmos_service import delete_all_screening_results
    import os
    
    failed_items = []
    cosmos_resumes = []
    resume_files = []
    cosmos_deleted_count = 0
    blob_deleted_count = 0

    try:
        cosmos_resumes = list_resumes_cosmos()
        print(f"Found {len(cosmos_resumes)} resumes in Cosmos DB")
    except Exception as e:
        print(f"Error listing resumes: {str(e)}")

    try:
        resume_files = blob_service.list_resume_files()
        print(f"Found {len(resume_files)} files in blob storage")
    except Exception as e:
        print(f"Error listing blob files: {str(e)}")

    # Delete from Cosmos DB
    for resume in cosmos_resumes:
        try:
            delete_resume_cosmos(resume["id"])
            cosmos_deleted_count += 1
        except Exception as e:
            failed_items.append({"id": resume["id"], "reason": f"Cosmos DB deletion failed: {str(e)}"})

    # Delete from Blob Storage
    for filename in resume_files:
        try:
            blob_service.delete_file_from_resume(filename)
            blob_deleted_count += 1
        except Exception as e:
            resume_id = os.path.splitext(filename)[0]
            if not any(item["id"] == resume_id for item in failed_items):
                failed_items.append({"id": resume_id, "reason": f"Blob deletion failed: {str(e)}"})

    # Clear screening results cache
    try:
        screening_deleted = delete_all_screening_results()
        print(f"Cleared {screening_deleted} screening results")
    except Exception as e:
        print(f"Error clearing screening results: {str(e)}")
        failed_items.append({"id": "screening_container", "reason": f"Screening results deletion failed: {str(e)}"})

    deleted_count = len(cosmos_resumes) + len(resume_files) - len([f for f in failed_items if f.get("id") != "screening_container"])
    
    message = f"Successfully deleted {deleted_count} resumes (Cosmos: {cosmos_deleted_count}, Blob: {blob_deleted_count})"
    if screening_deleted > 0:
        message += f", Cleared {screening_deleted} screening results"
    
    return DeleteAllResponse(
        message=message,
        total_deleted=deleted_count,
        total_failed=len([f for f in failed_items if f.get("id") != "screening_container"]),
        failed_items=failed_items
    )

@app.delete("/jds", response_model=DeleteAllResponse)
def delete_all_jds(user=Depends(require_admin)):
    failed_items = []
    cosmos_jds = []
    jd_files = []
    
    try:
        cosmos_jds = list_jds_cosmos()
    except Exception as e:
        print(f"Error listing JDs: {str(e)}")
    
    try:
        jd_files = blob_service.list_jd_files()
    except Exception as e:
        print(f"Error listing JD files: {str(e)}")
    
    for jd in cosmos_jds:
        try:
            delete_jd_cosmos(jd["id"])
        except Exception as e:
            failed_items.append({"id": jd["id"], "reason": f"Cosmos DB deletion failed: {str(e)}"})
    
    for filename in jd_files:
        try:
            blob_service.delete_file_from_jd(filename)
        except Exception as e:
            jd_id = os.path.splitext(filename)[0]
            if not any(item["id"] == jd_id for item in failed_items):
                failed_items.append({"id": jd_id, "reason": f"Blob deletion failed: {str(e)}"})
    
    deleted_count = len([j["id"] for j in cosmos_jds]) + len(jd_files) - len(failed_items)
    return DeleteAllResponse(message=f"Deleted {deleted_count} JDs", total_deleted=deleted_count, total_failed=len(failed_items), failed_items=failed_items)

@app.get("/api/resumes")
# @app.get("/resumes")
def list_resumes(user=Depends(verify_token)):
    try:
        resumes = []
        processed_ids = set()
        
        cosmos_resumes = list_resumes_cosmos()
        for resume in cosmos_resumes:
            resume_id = resume["id"]
            processed_ids.add(resume_id)
            filename = blob_service.get_resume_filename(resume_id)
            file_url = blob_service.generate_resume_sas_url(filename) if filename else None
            resumes.append({
                "id": resume_id,
                "filename": filename,
                "metadata": resume.get("metadata", {}),
                "state": resume.get("state", "unknown"),
                "interview_link": resume.get("interview_link"),
                "jd_id": resume.get("jd_id"),
                "avatar": resume.get("avatar"),
                **_resume_event_dates(resume),
                "file_url": file_url,
                "source": "cosmos"
            })
        
        blob_files = blob_service.list_resume_files()
        for filename in blob_files:
            resume_id = os.path.splitext(filename)[0]
            if resume_id not in processed_ids:
                file_url = blob_service.generate_resume_sas_url(filename)
                resumes.append({
                    "id": resume_id,
                    "filename": filename,
                    "metadata": {},
                    "state": "unknown",
                    "interview_link": None,
                    "jd_id": None,
                    "avatar": None,
                    **_resume_event_dates(None),
                    "file_url": file_url,
                    "source": "blob_only"
                })
        
        return {"resumes": resumes, "total": len(resumes)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error listing resumes: {str(e)}")


@app.get("/jds")
def list_jds(user=Depends(verify_token)):
    try:
        jds = []
        processed_ids = set()
        
        cosmos_jds = list_jds_cosmos()
        for jd in cosmos_jds:
            jd_id = jd["id"]
            processed_ids.add(jd_id)
            filename = blob_service.get_jd_filename(jd_id)
            file_url = blob_service.generate_jd_sas_url(filename) if filename else None
            jd_uploaded_at = jd.get("jd_uploaded_at")
            if not jd_uploaded_at and filename:
                jd_uploaded_at = blob_service.get_jd_blob_upload_time(filename)
            jds.append({
                "id": jd_id,
                "filename": filename,
                "metadata": jd.get("metadata", {}),
                "recruiter_comments": jd.get("recruiter_comments"),
                "file_url": file_url,
                "jd_uploaded_at": jd_uploaded_at,
                "source": "cosmos"
            })
        
        blob_files = blob_service.list_jd_files()
        for filename in blob_files:
            jd_id = os.path.splitext(filename)[0]
            if jd_id not in processed_ids:
                file_url = blob_service.generate_jd_sas_url(filename)
                jd_uploaded_at = blob_service.get_jd_blob_upload_time(filename)
                jds.append({
                    "id": jd_id,
                    "filename": filename,
                    "metadata": {},
                    "recruiter_comments": None,
                    "file_url": file_url,
                    "jd_uploaded_at": jd_uploaded_at,
                    "source": "blob_only"
                })
        
        return {"jds": jds, "total": len(jds)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error listing job descriptions: {str(e)}")


@app.post("/select-resumes/{jd_id}")
async def select_resumes_for_job(jd_id: str, user=Depends(require_admin)):
    try:
        jd_result = get_jd_cosmos(jd_id)
        if not jd_result:
            raise HTTPException(status_code=404, detail=f"Job description not found")
        
        all_jd_resumes = get_resumes_by_jd(jd_id)
        jd_resumes = [r for r in all_jd_resumes if r.get("state") != "rejected"]
        
        if not jd_resumes:
            return {"job_description": jd_result.get("metadata", {}), "matches": [], "total_resumes_processed": 0, "new_resumes_processed": 0, "cached_resumes_used": 0, "processing_time_ms": 0, "message": "No resumes found"}
        
        cached_results = get_screening_results(jd_id)
        cached_resumes_map = {}
        if cached_results:
            for resume in cached_results.get("screened_resumes", []):
                cached_resumes_map[resume["resume_id"]] = resume
        
        all_screening_ids = {r["id"] for r in jd_resumes if r.get("state") == "screening"}
        cached_resume_ids = set(cached_resumes_map.keys())
        
        for cached_id in list(cached_resume_ids):
            if cached_id not in all_screening_ids:
                delete_from_screening(jd_id, cached_id)
                cached_resume_ids.discard(cached_id)
        
        new_resume_ids = all_screening_ids - cached_resume_ids
        
        new_matches = []
        if new_resume_ids:
            resumes_to_process = [r for r in jd_resumes if r["id"] in new_resume_ids and r.get("state") == "screening"]
            new_matches = await select_resume.select_resumes_for_jd_with_list(jd_id, resumes_to_process)
        
        all_matches = []
        for resume_id in cached_resume_ids:
            cached_match = cached_resumes_map[resume_id].copy()
            pdf_url = blob_service.generate_resume_sas_url(f"{resume_id}.pdf")
            screening_report_url = blob_service.generate_screening_report_sas_url(f"{resume_id}_screening_report.pdf")
            cached_match["pdf_url"] = pdf_url
            cached_match["screening_report_url"] = screening_report_url
            all_matches.append(cached_match)
        
        all_matches.extend(new_matches)
        all_matches.sort(key=lambda x: x.get("match_score", 0), reverse=True)

        resumes_by_id = {resume["id"]: resume for resume in jd_resumes}
        resume_filenames = {}
        if any(not resume.get("resume_uploaded_at") for resume in jd_resumes):
            resume_filenames = {
                os.path.splitext(filename)[0]: filename
                for filename in blob_service.list_resume_files()
            }
        cached_dates_changed = False
        for match in all_matches:
            resume_id = match.get("resume_id")
            cached_match = cached_resumes_map.get(resume_id)
            match.update(
                _resume_event_dates(
                    resumes_by_id.get(resume_id),
                    resume_filenames.get(resume_id),
                )
            )
            if cached_match and match.get("resume_uploaded_at") != cached_match.get("resume_uploaded_at"):
                cached_dates_changed = True
        
        if new_matches or cached_dates_changed:
            update_screening_results(jd_id, all_matches)
        
        return {
            "job_description": jd_result.get("metadata", {}),
            "matches": all_matches,
            "total_resumes_processed": len(all_matches),
            "new_resumes_processed": len(new_matches),
            "cached_resumes_used": len(cached_resume_ids),
            "processing_time_ms": 0,
            "message": f"Processed {len(new_matches)} new resumes, used {len(cached_resume_ids)} from cache"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error selecting resumes: {str(e)}")

@app.get("/jd/{jd_id}/candidates-status")
def get_jd_candidates_status(jd_id: str, user=Depends(verify_token)):
    jd = get_jd_cosmos(jd_id)
    if not jd:
        raise HTTPException(status_code=404, detail=f"Job description not found")

    grouped_resumes = get_resumes_grouped_by_state_for_jd(jd_id)

    return {
        "jd_id": jd_id,
        "job_title": jd.get("metadata", {}).get("title", "Unknown"),
        "screening": {
            "count": len(grouped_resumes["screening"]),
            "candidates": grouped_resumes["screening"]
        },
        "scheduled": {
            "count": len(grouped_resumes["scheduled"]),
            "candidates": grouped_resumes["scheduled"]
        },
        "completed": {
            "count": len(grouped_resumes["completed"]),
            "candidates": grouped_resumes["completed"]
        }
    }


@app.get("/screening-report/{resume_id}/download")
def download_screening_report(resume_id: str, user=Depends(verify_token)):
    report_filename = f"{resume_id}_screening_report.pdf"
    file_bytes = None
    try:
        file_bytes = blob_service.get_file_from_screening_reports(report_filename)
    except Exception:
        try:
            all_files = blob_service.list_screening_reports_files()
            matching = [f for f in all_files if resume_id in f and f.endswith(".pdf")]
            if matching:
                file_bytes = blob_service.get_file_from_screening_reports(matching[0])
        except Exception:
            pass

    if not file_bytes:
        raise HTTPException(status_code=404, detail="Screening report not found")

    candidate_name = "Candidate"
    resume = get_resume_cosmos(resume_id)
    if resume:
        metadata = resume.get("metadata", {})
        extracted_data = metadata.get("extracted_data", {})
        candidate_name = (
            extracted_data.get("candidate_name")
            or extracted_data.get("contact", {}).get("name")
            or metadata.get("name")
            or "Candidate"
        )

    safe_name = _sanitize_filename_part(candidate_name, "Candidate")
    download_filename = f"{safe_name}_Screening_Report.pdf"

    return Response(
        content=file_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{download_filename}"'}
    )


@app.post("/download-resumes")
async def download_resumes_post(resume_ids: List[str], type: str | None = None, user=Depends(require_admin)):
    if type is not None:
        return await download_screening_bulk(resume_ids, type, user)

    if not resume_ids:
        raise HTTPException(status_code=400, detail="No resume IDs provided")

    if len(resume_ids) == 1:
        filename = blob_service.get_resume_filename(resume_ids[0])
        if not filename:
            raise HTTPException(status_code=404, detail="Resume not found")

        file_bytes = blob_service.get_file_from_resume(filename)
        media_type, _ = mimetypes.guess_type(filename)

        return Response(
            content=file_bytes,
            media_type=media_type or "application/octet-stream",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
        for resume_id in resume_ids:
            try:
                filename = blob_service.get_resume_filename(resume_id)
                if filename:
                    file_bytes = blob_service.get_file_from_resume(filename)
                    zip_file.writestr(filename, file_bytes)
            except Exception as e:
                print(f"Failed to add {resume_id}: {str(e)}")

    zip_buffer.seek(0)
    return Response(
        content=zip_buffer.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="resumes_{len(resume_ids)}.zip"'}
    ) 

@app.get("/jd/{jd_id}/dashboard-export")
async def export_jd_dashboard(jd_id: str, user=Depends(require_admin)):
    
    jd = get_jd_cosmos(jd_id)
    if not jd:
        raise HTTPException(status_code=404, detail=f"Job description not found")

    grouped_resumes = get_resumes_grouped_by_state_for_jd(jd_id)

    jd_title = jd.get("metadata", {}).get("title", "Unknown")
    safe_title = "".join(c if c.isalnum() or c in " -_" else "_" for c in jd_title)[:50]

    excel_file = excel_export_service.generate_jd_dashboard_excel(
        jd_id=jd_id,
        jd_title=jd_title,
        grouped_data=grouped_resumes
    )

    filename = f"jd_{jd_id}_{safe_title}_candidates_dashboard.xlsx"

    return Response(
        content=excel_file.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )




@app.post("/download-evaluation-reports")
async def download_evaluation_reports(resume_ids: List[str], type: str | None = None, user=Depends(require_admin)):
    if type is not None:
        return await download_evaluation_bulk(resume_ids, type, user)

    if not resume_ids:
        raise HTTPException(status_code=400, detail="No resume IDs provided")

    valid_reports = []
    not_found = []

    for resume_id in resume_ids:
        try:
            evaluation = get_evaluation(resume_id)

            if not evaluation:
                print(f"No evaluation found for resume {resume_id}")
                not_found.append(resume_id)
                continue

            pdf_blob_name = evaluation.get("pdf_blob_name")

            if pdf_blob_name:
                try:
                    file_bytes = blob_service.get_file_from_interview_container(pdf_blob_name)
                    if file_bytes:
                        display_filename = os.path.basename(pdf_blob_name)
                        valid_reports.append({
                            "resume_id": resume_id,
                            "filename": display_filename,
                            "bytes": file_bytes
                        })
                        print(f"Found evaluation report via pdf_blob_name for {resume_id}: {pdf_blob_name}")
                        continue
                except Exception as blob_error:
                    print(f"Failed to fetch via pdf_blob_name for {resume_id}: {str(blob_error)}")

            pdf_blob_url = evaluation.get("pdf_blob_url")
            if pdf_blob_url:
                try:
                    container_marker = "/interview-files/"
                    if container_marker in pdf_blob_url:
                        blob_path = pdf_blob_url.split(container_marker)[1].split("?")[0]
                        file_bytes = blob_service.get_file_from_interview_container(blob_path)
                        if file_bytes:
                            display_filename = os.path.basename(blob_path)
                            valid_reports.append({
                                "resume_id": resume_id,
                                "filename": display_filename,
                                "bytes": file_bytes
                            })
                            print(f"Found evaluation report via pdf_blob_url for {resume_id}: {blob_path}")
                            continue
                except Exception as url_error:
                    print(f"Failed to fetch via pdf_blob_url for {resume_id}: {str(url_error)}")

            try:
                all_files = blob_service.list_interview_files()
                matching = [
                    f for f in all_files
                    if resume_id in f and f.endswith(".pdf") and "evaluation" in f.lower()
                ]
                if matching:
                    matching.sort(reverse=True)  # most recent first
                    blob_name = matching[0]
                    file_bytes = blob_service.get_file_from_interview_container(blob_name)
                    if file_bytes:
                        display_filename = os.path.basename(blob_name)
                        valid_reports.append({
                            "resume_id": resume_id,
                            "filename": display_filename,
                            "bytes": file_bytes
                        })
                        print(f"Found evaluation report via scan for {resume_id}: {blob_name}")
                        continue
            except Exception as scan_error:
                print(f"Failed scan fallback for {resume_id}: {str(scan_error)}")

            print(f"No PDF report found in blob for resume {resume_id}")
            not_found.append(resume_id)

        except Exception as e:
            print(f"Error processing resume {resume_id}: {str(e)}")
            not_found.append(resume_id)
            continue

    if not valid_reports:
        raise HTTPException(
            status_code=404,
            detail=f"No evaluation reports found for the provided resume IDs: {', '.join(not_found)}"
        )

    if len(valid_reports) == 1:
        report = valid_reports[0]
        return Response(
            content=report["bytes"],
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{report["filename"]}"'}
        )

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
        for report in valid_reports:
            zip_file.writestr(report["filename"], report["bytes"])

    zip_buffer.seek(0)
    return Response(
        content=zip_buffer.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="evaluation_reports_{len(valid_reports)}.zip"'}
    )




# ---- Bulk download (Task 10): new endpoints, old ones untouched ----

def _get_candidate_name_from_resume(resume_id: str) -> str:
    """Read candidate name from Cosmos for Task-2-style filenames."""
    resume = get_resume_cosmos(resume_id)
    if not resume:
        return "Candidate"
    metadata = resume.get("metadata", {})
    extracted = metadata.get("extracted_data") or {}
    name = (
        extracted.get("candidate_name")
        or extracted.get("contact", {}).get("name")
            or (extracted.get("contact") or {}).get("name")
        or metadata.get("name")
        or "Candidate"
    )
    return name


def _make_unique_name(name: str, seen: dict) -> str:
    """Append _(N) suffix to avoid duplicate filenames in the same zip."""
    if name not in seen:
        seen[name] = 0
        return name
    seen[name] += 1
    base, _, ext = name.rpartition(".")
    return f"{base}_({seen[name]}).{ext}" if ext else f"{name}_({seen[name]})"


@app.post("/download-screening-bulk")
async def download_screening_bulk(
    resume_ids: List[str],
    type: str = "resumes",
    user=Depends(require_admin),
):
    """
    Bulk download for the Screening page.
    type = 'resumes'  -> resumes only
    type = 'reports'  -> screening reports only
    type = 'both'     -> zip with Resumes/ and Screening_Reports/ folders
    """
    if not resume_ids:
        raise HTTPException(status_code=400, detail="No resume IDs provided")
    if type not in ("resumes", "reports", "both"):
        raise HTTPException(status_code=400, detail="type must be resumes, reports, or both")

    want_resumes = type in ("resumes", "both")
    want_reports = type in ("reports", "both")

    collected_resumes = []
    collected_reports = []
    skipped = 0
    total = len(resume_ids)
    requested_files = total * (2 if type == "both" else 1)

    for resume_id in resume_ids:
        candidate_name = _get_candidate_name_from_resume(resume_id)
        safe_name = _sanitize_filename_part(candidate_name, "Candidate")

        if want_resumes:
            try:
                filename = blob_service.get_resume_filename(resume_id)
                if filename:
                    file_bytes = blob_service.get_file_from_resume(filename)
                    ext = os.path.splitext(filename)[1].lower() or ".pdf"
                    collected_resumes.append({
                        "display": f"{safe_name}_Resume{ext}",
                        "bytes": file_bytes,
                    })
                else:
                    skipped += 1
            except Exception as e:
                print(f"[screening-bulk] resume error {resume_id}: {e}")
                skipped += 1

        if want_reports:
            try:
                report_filename = f"{resume_id}_screening_report.pdf"
                file_bytes = None
                try:
                    file_bytes = blob_service.get_file_from_screening_reports(report_filename)
                except Exception:
                    all_files = blob_service.list_screening_reports_files()
                    matching = [f for f in all_files if resume_id in f and f.endswith(".pdf")]
                    if matching:
                        file_bytes = blob_service.get_file_from_screening_reports(matching[0])
                if file_bytes:
                    collected_reports.append({
                        "display": f"{safe_name}_Screening_Report.pdf",
                        "bytes": file_bytes,
                    })
                else:
                    skipped += 1
            except Exception as e:
                print(f"[screening-bulk] report error {resume_id}: {e}")
                skipped += 1

    all_files_count = len(collected_resumes) + len(collected_reports)
    if all_files_count == 0:
        raise HTTPException(status_code=404, detail="No files found for the selected candidates")

    # Single-file shortcut (only when downloading one type and exactly one result)
    if type != "both" and all_files_count == 1:
        item = (collected_resumes or collected_reports)[0]
        media_type = "application/pdf" if item["display"].endswith(".pdf") else "application/octet-stream"
        mt, _ = mimetypes.guess_type(item["display"])
        return Response(
            content=item["bytes"],
            media_type=mt or media_type,
            headers={
                "Content-Disposition": f'attachment; filename="{item["display"]}"',
                "X-Total-Requested": str(requested_files),
                "X-Skipped-Count": str(skipped),
                "Access-Control-Expose-Headers": "X-Total-Requested, X-Skipped-Count",
            },
        )

    # Build zip with folder structure for 'both', flat otherwise
    zip_buffer = io.BytesIO()
    seen: dict = {}
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for item in collected_resumes:
            arc_name = ("Resumes/" if type == "both" else "") + _make_unique_name(item["display"], seen)
            zf.writestr(arc_name, item["bytes"])
        for item in collected_reports:
            arc_name = ("Screening_Reports/" if type == "both" else "") + _make_unique_name(item["display"], seen)
            zf.writestr(arc_name, item["bytes"])

    zip_buffer.seek(0)
    return Response(
        content=zip_buffer.getvalue(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="Screening_{type}_{total}_candidates.zip"',
            "X-Total-Requested": str(requested_files),
            "X-Skipped-Count": str(skipped),
            "Access-Control-Expose-Headers": "X-Total-Requested, X-Skipped-Count",
        },
    )


@app.post("/download-evaluation-bulk")
async def download_evaluation_bulk(
    resume_ids: List[str],
    type: str = "resumes",
    user=Depends(require_admin),
):
    """
    Bulk download for the Evaluation page.
    type = 'resumes'  -> resumes only
    type = 'reports'  -> interview reports only
    type = 'both'     -> zip with Resumes/ and Interview_Reports/ folders
    """
    if not resume_ids:
        raise HTTPException(status_code=400, detail="No resume IDs provided")
    if type not in ("resumes", "reports", "both"):
        raise HTTPException(status_code=400, detail="type must be resumes, reports, or both")

    want_resumes = type in ("resumes", "both")
    want_reports = type in ("reports", "both")

    collected_resumes = []
    collected_reports = []
    skipped = 0
    total = len(resume_ids)
    requested_files = total * (2 if type == "both" else 1)

    for resume_id in resume_ids:
        candidate_name = _get_candidate_name_from_resume(resume_id)
        safe_name = _sanitize_filename_part(candidate_name, "Candidate")

        if want_resumes:
            try:
                filename = blob_service.get_resume_filename(resume_id)
                if filename:
                    file_bytes = blob_service.get_file_from_resume(filename)
                    ext = os.path.splitext(filename)[1].lower() or ".pdf"
                    collected_resumes.append({
                        "display": f"{safe_name}_Resume{ext}",
                        "bytes": file_bytes,
                    })
                else:
                    skipped += 1
            except Exception as e:
                print(f"[evaluation-bulk] resume error {resume_id}: {e}")
                skipped += 1

        if want_reports:
            try:
                evaluation = get_evaluation(resume_id)
                file_bytes = None

                if evaluation:
                    pdf_blob_name = evaluation.get("pdf_blob_name")
                    if pdf_blob_name:
                        try:
                            file_bytes = blob_service.get_file_from_interview_container(pdf_blob_name)
                        except Exception:
                            pass
                    if not file_bytes:
                        pdf_blob_url = evaluation.get("pdf_blob_url")
                        if pdf_blob_url and "/interview-files/" in pdf_blob_url:
                            blob_path = pdf_blob_url.split("/interview-files/")[1].split("?")[0]
                            try:
                                file_bytes = blob_service.get_file_from_interview_container(blob_path)
                            except Exception:
                                pass
                    if not file_bytes:
                        all_files = blob_service.list_interview_files()
                        matching = [
                            f for f in all_files
                            if resume_id in f and f.endswith(".pdf") and "evaluation" in f.lower()
                        ]
                        if matching:
                            matching.sort(reverse=True)
                            try:
                                file_bytes = blob_service.get_file_from_interview_container(matching[0])
                            except Exception:
                                pass

                if file_bytes:
                    collected_reports.append({
                        "display": f"{safe_name}_Interview_Report.pdf",
                        "bytes": file_bytes,
                    })
                else:
                    skipped += 1
            except Exception as e:
                print(f"[evaluation-bulk] report error {resume_id}: {e}")
                skipped += 1

    all_files_count = len(collected_resumes) + len(collected_reports)
    if all_files_count == 0:
        raise HTTPException(status_code=404, detail="No files found for the selected candidates")

    # Single-file shortcut
    if type != "both" and all_files_count == 1:
        item = (collected_resumes or collected_reports)[0]
        mt, _ = mimetypes.guess_type(item["display"])
        return Response(
            content=item["bytes"],
            media_type=mt or "application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{item["display"]}"',
                "X-Total-Requested": str(requested_files),
                "X-Skipped-Count": str(skipped),
                "Access-Control-Expose-Headers": "X-Total-Requested, X-Skipped-Count",
            },
        )

    zip_buffer = io.BytesIO()
    seen: dict = {}
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for item in collected_resumes:
            arc_name = ("Resumes/" if type == "both" else "") + _make_unique_name(item["display"], seen)
            zf.writestr(arc_name, item["bytes"])
        for item in collected_reports:
            arc_name = ("Interview_Reports/" if type == "both" else "") + _make_unique_name(item["display"], seen)
            zf.writestr(arc_name, item["bytes"])

    zip_buffer.seek(0)
    return Response(
        content=zip_buffer.getvalue(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="Evaluation_{type}_{total}_candidates.zip"',
            "X-Total-Requested": str(requested_files),
            "X-Skipped-Count": str(skipped),
            "Access-Control-Expose-Headers": "X-Total-Requested, X-Skipped-Count",
        },
    )

@app.get("/interview-report/{resume_id}/download")
@app.get("/evaluation/{resume_id}/download")
def download_interview_report(resume_id: str, user=Depends(verify_token)):
    evaluation = get_evaluation(resume_id)
    if not evaluation:
        raise HTTPException(status_code=404, detail="No evaluation found for this candidate")

    file_bytes = None
    pdf_blob_name = evaluation.get("pdf_blob_name")

    if pdf_blob_name:
        try:
            file_bytes = blob_service.get_file_from_interview_container(pdf_blob_name)
        except Exception:
            pass

    if not file_bytes:
        pdf_blob_url = evaluation.get("pdf_blob_url")
        if pdf_blob_url:
            try:
                container_marker = "/interview-files/"
                if container_marker in pdf_blob_url:
                    blob_path = pdf_blob_url.split(container_marker)[1].split("?")[0]
                    file_bytes = blob_service.get_file_from_interview_container(blob_path)
            except Exception:
                pass

    if not file_bytes:
        try:
            all_files = blob_service.list_interview_files()
            matching = [
                f for f in all_files
                if resume_id in f and f.endswith(".pdf") and "evaluation" in f.lower()
            ]
            if matching:
                matching.sort(reverse=True)
                file_bytes = blob_service.get_file_from_interview_container(matching[0])
        except Exception:
            pass

    if not file_bytes:
        raise HTTPException(status_code=404, detail="Interview evaluation report file not found")

    candidate_name = "Candidate"
    resume = get_resume_cosmos(resume_id)
    if resume:
        metadata = resume.get("metadata", {})
        extracted_data = metadata.get("extracted_data", {})
        candidate_name = (
            extracted_data.get("candidate_name")
            or extracted_data.get("contact", {}).get("name")
            or metadata.get("name")
            or "Candidate"
        )
    elif evaluation.get("candidateData", {}).get("name"):
        candidate_name = evaluation["candidateData"]["name"]

    safe_name = _sanitize_filename_part(candidate_name, "Candidate")
    download_filename = f"{safe_name}_Interview_Report.pdf"

    return Response(
        content=file_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{download_filename}"'}
    )


# ============================================================
#  INTERVIEW NOTIFICATION EMAIL
#  Separate from all other mail logic in the app.
#  HR list: set HR_NAMES and HR_EMAILS in your .env / Azure env vars.
#  Gmail sender: set SMTP_USER and SMTP_PASS in .env / Azure env vars.
# ============================================================
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart


def _build_hr_list():
    """Read HR names+emails from env vars at call time (works with Azure env vars)."""
    names  = [n.strip() for n in os.getenv("HR_NAMES",  "").split(",") if n.strip()]
    emails = [e.strip() for e in os.getenv("HR_EMAILS", "").split(",") if e.strip()]
    return [{"name": n, "email": e} for n, e in zip(names, emails)]


class SendInterviewEmailRequest(BaseModel):
    candidate_id:    str
    hr_email:        str
    email_body:      str
    subject:         str
    candidate_email: str


@app.get("/hr-list")
def get_hr_list(user=Depends(verify_token)):
    """Return HR name+email pairs from HR_NAMES / HR_EMAILS env vars."""
    return {"hrs": _build_hr_list()}


@app.post("/send-interview-email")
async def send_interview_email(req: SendInterviewEmailRequest, user=Depends(require_admin)):
    """
    Send the interview notification email to the candidate via Gmail SMTP.
    The selected HR is added as CC so she gets a copy.
    Credentials: SMTP_USER and SMTP_PASS in .env / Azure environment variables.
    """
    smtp_user = os.getenv("SMTP_USER", "")
    smtp_pass = os.getenv("SMTP_PASS", "")

    if not smtp_user or not smtp_pass:
        raise HTTPException(
            status_code=500,
            detail="SMTP credentials not configured. Set SMTP_USER and SMTP_PASS as environment variables."
        )
    if not req.candidate_email:
        raise HTTPException(status_code=400, detail="Candidate email is missing.")

    known_hr_emails = [h["email"] for h in _build_hr_list()]
    if req.hr_email not in known_hr_emails:
        raise HTTPException(status_code=400, detail="Selected HR email is not in the HR list.")

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = req.subject
        msg["From"]    = f"Algo Analytics Recruitment <{smtp_user}>"
        msg["To"]      = req.candidate_email
        msg["Cc"]      = req.hr_email
        msg.attach(MIMEText(req.email_body, "plain"))

        with smtplib.SMTP("smtp.gmail.com", 587) as server:
            server.ehlo()
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.sendmail(smtp_user, [req.candidate_email, req.hr_email], msg.as_string())

        return {"message": "Email sent successfully", "to": req.candidate_email, "cc": req.hr_email}

    except smtplib.SMTPAuthenticationError:
        raise HTTPException(
            status_code=500,
            detail="Gmail authentication failed. Check SMTP_USER and SMTP_PASS."
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to send email: {str(e)}")


@app.get("/api/costs")
def get_costs(
    timeframe: str = "month",
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    user=Depends(verify_token),
):
    """
    Return cost summary for the dashboard.
    Primary source: Azure Cost Management API (actual costs, resource group scope).
    Fallback: lightweight estimates from custom in-app tracking.
    timeframe: "week" | "month" | "custom" (with from_date & to_date) | default = last 30 days
    """
    # ── 1. Try real Azure costs from Cost Management API ──────────────────
    try:
        from services.cost_service import get_azure_costs
        azure = get_azure_costs(timeframe=timeframe, from_date=from_date, to_date=to_date)
        return {
            "costs": [
                {"service": s["service"], "amount": s["amount"], "unit": "$", "change": 0}
                for s in azure["services"]
            ],
            "total": azure["total"],
            "currency": azure["currency"],
            "trends": azure["trend"],
            "timeframe": timeframe,
            "source": "azure"
        }
    except Exception as e:
        print(f"[COST] Azure Cost Management unavailable, falling back to estimates: {str(e)}")

    # ── 2. Fallback: estimates from custom tracking ───────────────────────
    from services.cosmos_service import COSMOS_OPERATION_COUNT as cosmos_ops
    from services.blob_service import BLOB_OPERATION_COUNT as blob_ops, list_resume_files, list_jd_files, list_interview_files, list_screening_reports_files
    from services.openai_service import OPENAI_OPERATION_COUNT as openai_ops

    cosmos_cost = round(cosmos_ops * 0.0025, 4)
    blob_cost = round(blob_ops * 0.0004, 4)
    openai_cost = round(openai_ops * 0.50, 4)

    total_cost = round(cosmos_cost + blob_cost + openai_cost, 4)

    return {
        "costs": [
            {"service": "Cosmos DB", "amount": cosmos_cost, "unit": "$", "change": 0},
            {"service": "Blob Storage", "amount": blob_cost, "unit": "$", "change": 0},
            {"service": "Azure AI Services", "amount": openai_cost, "unit": "$", "change": 0},
        ],
        "total": total_cost,
        "currency": "USD",
        "trends": [],
        "timeframe": timeframe,
        "source": "estimate",
        "message": "Showing estimates. Configure AZURE_SUBSCRIPTION_ID / AZURE_RESOURCE_GROUP and service principal env vars for actual Azure costs."
    }


setup_spa_serving(app)
