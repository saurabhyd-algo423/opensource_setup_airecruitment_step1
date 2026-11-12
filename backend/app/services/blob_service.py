from azure.storage.blob import BlobServiceClient, generate_blob_sas, BlobSasPermissions
from config import (
    AZURE_STORAGE_CONNECTION_STRING,
    AZURE_RESUME_CONTAINER,
    AZURE_JD_CONTAINER,
    AZURE_INTERVIEW_CONTAINER,
    AZURE_BLOB_EVALUATIONS_CONTAINER,
    AZURE_SCREENING_REPORTS_CONTAINER,
)
from datetime import datetime, timedelta
import asyncio
import logging
import os
import zipfile
import tempfile
import shutil
from typing import List, Optional, Tuple
from urllib.parse import unquote, urlparse

logger = logging.getLogger(__name__)
LEGACY_INTERVIEW_CONTAINER = "interview-files"

# Cost tracking metrics
BLOB_OPERATION_COUNT = 0
BLOB_COST_PER_OPERATION = 0.0004  # $0.0004 per 10K operations

if not AZURE_STORAGE_CONNECTION_STRING:
    raise ValueError("AZURE_STORAGE_CONNECTION_STRING is not set in environment variables")
if not AZURE_RESUME_CONTAINER:
    raise ValueError("AZURE_RESUME_CONTAINER is not set in environment variables")
if not AZURE_JD_CONTAINER:
    raise ValueError("AZURE_JD_CONTAINER is not set in environment variables")
if not AZURE_INTERVIEW_CONTAINER:
    raise ValueError("AZURE_INTERVIEW_CONTAINER is not set in environment variables")
if not AZURE_SCREENING_REPORTS_CONTAINER:
    raise ValueError("AZURE_SCREENING_REPORTS_CONTAINER is not set in environment variables")

blob_service = BlobServiceClient.from_connection_string(AZURE_STORAGE_CONNECTION_STRING)


# =============================================================================
# ZIP FILE EXTRACTION UTILITIES
# =============================================================================

def is_zip_file(filename: str) -> bool:
    """Check if file is a ZIP archive"""
    return filename.lower().endswith('.zip')


def extract_zip_file(zip_bytes: bytes) -> List[Tuple[bytes, str]]:
    """
    Extract ZIP file and return list of (file_bytes, filename) for each contained file.
    Only extracts PDF, DOC, DOCX files.
    
    Args:
        zip_bytes: Raw bytes of the ZIP file
        
    Returns:
        List of tuples containing (file_bytes, filename) for each valid file in the ZIP
    """
    extracted_files = []
    temp_dir = tempfile.mkdtemp()
    
    try:
        # Save zip to temp file
        zip_path = os.path.join(temp_dir, "temp.zip")
        with open(zip_path, "wb") as f:
            f.write(zip_bytes)
        
        # Extract zip
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(temp_dir)
        
        # Allowed file extensions
        ALLOWED_EXTENSIONS = {'.pdf', '.doc', '.docx'}
        
        # Walk through extracted files
        for root, dirs, files in os.walk(temp_dir):
            for file in files:
                file_ext = os.path.splitext(file)[1].lower()
                if file_ext in ALLOWED_EXTENSIONS:
                    file_path = os.path.join(root, file)
                    with open(file_path, "rb") as f:
                        file_bytes = f.read()
                    # Use relative path to preserve folder structure in filename
                    rel_path = os.path.relpath(file_path, temp_dir)
                    extracted_files.append((file_bytes, rel_path))
                    print(f"Extracted from ZIP: {rel_path}")
        
        return extracted_files
        
    except zipfile.BadZipFile:
        print(f"Error: Invalid ZIP file")
        return []
    except Exception as e:
        print(f"Error extracting ZIP file: {str(e)}")
        return []
    finally:
        # Cleanup temp directory
        shutil.rmtree(temp_dir, ignore_errors=True)


# =============================================================================
# CONTAINER INITIALIZATION
# =============================================================================

