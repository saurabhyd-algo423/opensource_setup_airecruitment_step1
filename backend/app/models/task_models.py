from pydantic import BaseModel
from typing import List, Optional, Dict, Any
from enum import Enum
import uuid
from datetime import datetime

class ProcessingStage(str, Enum):
    PENDING = "pending"
    BLOB_UPLOAD = "blob_upload"
    TEXT_EXTRACTION = "text_extraction"
    EMBEDDING = "embedding"
    METADATA_EXTRACTION = "metadata_extraction"
    VECTOR_UPLOAD = "vector_upload"
    COMPLETED = "completed"
    FAILED = "failed"

class ContactInfo(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    linkedin: Optional[str] = None
    location: Optional[str] = None
    github: Optional[str] = None

class EducationEntry(BaseModel):
    degree: Optional[str] = None
    institution: Optional[str] = None
    year: Optional[str] = None

class ExperienceEntry(BaseModel):
    title: Optional[str] = None
    company: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    is_present: bool = False
    description: Optional[str] = None
    technologies: List[str] = []
    duration_months: int = 0

class ProjectEntry(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    technologies: List[str] = []

class CertificationEntry(BaseModel):
    name: Optional[str] = None
    issuer: Optional[str] = None
    year: Optional[str] = None
    link: Optional[str] = None

class EducationDetails(BaseModel):
    doctorate: Optional[EducationEntry] = None
    postgraduation: Optional[EducationEntry] = None
    graduation: Optional[EducationEntry] = None
    diploma: Optional[EducationEntry] = None
    twelfth: Optional[EducationEntry] = None
    tenth: Optional[EducationEntry] = None
    other_certifications: List[CertificationEntry] = []

class Skills(BaseModel):
    skills: List[str] = []

class ParsedResume(BaseModel):
    file_name: str
    raw_text: str
    parsed_date: datetime = datetime.now()
    extraction_method: str = "enterprise_pipeline_v3"
    extraction_confidence: float = 0.99
    resume_version: str = "1.0"
    
    candidate_name: Optional[str] = None
    summary: Optional[str] = None
    contact: ContactInfo = ContactInfo()
    skills: Skills = Skills()
    experience: List[ExperienceEntry] = []
    projects: List[ProjectEntry] = []
    education: EducationDetails = EducationDetails()
    certifications: List[CertificationEntry] = []
    other: Dict[str, Any] = {}
    tools: List[str] = []
    total_experience_months: int = 0

class FileProgress(BaseModel):
    file_id: str = str(uuid.uuid4())
    filename: str
    current_stage: ProcessingStage = ProcessingStage.PENDING
    progress: int = 0  # 0-100
    resume_id: Optional[str] = None
    error: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None

class TaskStatus(BaseModel):
    task_id: str
    total_files: int
    overall_progress: int  # 0-100
    files: List[FileProgress]
    created_at: float
    updated_at: float

class TaskResponse(BaseModel):
    task_id: str
    message: str
    total_files: int

class ProgressUpdate(BaseModel):
    task_id: str
    file_id: str
    filename: str
    stage: ProcessingStage
    progress: int
    resume_id: Optional[str] = None
    jd_id: Optional[str] = None
    jd_uploaded_at: Optional[str] = None
    error: Optional[str] = None

class DeleteAllResponse(BaseModel):
    message: str
    total_deleted: int
    total_failed: int
    failed_items: list

class ScreeningResult(BaseModel):
    jd_id: str
    screened_resumes: List[Dict[str, Any]]  # Will store the complete match response for each resume
    last_updated: datetime = datetime.now()
    total_screened: int

class ResumeUploadRequest(BaseModel):
    jd_id: str

class AvatarConfig(BaseModel):
    AVATAR_CHARACTER: str
    AVATAR_STYLE: str
    TTS_VOICE: str
