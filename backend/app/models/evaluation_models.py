"""Pydantic models for evaluation data"""
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime


class SkillScore(BaseModel):
    """Individual skill with score"""
    name: str = Field(..., min_length=1, max_length=100, description="Skill name")
    score: int = Field(..., ge=0, le=100, description="Skill score 0-100")


class CandidateData(BaseModel):
    """Candidate information for evaluation"""
    id: str
    name: str
    email: Optional[str] = None
    location: Optional[str] = None
    jobRole: Optional[str] = None
    resumeUrl: Optional[str] = None


class EvaluationReport(BaseModel):
    """Complete evaluation report"""
    candidateData: CandidateData
    overallResult: str = Field(..., description="Overall interview result summary")
    technicalSkills: List[SkillScore] = Field(..., description="Technical skills with scores")
    softSkills: List[SkillScore] = Field(..., description="Soft skills with scores")
    technicalQualitative: str = Field(default="", description="Qualitative technical analysis")
    softSkillsQualitative: str = Field(default="", description="Qualitative soft skills analysis")
    technical_average: float = Field(default=0.0, description="Average technical score")
    soft_skills_average: float = Field(default=0.0, description="Average soft skills score")
    overall_score: float = Field(default=0.0, description="Overall weighted score")
    evaluation_date: str = Field(default_factory=lambda: datetime.now().isoformat())


class EvaluationResponse(BaseModel):
    """Response model for evaluation API"""
    success: bool
    resume_id: str
    evaluation: Optional[EvaluationReport] = None
    error: Optional[str] = None
    processing_time_seconds: float


class CompletedResumeResponse(BaseModel):
    """Response model for completed candidates"""
    id: str
    candidate_name: Optional[str] = None
    state: str
    interview_link: Optional[str] = None
    jd_id: Optional[str] = None
    evaluation: Optional[EvaluationReport] = None
    pdf_url: Optional[str] = None
    rejected_at: Optional[str] = None
    rejected_stage: Optional[str] = None
    reject_reason: Optional[str] = None
    rejected_by: Optional[str] = None
    final_decision: Optional[str] = None
    decision_at: Optional[str] = None
    decision_by: Optional[str] = None
    reschedule_count: Optional[int] = None
    interview_cancelled_at: Optional[str] = None