def initialize_containers():
    try:
        containers = blob_service.list_containers()
        container_names = [container.name for container in containers]
        print(f"Existing containers: {container_names}")
        
        # Initialize Resume Container
        if AZURE_RESUME_CONTAINER in container_names:
            resume_container = blob_service.get_container_client(AZURE_RESUME_CONTAINER)
            print(f"Container {AZURE_RESUME_CONTAINER} already exists")
        else:
            resume_container = blob_service.create_container(AZURE_RESUME_CONTAINER)
            print(f"Container {AZURE_RESUME_CONTAINER} created successfully")
        
        # Initialize JD Container
        if AZURE_JD_CONTAINER in container_names:
            jd_container = blob_service.get_container_client(AZURE_JD_CONTAINER)
            print(f"Container {AZURE_JD_CONTAINER} already exists")
        else:
            jd_container = blob_service.create_container(AZURE_JD_CONTAINER)
            print(f"Container {AZURE_JD_CONTAINER} created successfully")
        
        # Initialize Interview Files Container
        if AZURE_INTERVIEW_CONTAINER in container_names:
            interview_container = blob_service.get_container_client(AZURE_INTERVIEW_CONTAINER)
            print(f"Container {AZURE_INTERVIEW_CONTAINER} already exists")
        else:
            interview_container = blob_service.create_container(AZURE_INTERVIEW_CONTAINER)
            print(f"Container {AZURE_INTERVIEW_CONTAINER} created successfully")
        
        # Initialize Screening Reports Container
        if AZURE_SCREENING_REPORTS_CONTAINER in container_names:
            screening_container = blob_service.get_container_client(AZURE_SCREENING_REPORTS_CONTAINER)
            print(f"Container {AZURE_SCREENING_REPORTS_CONTAINER} already exists")
        else:
            screening_container = blob_service.create_container(AZURE_SCREENING_REPORTS_CONTAINER)
            print(f"Container {AZURE_SCREENING_REPORTS_CONTAINER} created successfully")

        # Initialize Evaluation Reports Container
        if AZURE_BLOB_EVALUATIONS_CONTAINER in container_names:
            evaluation_container = blob_service.get_container_client(AZURE_BLOB_EVALUATIONS_CONTAINER)
            print(f"Container {AZURE_BLOB_EVALUATIONS_CONTAINER} already exists")
        else:
            evaluation_container = blob_service.create_container(AZURE_BLOB_EVALUATIONS_CONTAINER)
            print(f"Container {AZURE_BLOB_EVALUATIONS_CONTAINER} created successfully")
        
        return resume_container, jd_container, interview_container, screening_container, evaluation_container
        
    except Exception as e:
        print(f"Error initializing containers: {str(e)}")
        print(f"Connection string used: {AZURE_STORAGE_CONNECTION_STRING[:20]}...")
        print(f"Resume container name: '{AZURE_RESUME_CONTAINER}'")
        print(f"JD container name: '{AZURE_JD_CONTAINER}'")
        print(f"Interview container name: '{AZURE_INTERVIEW_CONTAINER}'")
        print(f"Evaluation container name: '{AZURE_BLOB_EVALUATIONS_CONTAINER}'")
        raise


(
    resume_container_client,
    jd_container_client,
    interview_container_client,
    screening_container_client,
    evaluation_container_client,
) = initialize_containers()


# =============================================================================
# RESUME CONTAINER OPERATIONS
# =============================================================================

def generate_resume_sas_url(filename: str, expiry_hours: int = 1) -> str:
    """Generate a SAS URL for a resume file"""
    sas_token = generate_blob_sas(
        account_name=blob_service.account_name,
        container_name=AZURE_RESUME_CONTAINER,
        blob_name=filename,
        account_key=blob_service.credential.account_key,
        permission=BlobSasPermissions(read=True),
        expiry=datetime.utcnow() + timedelta(hours=expiry_hours)
    )
    
    blob_url = f"https://{blob_service.account_name}.blob.core.windows.net/{AZURE_RESUME_CONTAINER}/{filename}"
    return f"{blob_url}?{sas_token}"


async def upload_file_to_resume_async(file_bytes, filename):
    loop = asyncio.get_running_loop()
    try:
        blob_client = resume_container_client.get_blob_client(filename)
        await loop.run_in_executor(None, lambda: blob_client.upload_blob(file_bytes, overwrite=True))
        logger.info("File '%s' uploaded to resume container successfully", filename)
        return blob_client.url
    except Exception as e:
        logger.error("Error uploading '%s' to resume container: %s", filename, e)
        raise


