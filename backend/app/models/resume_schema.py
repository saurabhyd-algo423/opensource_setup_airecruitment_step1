from typing import Optional, List
from pydantic import BaseModel, Field


class PersonalInformation(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    location: Optional[str] = None
    linkedin: Optional[str] = None
    github: Optional[str] = None
    portfolio: Optional[str] = None


class ExperienceProject(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None

    # Unique technologies used specifically in this project
    technologies: List[str] = Field(default_factory=list)

    achievements: List[str] = Field(default_factory=list)


class Experience(BaseModel):
    company: Optional[str] = None
    job_title: Optional[str] = None
    location: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None

    description: List[str] = Field(default_factory=list)

    # Unique technologies explicitly used in this employment
    technologies: List[str] = Field(default_factory=list)

    achievements: List[str] = Field(default_factory=list)

    projects: List[ExperienceProject] = Field(default_factory=list)


class Education(BaseModel):
    institution: Optional[str] = None
    degree: Optional[str] = None
    field_of_study: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    grade: Optional[str] = None


class Project(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None

    # Unique technologies explicitly used in this project
    technologies: List[str] = Field(default_factory=list)

    role: Optional[str] = None
    url: Optional[str] = None


class Skills(BaseModel):
    programming_languages: List[str] = Field(default_factory=list)
    frameworks: List[str] = Field(default_factory=list)
    libraries: List[str] = Field(default_factory=list)
    databases: List[str] = Field(default_factory=list)
    cloud: List[str] = Field(default_factory=list)
    ai_ml: List[str] = Field(default_factory=list)
    tools: List[str] = Field(default_factory=list)
    soft_skills: List[str] = Field(default_factory=list)


class Certification(BaseModel):
    name: Optional[str] = None
    issuer: Optional[str] = None
    url: Optional[str] = None


class DocumentLink(BaseModel):
    document_type: Optional[str] = None
    url: Optional[str] = None


class Resume(BaseModel):
    personal_information: PersonalInformation

    summary: Optional[str] = None

    skills: Skills

    experience: List[Experience] = Field(default_factory=list)

    education: List[Education] = Field(default_factory=list)

    projects: List[Project] = Field(default_factory=list)

    certifications: List[Certification] = Field(default_factory=list)

    document_links: List[DocumentLink] = Field(default_factory=list)

    languages: List[str] = Field(default_factory=list)

    awards: List[str] = Field(default_factory=list)

    publications: List[str] = Field(default_factory=list)

    domains: List[str] = Field(default_factory=list)

    roles: List[str] = Field(default_factory=list)