def upload_file_to_resume(file_bytes, filename):
    try:
        blob_client = resume_container_client.get_blob_client(filename)
        blob_client.upload_blob(file_bytes, overwrite=True)
        print(f"File {filename} uploaded to resume container successfully")
        return blob_client.url
    except Exception as e:
        print(f"Error uploading to resume container: {str(e)}")
        raise


def delete_file_from_resume(filename):
    try:
        resume_container_client.delete_blob(filename)
        print(f"File {filename} deleted from resume container")
    except Exception as e:
        print(f"Error deleting from resume container: {str(e)}")
        raise


def get_file_from_resume(filename):
    try:
        blob_client = resume_container_client.get_blob_client(filename)
        return blob_client.download_blob().readall()
    except Exception as e:
        print(f"Error getting file from resume container: {str(e)}")
        raise


def list_resume_files():
    global BLOB_OPERATION_COUNT
    BLOB_OPERATION_COUNT += 1
    try:
        blobs = resume_container_client.list_blobs()
        files = [blob.name for blob in blobs]
        print(f"Resume container files: {files}")
        return files
    except Exception as e:
        print(f"Error listing resume files: {str(e)}")
        return []


def get_resume_filename(resume_id: str) -> str:
    try:
        blobs = resume_container_client.list_blobs()
        for blob in blobs:
            if blob.name.startswith(resume_id):
                return blob.name
        return None
    except Exception as e:
        print(f"Error getting resume filename: {str(e)}")
        return None


def get_resume_blob_upload_time(filename: str) -> Optional[str]:
    try:
        properties = resume_container_client.get_blob_client(filename).get_blob_properties()
        uploaded_at = properties.creation_time or properties.last_modified
        return uploaded_at.isoformat() if uploaded_at else None
    except Exception as e:
        logger.warning("Could not read upload time for resume blob '%s': %s", filename, e)
        return None


def get_jd_blob_upload_time(filename: str) -> Optional[str]:
    try:
        properties = jd_container_client.get_blob_client(filename).get_blob_properties()
        uploaded_at = properties.creation_time or properties.last_modified
        return uploaded_at.isoformat() if uploaded_at else None
    except Exception as e:
        logger.warning("Could not read upload time for JD blob '%s': %s", filename, e)
        return None


def get_interview_transcript_timestamp(resume_id: str) -> Optional[str]:
    try:
        prefixes = (f"{resume_id}/transcription_", f"{resume_id}_transcription")
        matching_blobs = []
        for prefix in prefixes:
            matching_blobs.extend(
                blob for blob in interview_container_client.list_blobs(name_starts_with=prefix)
                if blob.name.endswith(".json")
            )
        if not matching_blobs:
            return None

        matching_blobs.sort(key=lambda blob: blob.name, reverse=True)
        uploaded_at = interview_container_client.get_blob_client(
            matching_blobs[0].name
        ).get_blob_properties().last_modified
        return uploaded_at.isoformat() if uploaded_at else None
    except Exception as e:
        logger.warning("Could not read interview transcript timestamp for '%s': %s", resume_id, e)
        return None


def _record_interview_transcript_upload(filename: str, blob_client) -> None:
    if "/" in filename:
        resume_id, transcript_name = filename.rsplit("/", 1)
        if not transcript_name.startswith("transcription_") or not transcript_name.endswith(".json"):
            return
    else:
        resume_id, separator, suffix = filename.rpartition("_transcription")
        if not separator or not suffix.endswith(".json"):
            return

    try:
        uploaded_at = blob_client.get_blob_properties().last_modified
        if not uploaded_at:
            return

        from services.cosmos_service import set_resume_event_date_if_missing

        set_resume_event_date_if_missing(
            resume_id,
            "interview_taken_at",
            uploaded_at.isoformat(),
        )
    except Exception as e:
        logger.warning("Could not record interview timestamp for '%s': %s", resume_id, e)


def get_resume_file_extension(resume_id: str) -> str:
    filename = get_resume_filename(resume_id)
    if filename:
        return os.path.splitext(filename)[1].lower()
    return None


# =============================================================================
# JD CONTAINER OPERATIONS
# =============================================================================

def generate_jd_sas_url(filename: str, expiry_hours: int = 1) -> str:
    """Generate a SAS URL for a job description file"""
    sas_token = generate_blob_sas(
        account_name=blob_service.account_name,
        container_name=AZURE_JD_CONTAINER,
        blob_name=filename,
        account_key=blob_service.credential.account_key,
        permission=BlobSasPermissions(read=True),
        expiry=datetime.utcnow() + timedelta(hours=expiry_hours)
    )
    
    blob_url = f"https://{blob_service.account_name}.blob.core.windows.net/{AZURE_JD_CONTAINER}/{filename}"
    return f"{blob_url}?{sas_token}"


async def upload_file_to_jd_async(file_bytes, filename):
    """Async version of upload_file_to_jd"""
    loop = asyncio.get_running_loop()
    try:
        blob_client = jd_container_client.get_blob_client(filename)
        await loop.run_in_executor(None, lambda: blob_client.upload_blob(file_bytes, overwrite=True))
        logger.info("File '%s' uploaded to JD container successfully", filename)
        return blob_client.url
    except Exception as e:
        logger.error("Error uploading '%s' to JD container: %s", filename, e)
        raise


def upload_file_to_jd(file_bytes, filename):
    """Synchronous version for backward compatibility"""
    try:
        blob_client = jd_container_client.get_blob_client(filename)
        blob_client.upload_blob(file_bytes, overwrite=True)
        print(f"File {filename} uploaded to JD container successfully")
        return blob_client.url
    except Exception as e:
        print(f"Error uploading to JD container: {str(e)}")
        raise


def delete_file_from_jd(filename):
    try:
        jd_container_client.delete_blob(filename)
        print(f"File {filename} deleted from JD container")
    except Exception as e:
        print(f"Error deleting from JD container: {str(e)}")
        raise


def get_file_from_jd(filename):
    try:
        blob_client = jd_container_client.get_blob_client(filename)
        return blob_client.download_blob().readall()
    except Exception as e:
        print(f"Error getting file from JD container: {str(e)}")
        raise


def list_jd_files():
    global BLOB_OPERATION_COUNT
    BLOB_OPERATION_COUNT += 1
    try:
        blobs = jd_container_client.list_blobs()
        files = [blob.name for blob in blobs]
        print(f"JD container files: {files}")
        return files
    except Exception as e:
        print(f"Error listing JD files: {str(e)}")
        return []


def get_jd_filename(jd_id: str) -> str:
    try:
        blobs = jd_container_client.list_blobs()
        for blob in blobs:
            if blob.name.startswith(jd_id):
                return blob.name
        return None
    except Exception as e:
        print(f"Error getting JD filename: {str(e)}")
        return None


def get_jd_file_extension(jd_id: str) -> str:
    filename = get_jd_filename(jd_id)
    if filename:
        return os.path.splitext(filename)[1].lower()
    return None


# =============================================================================
# INTERVIEW CONTAINER OPERATIONS
# =============================================================================

def generate_interview_sas_url(filename: str, expiry_hours: int = 1) -> str:
    """Generate a SAS URL for an interview file"""
    sas_token = generate_blob_sas(
        account_name=blob_service.account_name,
        container_name=AZURE_INTERVIEW_CONTAINER,
        blob_name=filename,
        account_key=blob_service.credential.account_key,
        permission=BlobSasPermissions(read=True),
        expiry=datetime.utcnow() + timedelta(hours=expiry_hours)
    )
    
    blob_url = f"https://{blob_service.account_name}.blob.core.windows.net/{AZURE_INTERVIEW_CONTAINER}/{filename}"
    return f"{blob_url}?{sas_token}"


def get_file_from_interview_container(filename: str) -> bytes:
    try:
        blob_client = interview_container_client.get_blob_client(filename)
        return blob_client.download_blob().readall()
    except Exception as e:
        print(f"Error getting file from interview container: {str(e)}")
        raise

async def upload_file_to_interview_async(file_bytes, filename):
    loop = asyncio.get_running_loop()
    try:
        blob_client = interview_container_client.get_blob_client(filename)
        await loop.run_in_executor(None, lambda: blob_client.upload_blob(file_bytes, overwrite=True))
        _record_interview_transcript_upload(filename, blob_client)
        logger.info("File '%s' uploaded to interview container successfully", filename)
        return blob_client.url
    except Exception as e:
        logger.error("Error uploading '%s' to interview container: %s", filename, e)
        raise


def upload_file_to_interview(file_bytes, filename):
    try:
        blob_client = interview_container_client.get_blob_client(filename)
        blob_client.upload_blob(file_bytes, overwrite=True)
        _record_interview_transcript_upload(filename, blob_client)
        print(f"File {filename} uploaded to interview container successfully")
        return blob_client.url
    except Exception as e:
        print(f"Error uploading to interview container: {str(e)}")
        raise


def delete_file_from_interview(filename):
    try:
        interview_container_client.delete_blob(filename)
        print(f"File {filename} deleted from interview container")
    except Exception as e:
        print(f"Error deleting from interview container: {str(e)}")
        raise


def get_file_from_interview_container(filename: str) -> bytes:
    try:
        blob_client = interview_container_client.get_blob_client(filename)
        return blob_client.download_blob().readall()
    except Exception as e:
        # Don't log "BlobNotFound" errors - they're expected for optional files
        if "BlobNotFound" not in str(e):
            print(f"Error getting file from interview container: {str(e)}")
        raise


def list_interview_files():
    global BLOB_OPERATION_COUNT
    BLOB_OPERATION_COUNT += 1
    try:
        blobs = interview_container_client.list_blobs()
        files = [blob.name for blob in blobs]
        print(f"Interview container files: {files}")
        return files
    except Exception as e:
        print(f"Error listing interview files: {str(e)}")
        return []


def get_evaluation_report_blob_name(
    blob_name: Optional[str] = None,
    blob_url: Optional[str] = None,
) -> Optional[str]:
    if blob_name:
        return blob_name
    if not blob_url:
        return None

    path = unquote(urlparse(blob_url).path).lstrip("/")
    container_name, separator, name = path.partition("/")
    if separator and container_name in {
        AZURE_BLOB_EVALUATIONS_CONTAINER,
        AZURE_INTERVIEW_CONTAINER,
        LEGACY_INTERVIEW_CONTAINER,
    }:
        return name or None
    return None


def generate_evaluation_report_sas_url(filename: str, expiry_hours: int = 1) -> str:
    available_containers = [
        (evaluation_container_client, AZURE_BLOB_EVALUATIONS_CONTAINER),
        (interview_container_client, AZURE_INTERVIEW_CONTAINER),
    ]
    if LEGACY_INTERVIEW_CONTAINER != AZURE_INTERVIEW_CONTAINER:
        available_containers.append((
            blob_service.get_container_client(LEGACY_INTERVIEW_CONTAINER),
            LEGACY_INTERVIEW_CONTAINER,
        ))
    container_name = AZURE_BLOB_EVALUATIONS_CONTAINER
    for candidate_container, candidate_name in available_containers:
        if candidate_container.get_blob_client(filename).exists():
            container_name = candidate_name
            break

    sas_token = generate_blob_sas(
        account_name=blob_service.account_name,
        container_name=container_name,
        blob_name=filename,
        account_key=blob_service.credential.account_key,
        permission=BlobSasPermissions(read=True),
        expiry=datetime.utcnow() + timedelta(hours=expiry_hours)
    )
    blob_url = f"https://{blob_service.account_name}.blob.core.windows.net/{container_name}/{filename}"
    return f"{blob_url}?{sas_token}"


def get_file_from_evaluation_report(filename: str) -> bytes:
    candidates = [evaluation_container_client]
    if AZURE_INTERVIEW_CONTAINER != AZURE_BLOB_EVALUATIONS_CONTAINER:
        candidates.append(interview_container_client)
    if LEGACY_INTERVIEW_CONTAINER not in {
        AZURE_INTERVIEW_CONTAINER,
        AZURE_BLOB_EVALUATIONS_CONTAINER,
    }:
        candidates.append(blob_service.get_container_client(LEGACY_INTERVIEW_CONTAINER))

    last_not_found = None
    for container_client in candidates:
        try:
            return container_client.get_blob_client(filename).download_blob().readall()
        except Exception as error:
            if (
                getattr(error, "status_code", None) != 404
                and getattr(error, "error_code", None) != "BlobNotFound"
            ):
                raise
            last_not_found = error
    if last_not_found:
        raise last_not_found

    raise FileNotFoundError(f"Evaluation report '{filename}' was not found")


def find_evaluation_report_file(
    resume_id: str,
    blob_name: Optional[str] = None,
    blob_url: Optional[str] = None,
) -> Tuple[Optional[str], Optional[bytes]]:
    candidate_names = []
    resolved_name = get_evaluation_report_blob_name(blob_name, blob_url)
    if resolved_name:
        candidate_names.append(resolved_name)

    for candidate_name in candidate_names:
        try:
            return candidate_name, get_file_from_evaluation_report(candidate_name)
        except Exception as error:
            if (
                getattr(error, "status_code", None) != 404
                and getattr(error, "error_code", None) != "BlobNotFound"
            ):
                raise

    matching_names = [
        name for name in list_evaluation_report_files()
        if resume_id in name and name.lower().endswith(".pdf") and "evaluation" in name.lower()
    ]
    for candidate_name in sorted(matching_names, reverse=True):
        try:
            return candidate_name, get_file_from_evaluation_report(candidate_name)
        except Exception as error:
            if (
                getattr(error, "status_code", None) != 404
                and getattr(error, "error_code", None) != "BlobNotFound"
            ):
                raise
    return None, None


def list_evaluation_report_files() -> List[str]:
    global BLOB_OPERATION_COUNT
    BLOB_OPERATION_COUNT += 1
    files = [
        blob.name for blob in evaluation_container_client.list_blobs()
    ]
    if AZURE_BLOB_EVALUATIONS_CONTAINER != AZURE_INTERVIEW_CONTAINER:
        files.extend(blob.name for blob in interview_container_client.list_blobs())
    if LEGACY_INTERVIEW_CONTAINER not in {
        AZURE_INTERVIEW_CONTAINER,
        AZURE_BLOB_EVALUATIONS_CONTAINER,
    }:
        legacy_container = blob_service.get_container_client(LEGACY_INTERVIEW_CONTAINER)
        if legacy_container.exists():
            files.extend(blob.name for blob in legacy_container.list_blobs())
    return files


# =============================================================================
# SCREENING REPORTS CONTAINER OPERATIONS
# =============================================================================

def generate_screening_report_sas_url(filename: str, expiry_hours: int = 1) -> str:
    """Generate a SAS URL for a screening report file"""
    sas_token = generate_blob_sas(
        account_name=blob_service.account_name,
        container_name=AZURE_SCREENING_REPORTS_CONTAINER,
        blob_name=filename,
        account_key=blob_service.credential.account_key,
        permission=BlobSasPermissions(read=True),
        expiry=datetime.utcnow() + timedelta(hours=expiry_hours)
    )
    
    blob_url = f"https://{blob_service.account_name}.blob.core.windows.net/{AZURE_SCREENING_REPORTS_CONTAINER}/{filename}"
    return f"{blob_url}?{sas_token}"


async def upload_file_to_screening_reports_async(file_bytes, filename):
    """Async version of upload_file_to_screening_reports"""
    loop = asyncio.get_event_loop()
    try:
        blob_client = screening_container_client.get_blob_client(filename)
        await loop.run_in_executor(None, lambda: blob_client.upload_blob(file_bytes, overwrite=True))
        print(f"File {filename} uploaded to screening reports container successfully")
        return blob_client.url
    except Exception as e:
        print(f"Error uploading to screening reports container: {str(e)}")
        raise


def upload_file_to_screening_reports(file_bytes, filename):
    """Synchronous version for backward compatibility"""
    try:
        blob_client = screening_container_client.get_blob_client(filename)
        blob_client.upload_blob(file_bytes, overwrite=True)
        print(f"File {filename} uploaded to screening reports container successfully")
        return blob_client.url
    except Exception as e:
        print(f"Error uploading to screening reports container: {str(e)}")
        raise


def delete_file_from_screening_reports(filename):
    try:
        screening_container_client.delete_blob(filename)
        print(f"File {filename} deleted from screening reports container")
    except Exception as e:
        print(f"Error deleting from screening reports container: {str(e)}")
        raise


def get_file_from_screening_reports(filename):
    try:
        blob_client = screening_container_client.get_blob_client(filename)
        return blob_client.download_blob().readall()
    except Exception as e:
        print(f"Error getting file from screening reports container: {str(e)}")
        raise


def list_screening_reports_files():
    global BLOB_OPERATION_COUNT
    BLOB_OPERATION_COUNT += 1
    try:
        blobs = screening_container_client.list_blobs()
        files = [blob.name for blob in blobs]
        print(f"Screening reports container files: {files}")
        return files
    except Exception as e:
        print(f"Error listing screening reports files: {str(e)}")
        return []
