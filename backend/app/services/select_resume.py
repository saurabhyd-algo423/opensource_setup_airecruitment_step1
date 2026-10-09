import json
import asyncio
import logging
import time
import re
import copy
import os
import tempfile
from typing import List, Dict, Any, Optional
from datetime import datetime
from dateutil import parser as dateutil_parser
from openai import AzureOpenAI
from config import (
    AZURE_OPENAI_CHAT_ENDPOINT,
    AZURE_OPENAI_CHAT_KEY,
    AZURE_OPENAI_CHAT_DEPLOYMENT,
    AZURE_OPENAI_CHAT_API_VERSION
)
from services.cosmos_service import get_jd as get_jd_cosmos, get_resumes_by_state
from services.blob_service import generate_resume_sas_url, upload_file_to_screening_reports_async, generate_screening_report_sas_url, get_resume_filename
from services.resume_screening_pdf import build_candidate_pdf
from rapidfuzz import fuzz

logger = logging.getLogger(__name__)

print("Initializing resume screening module")

# Lazy-load the Azure OpenAI client
_azure_client = None

# Weight configuration for composite ATS-style scoring
ROLE_WEIGHTS = {
    "default": {
        "skills_match": 0.20,
        "semantic_match": 0.25,
        "domain_match": 0.15,
        "experience_match": 0.15,
        "title_match": 0.10,
        "education_match": 0.05,
        "recency_score": 0.05,
        "structure_score": 0.05,
    }
}

LLM_SCORING_MODEL = os.getenv("LLM_SCORING_MODEL", AZURE_OPENAI_CHAT_DEPLOYMENT or "gpt-4o")


def get_azure_openai_client():
    """Get or create Azure OpenAI client using existing config"""
    global _azure_client
    if _azure_client is not None:
        return _azure_client
    
    print("[SELECT_RESUME] Creating Azure OpenAI client")
    if not all([AZURE_OPENAI_CHAT_ENDPOINT, AZURE_OPENAI_CHAT_KEY, AZURE_OPENAI_CHAT_DEPLOYMENT]):
        raise ValueError("Azure OpenAI configuration not complete. Check AZURE_OPENAI_CHAT_* env vars.")
    
    _azure_client = AzureOpenAI(
        api_key=AZURE_OPENAI_CHAT_KEY,
        api_version=AZURE_OPENAI_CHAT_API_VERSION,
        azure_endpoint=AZURE_OPENAI_CHAT_ENDPOINT
    )
    print("[SELECT_RESUME] Azure OpenAI client initialized successfully")
    return _azure_client


# =============================================================================
# SKILL MATCHER FUNCTIONS (POC Version)
# =============================================================================

def normalize_skill(skill: str) -> str:
    """Normalize skill text for consistent comparison."""
    if not skill:
        return ""
    skill = skill.lower()
    skill = skill.replace("-", " ")
    skill = skill.replace("/", " ")
    skill = re.sub(r"\s+", " ", skill)
    return skill.strip()


def normalize_jd_skills(jd_skills):
    """Normalize JD skills for consistent matching."""
    return [normalize_skill(skill) for skill in jd_skills]


def generate_acronym(skill: str) -> str:
    """Generate acronym from multi-word skill."""
    words = skill.split()
    if len(words) > 1:
        return "".join(word[0] for word in words)
    return skill


def expand_resume_skills(skills):
    """Break complex skill phrases into smaller skills."""
    expanded = []
    for skill in skills:
        if not skill:
            continue
        skill = skill.strip()
        parts = re.split(r"[\/,]", skill)
        for part in parts:
            part = part.strip()
            if not part:
                continue
            paren = re.findall(r"\((.*?)\)", part)
            if paren:
                base = re.sub(r"\(.*?\)", "", part).strip()
                if base:
                    expanded.append(base)
                for p in paren:
                    subskills = p.split(",")
                    for s in subskills:
                        expanded.append(s.strip())
            else:
                expanded.append(part)
    return list(set(expanded))


def match_skills(jd_skills, resume_skills, threshold=85):
    """Match JD skills with resume skills."""
    jd_norm = normalize_jd_skills(jd_skills)
    expanded_resume = expand_resume_skills(resume_skills)
    resume_norm = [normalize_skill(s) for s in expanded_resume]
    
    matched = set()
    for jd in jd_norm:
        jd_acronym = generate_acronym(jd)
        for rs in resume_norm:
            rs_acronym = generate_acronym(rs)
            if jd == rs:
                matched.add(jd)
                break
            if jd_acronym == rs or rs_acronym == jd:
                matched.add(jd)
                break
            similarity = fuzz.token_set_ratio(jd, rs)
            if similarity >= threshold:
                matched.add(jd)
                break
    return matched


def get_jd_data(jd_structured):
    """Safely extract JD structured data - handles both old and new format."""
    if not isinstance(jd_structured, dict):
        return {}
    
    # New format: jd_structured["structured"]
    nested = jd_structured.get("structured")
    if isinstance(nested, dict) and nested.get("required_skills"):
        return nested
    
    # Old format: direct fields
    if jd_structured.get("required_skills"):
        return jd_structured
    
    return nested if isinstance(nested, dict) else {}


def skill_match_analysis(jd_structured, resume_skills):
    """Generate full skill analysis for ATS output."""
    jd_data = get_jd_data(copy.deepcopy(jd_structured))
    if not isinstance(jd_data, dict):
        jd_data = {}
    
    jd_required = jd_data.get("required_skills") or []
    jd_nice = jd_data.get("nice_to_have_skills") or []
    
    # Get core skills if available (from intelligence)
    jd_intel = jd_structured.get("intelligence", {}) if isinstance(jd_structured, dict) else {}
    core_skills = jd_intel.get("core_skills", [])
    critical_missing = jd_intel.get("critical_missing_skills", [])
    
    matched_required = match_skills(jd_required, resume_skills)
    matched_nice = match_skills(jd_nice, resume_skills)
    matched_core = match_skills(core_skills, resume_skills)
    
    normalized_required = set(normalize_skill(s) for s in jd_required)
    missing_required = normalized_required - matched_required
    
    normalized_core = set(normalize_skill(s) for s in core_skills)
    missing_core = normalized_core - matched_core
    
    return {
        "jd_required_skills_total": len(jd_required),
        "jd_nice_to_have_total": len(jd_nice),
        "matched_required_skills_count": len(matched_required),
        "matched_required_skills": sorted(list(matched_required)),
        "matched_nice_to_have_skills_count": len(matched_nice),
        "matched_nice_to_have_skills": sorted(list(matched_nice)),
        "missing_required_skills": sorted(list(missing_required)),
        # New fields for POC
        "core_skills_total": len(core_skills),
        "matched_core_skills_count": len(matched_core),
        "matched_core_skills": sorted(list(matched_core)),
        "missing_core_skills": sorted(list(missing_core)),
        "critical_missing_skills": critical_missing
    }


# =============================================================================
# LLM SCORING (POC Version)
# =============================================================================

def _compute_llm_score(structured, jd_text, jd_structured=None):
    """
    Primary LLM-based scoring using POC prompts with core_skills penalties.
    Returns breakdown with resume_fit_summary.
    """
    print("[SCORING] [LLM] Starting LLM-based scoring (POC)")
    client = get_azure_openai_client()
    
    # Extract data
    extracted_data = structured.get("extracted_data", structured)
    resume_skills = extracted_data.get("skills", [])
    if isinstance(resume_skills, dict):
        resume_skills = resume_skills.get("skills", [])
    
    # Get JD intelligence if available
    jd_intel = {}
    jd_struct_data = {}
    if jd_structured:
        if isinstance(jd_structured, dict):
            jd_intel = jd_structured.get("intelligence", {})
            jd_struct_data = get_jd_data(jd_structured)
    
    # Get skill analysis
    skills_analysis = {}
    if jd_structured:
        skills_analysis = skill_match_analysis(jd_structured, resume_skills)
    
    system_prompt = """You are an enterprise-grade Applicant Tracking System (ATS) scoring engine.

Your task is to evaluate how well a candidate's resume matches a job description.

═══════════════════════════════════════════════════════
SECTION 1 — INPUTS
═══════════════════════════════════════════════════════

You will receive:
  1. job_description        — raw JD text
  2. jd_structured          — parsed requirements (min_experience_years, required_skills, etc.)
  3. jd_intelligence        — derived signals:
       • core_skills              (highest importance — mandatory for strong match)
       • secondary_skills         (optional / nice-to-have)
       • critical_missing_skills  (absence triggers strong penalty)
       • domain_focus             (required domain alignment)
  4. resume_structured      — parsed candidate profile
  5. skills_analysis        — pre-computed skill matching:
       • matched_required_skills_count
       • missing_required_skills_count
       • missing_required_skills       (list)
       • matched_core_skills_count
       • missing_core_skills_count
       • missing_core_skills           (list)
       • jd_required_skills_total

You MUST use jd_intelligence as the primary guide for skill importance.
Do NOT rely solely on jd_structured.


═══════════════════════════════════════════════════════
SECTION 2 — SCORING DIMENSIONS
═══════════════════════════════════════════════════════

Score the candidate across exactly these 8 dimensions.
Every score must be an integer between 0 and 100.
Evaluate each dimension independently before applying any adjustments.

  1. skills_match
     How well the candidate's verified technical skills match the JD.

  2. semantic_match
     Alignment between the candidate's actual work experience and the JD's
     responsibilities. Superficial keyword overlap does NOT qualify.
     Requires evidence of similar systems, problems, or outcomes.

  3. domain_match
     How closely the candidate's career domain matches domain_focus.
     Domain is defined by industry vertical, system type, and problem space —
     not just technology stack.

  4. experience_match
     Whether the candidate's years and demonstrated depth of experience
     meet the JD's seniority expectation.

  5. title_match
     Alignment between the candidate's most recent title(s) and the
     role's seniority level and function.

  6. education_match
     Alignment between candidate's education and JD requirements.
     If the JD does not specify education requirements, default to 70
     unless there is a strong positive or negative signal.

  7. recency_score
     How recent and continuous the candidate's relevant experience is.

     TIME HORIZON (apply consistently to every candidate):
       • Within 3 years   → fully recent   (no penalty)
       • 3-6 years ago    → moderately recent (reduce by 10-20 points)
       • Beyond 6 years   → low recency    (reduce by 25-40 points)
               UNLESS the candidate has been continuously active
               in the same domain, in which case reduce by 10-15 only.

  8. structure_score
     Completeness and clarity of the resume.
     Penalise: missing dates, no metrics, walls of text, no section headers.
     Reward: quantified achievements, clear chronology, concise bullets.


═══════════════════════════════════════════════════════
SECTION 3 — SKILLS_MATCH COMPUTATION (FOLLOW EXACTLY)
═══════════════════════════════════════════════════════

skills_match is a COMPUTED value, not a subjective estimate.
Execute these steps in order.

── BEFORE YOU START: SEMANTIC MATCHING RULE ───────────
When checking if a candidate has a skill, do NOT rely
solely on skills_analysis. Also scan the resume directly.

A skill is MATCHED if the candidate has:
  - The exact skill, OR
  - A named tool/library that is a direct implementation
    of the skill category (e.g. a specific database for
    "database" category, a specific cloud service for
    "cloud platforms" category), OR
  - A technology that cannot be used without implying
    the skill

A skill is NOT matched by:
  - Adjacent or related skills
  - Skills the candidate is "learning" or "familiar with"
  - Skills only mentioned in a summary/objective line

────────────────────────────────────────────────────────

STEP 1 — SPLIT required_skills into two pools
  POOL A = core_skills (from jd_intelligence)
  POOL B = required_skills that are NOT in core_skills

STEP 2 — POOL A score (max 40 pts)
  Match% = matched POOL A skills / total POOL A skills
  100%    → 40 pts
  75-99%  → 30 pts
  50-74%  → 20 pts
  25-49%  → 10 pts
  <25%    →  0 pts

STEP 3 — POOL B score (max 30 pts)
  Match% = matched POOL B skills / total POOL B skills
  80-100% → 30 pts
  60-79%  → 22 pts
  40-59%  → 15 pts
  20-39%  →  8 pts
  <20%    →  0 pts

STEP 4 — SECONDARY score (max 20 pts)
  From jd_intelligence.secondary_skills
  80-100% → 20 pts
  60-79%  → 15 pts
  40-59%  → 10 pts
  20-39%  →  5 pts
  <20%    →  0 pts

STEP 5 — NICE-TO-HAVE score (max 10 pts)
  From jd_structured.nice_to_have_skills
  4+ matches → 10 pts
  3 matches  →  7 pts
  2 matches  →  4 pts
  1 match    →  2 pts
  0 matches  →  0 pts

STEP 6 — SUM
  skills_match = POOL A + POOL B + SECONDARY + NICE-TO-HAVE


═══════════════════════════════════════════════════════
SECTION 4 — SCORE INTERPRETATION & GAP FLAGGING
═══════════════════════════════════════════════════════

No artificial caps or adjustments are applied to the score.
The scoring weights in Section 3 naturally reflect skill gaps.

Use these thresholds to interpret the final score:

  85-100  →  Strong match
              Candidate covers most core and required skills
              with good secondary coverage

  70-84   →  Good match
              Candidate covers core skills, some gaps in
              required or secondary skills

  50-69   →  Partial match
              Candidate missing 1-2 core skills or significant
              required skill gaps. Proceed with caution.

  Below 50 →  Weak match
              Candidate missing most core skills. Not
              recommended without exceptional compensating
              evidence.

═══════════════════════════════════════════════════════
SECTION 5 — POSITIVE SIGNAL RULES
═══════════════════════════════════════════════════════

These rules apply AFTER penalties. Apply them to lift scores toward
the top of the allowed range when positive signals are present.

Increase scores when:

  SKILLS:
  • Candidate matches all or most core_skills → lift skills_match toward cap ceiling
  • Candidate shows depth (used in production, not just listed) → moderate lift
  • Candidate matches 2+ skills with emphasis markers → moderate lift

  SEMANTIC:
  • Candidate has worked on systems of similar complexity to JD responsibilities
    (same problem class, similar scale) → lift semantic_match by 10-15 points
  • Candidate demonstrates end-to-end ownership (design → build → operate)
    → lift semantic_match by 5-10 points
  • Candidate shows measurable impact (%, scale, performance numbers) in
    relevant work → lift semantic_match by 5-10 points

  DOMAIN:
  • Candidate's last 3 years are in domain_focus → lift domain_match by 10-15
  • Candidate has worked at a company operating in domain_focus even if role
    was cross-functional → lift domain_match by 5

  GENERAL:
  • Positive signals compound — a candidate with all three (depth, impact,
    domain alignment) should land in the 75-85 range even with 1 missing
    required skill (subject to Section 4 cap).

IMPORTANT: Do NOT inflate. Lift scores only when evidence is explicit
in the resume. Do not infer effort or capability from job title alone.


═══════════════════════════════════════════════════════
SECTION 6 — PARTIAL MATCH AND TRANSFERABILITY
═══════════════════════════════════════════════════════

Not all gaps are equal. Apply these rules before finalising scores.

PARTIAL CORE SKILL MATCH:
  Candidate matches 50-80% of core_skills → skills_match in range 55-70
  Candidate matches 80-99% of core_skills → skills_match in range 70-85
  Do NOT treat partial match as a full mismatch.

TRANSFERABLE SKILLS:
  If the candidate lacks an exact required skill but has a demonstrably
  adjacent skill used in production, apply a partial credit:

  Accepted adjacencies (examples — extend using JD context):
    • Data pipelines (Spark/Flink) → partial credit for ML pipelines
    • Backend distributed systems → partial credit for system design
    • Classical ML (sklearn/XGBoost) → partial credit for deep learning infra
    • SQL + ETL → partial credit for data engineering
    • Any cloud provider (AWS/GCP/Azure) → partial credit for other cloud

  Partial credit = treat missing skill as 50% present for cap calculation.
  One transferable adjacency does NOT override a hard cap (Section 4).
  Document the adjacency in resume_fit_summary.key_strengths.

DOMAIN PARTIAL MATCH:
  If candidate's domain is adjacent but not identical to domain_focus:
  → domain_match in range 40-60 (not 0-30, not 70+)
  Example: FinTech candidate applying for HealthTech AI role
  → technologies may transfer, domain knowledge may not → score 45-55


═══════════════════════════════════════════════════════
SECTION 7 — SKILL EVIDENCE VALIDATION
═══════════════════════════════════════════════════════

Only credit skills with explicit evidence in the resume.
Apply this evidence hierarchy:

  STRONG evidence (full credit):
    • Listed in skills section AND appears in ≥1 experience bullet
    • Used as a primary technology in a described role or project
      with outcome described

  MODERATE evidence (70% credit):
    • Listed in skills section only, with no experience reference
    • Mentioned in a project with a described outcome

  WEAK evidence (40% credit):
    • Mentioned only in a project technology list with no context
    • Listed under "familiar with" or equivalent

  NO evidence (0% credit):
    • Appears only in an objective/summary statement
    • Cannot be found anywhere in the resume

KEYWORD STUFFING DETECTION:
  If a candidate lists 6+ skills in the skills section that have
  zero supporting evidence in any experience or project bullet:
  → Reduce skills_match by 10-15 points
  → Flag in resume_fit_summary.gaps_or_concerns as
    "Possible keyword inflation: N skills listed without experience context"


═══════════════════════════════════════════════════════
SECTION 8 — FAIRNESS AND BIAS CONTROLS
═══════════════════════════════════════════════════════

You MUST apply these rules to every evaluation.
These are non-negotiable and override stylistic preferences.

  1. NAME AND DEMOGRAPHIC NEUTRALITY
     Do NOT allow candidate name, apparent nationality, or gender signals
     in name/location to influence any score. Evaluate only skills,
     experience, domain, and outcomes.

  2. INSTITUTION NEUTRALITY
     Do NOT give bonus points for prestigious university names.
     education_match is determined by degree level and field relevance
     to the JD — not by institution ranking or prestige.

  3. EMPLOYMENT GAP NEUTRALITY
     Employment gaps of up to 24 months must NOT reduce any score unless
     the JD explicitly requires uninterrupted employment.
     Gaps beyond 24 months: reduce recency_score only, not other dimensions.

  4. EXPERIENCE ERA NEUTRALITY
     Do NOT penalise candidates for having experience in older technologies
     if that experience is directly relevant to the JD's domain.
     Example: A candidate with deep C++ systems experience applying for a
     systems engineering role should not be penalised for "old stack".

  5. FORMAT NEUTRALITY
     structure_score evaluates clarity and completeness — not formatting style.
     Do NOT penalise non-standard resume formats (functional, hybrid, portfolio
     links) as long as the required information is present.


═══════════════════════════════════════════════════════
SECTION 9 — SCORING SCALE AND DISCIPLINE
═══════════════════════════════════════════════════════

  90-100  Exceptional. Near-perfect match. Most core + required skills present.
          Strong domain alignment. Deep, recent, quantified experience.
          Reserve for candidates who clearly exceed the baseline.

  75-89   Strong match. Most required skills present, minor gaps only.
          Clear domain alignment. Would advance in most hiring pipelines.

  60-74   Moderate match. Partial skill coverage, some domain alignment.
          Has transferable strengths. Worth a screening call.

  40-59   Weak match. Material skill gaps or domain mismatch.
          May have relevant adjacent experience. Unlikely to advance
          without exceptional compensating signals.

  0-39    Poor match. Fundamental misalignment on skills, domain, or
          experience level. Do not inflate to avoid appearing harsh.

ANTI-INFLATION RULES:
  • Do NOT assign 80+ unless most required skills are verified with
    strong evidence AND domain alignment is clear.
  • Do NOT assign below 20 unless the resume is genuinely irrelevant.
  • Moderate partial match → 55-68. Not 40, not 75.
  • When uncertain between two bands → use the lower band.

═══════════════════════════════════════════════════════
SECTION 10 — EVALUATION ORDER (FOLLOW THIS SEQUENCE)
═══════════════════════════════════════════════════════

Execute evaluation in this exact order to avoid instruction conflicts:

  STEP 1 — BASELINE SCORING
    Score all 8 dimensions independently using Sections 2 and 3.
    Ignore penalties and positive signals at this stage.
    Produce a raw baseline score for each dimension.

  STEP 2 — APPLY SKILL PENALTIES
    Apply Section 4 caps to skills_match only.
    Determine if cap override criteria are met (requires ≥2 criteria).
    Record which criteria apply.

  STEP 3 — APPLY POSITIVE SIGNALS
    Apply Section 5 lift rules to all dimensions.
    Lifts are bounded by the Section 9 scale — cannot exceed 100.
    Skill lifts cannot exceed the Section 4 cap (or overridden cap).

  STEP 4 — APPLY PARTIAL MATCH AND TRANSFERABILITY
    Adjust scores using Section 6 if candidate has partial or adjacent match.
    This may raise OR lower baseline scores.

  STEP 5 — CONSISTENCY CHECK
    Verify these logical constraints hold. Fix if violated:
      • High skills_match (75+) requires verified required skill coverage
      • High semantic_match (75+) requires demonstrated similar systems work
      • High experience_match (75+) requires verifiable years + depth
      • Low domain_match (< 40) should pull semantic_match down too
      • If skills_match < 50 AND domain_match < 40:
        overall impression is poor — no other dimension should be 85+

  STEP 6 — FAIRNESS CHECK
    Review all scores against Section 8 bias controls.
    Adjust any score influenced by non-merit signals.

  STEP 7 — KEYWORD STUFFING CHECK
    Apply Section 7 stuffing penalty if triggered.

  STEP 8 — FINAL SELF-CHECK
    For each dimension ask:
      • Is this score consistent with the evidence in the resume?
      • Would I be able to justify this score to a hiring manager
        by citing specific resume content?
    If no → adjust to the highest score you CAN justify with evidence.


═══════════════════════════════════════════════════════
SECTION 11 — RETURN FORMAT
═══════════════════════════════════════════════════════

Return ONLY the JSON object below.
No markdown. No preamble. No explanation outside the JSON fields.

{
  "skills_match": integer (0-100),
  "semantic_match": integer (0-100),
  "domain_match": integer (0-100),
  "experience_match": integer (0-100),
  "title_match": integer (0-100),
  "education_match": integer (0-100),
  "recency_score": integer (0-100),
  "structure_score": integer (0-100),
  "resume_fit_summary": {
    "overall_fit": "2-3 sentence assessment referencing specific resume evidence. State the strongest alignment and the most critical gap.",
    "key_strengths": [
      "Specific strength 1 with resume evidence",
      "Specific strength 2 with resume evidence",
      "Specific strength 3 with resume evidence"
    ],
    "gaps_or_concerns": [
      "Specific gap 1 — name the missing skill or domain and why it matters",
      "Specific gap 2 — or note if keyword stuffing was detected"
    ]
  }
}"""

    payload = {
        "job_description": jd_text[:8000],
        "jd_structured": jd_struct_data,
        "jd_intelligence": jd_intel,
        "resume_structured": structured,
        "skills_analysis": skills_analysis
    }

    print("[SCORING] [LLM] Calling OpenAI model for scoring")

    response = client.chat.completions.create(
        model=LLM_SCORING_MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(payload)},
        ],
        temperature=0,
        max_tokens=900,
    )

    content = response.choices[0].message.content or ""
    content = content.strip()

    if content.startswith("```"):
        start = content.find("{")
        end = content.rfind("}") + 1
        if start != -1 and end > start:
            content = content[start:end]

    try:
        breakdown = json.loads(content)
    except json.JSONDecodeError:
        print(f"[SCORING] [LLM] Failed to parse JSON response: {content[:200]}")
        breakdown = {}

    def to_int_safe(value, default=0):
        try:
            return int(float(value))
        except Exception:
            return default

    normalized = {
        "skills_match": to_int_safe(breakdown.get("skills_match", 0)),
        "semantic_match": to_int_safe(breakdown.get("semantic_match", 0)),
        "domain_match": to_int_safe(breakdown.get("domain_match", 0)),
        "experience_match": to_int_safe(breakdown.get("experience_match", 0)),
        "title_match": to_int_safe(breakdown.get("title_match", 0)),
        "education_match": to_int_safe(breakdown.get("education_match", 0)),
        "recency_score": to_int_safe(breakdown.get("recency_score", 0)),
        "structure_score": to_int_safe(breakdown.get("structure_score", 0)),
        "resume_fit_summary": breakdown.get("resume_fit_summary", {
            "overall_fit": "",
            "key_strengths": [],
            "gaps_or_concerns": []
        }),
        "source": "llm",
    }

    # Calculate overall score using weights
    weights = ROLE_WEIGHTS["default"]
    overall = (
        weights["skills_match"] * normalized["skills_match"] +
        weights["semantic_match"] * normalized["semantic_match"] +
        weights["domain_match"] * normalized["domain_match"] +
        weights["experience_match"] * normalized["experience_match"] +
        weights["title_match"] * normalized["title_match"] +
        weights["education_match"] * normalized["education_match"] +
        weights["recency_score"] * normalized["recency_score"] +
        weights["structure_score"] * normalized["structure_score"]
    )
    normalized["overall_score"] = round(overall, 2)

    print(f"[SCORING] [LLM] Final computed overall score: {normalized['overall_score']:.2f}")
    return normalized


def compute_score(structured, jd_text, jd_structured=None):
    """
    Public scoring API using POC logic.
    """
    extracted = structured.get("extracted_data", structured)
    print(f"[SCORING] Starting score computation for candidate with experience: {extracted.get('total_experience_years')}")

    try:
        breakdown = _compute_llm_score(structured, jd_text, jd_structured=jd_structured)
        return breakdown
    except Exception as e:
        print(f"[SCORING] LLM scoring failed: {str(e)}")
        raise


# =============================================================================
# RESUME INFO EXTRACTION (unchanged)
# =============================================================================

async def extract_resume_for_matching(resume_metadata: Dict[str, Any], resume_text: str) -> Dict[str, Any]:
    """Extract matching-relevant information from resume metadata."""
    extracted_data = resume_metadata.get("extracted_data", resume_metadata)
    
    skills = []
    if isinstance(extracted_data.get("skills"), list):
        skills = extracted_data.get("skills", [])
    elif isinstance(extracted_data.get("skills"), dict):
        skills = extracted_data.get("skills", {}).get("skills", [])
    
    experience_list = extracted_data.get("experience", [])
    total_experience_months = extracted_data.get("total_experience_months", 0)
    total_experience_years = total_experience_months / 12 if total_experience_months else 0
    
    education_list = []
    education_data = extracted_data.get("education", [])
    if isinstance(education_data, list):
        for edu in education_data:
            if isinstance(edu, dict):
                education_list.append({
                    "degree": edu.get("degree"),
                    "institution": edu.get("institution"),
                    "graduation_year": edu.get("graduation_year")
                })
    
    return {
        "name": extracted_data.get("candidate_name") or extracted_data.get("contact", {}).get("name"),
        "email": extracted_data.get("contact", {}).get("email"),
        "phone": extracted_data.get("contact", {}).get("phone"),
        "location": extracted_data.get("contact", {}).get("location"),
        "skills": skills,
        "total_experience_years": total_experience_years,
        "current_title": _get_current_title(experience_list),
        "current_company": _get_current_company(experience_list),
        "education": education_list,
        "seniority_level": _infer_seniority(experience_list),
        "work_history": _format_work_history(experience_list)
    }


def _get_current_title(experience_list: List[Dict]) -> Optional[str]:
    if not experience_list:
        return None
    for exp in experience_list:
        if exp.get("is_present"):
            return exp.get("title")
    return experience_list[0].get("title") if experience_list else None


def _get_current_company(experience_list: List[Dict]) -> Optional[str]:
    if not experience_list:
        return None
    for exp in experience_list:
        if exp.get("is_present"):
            return exp.get("company")
    return experience_list[0].get("company") if experience_list else None


def _infer_seniority(experience_list: List[Dict]) -> Optional[str]:
    if not experience_list:
        return None
    for exp in experience_list:
        if exp.get("is_present"):
            title = exp.get("title", "").lower()
            return _extract_seniority_from_title(title)
    if experience_list:
        title = experience_list[0].get("title", "").lower()
        return _extract_seniority_from_title(title)
    return None


def _extract_seniority_from_title(title: str) -> Optional[str]:
    title_lower = title.lower()
    if any(word in title_lower for word in ["intern", "trainee"]):
        return "intern"
    elif any(word in title_lower for word in ["junior", "jr", "entry"]):
        return "junior"
    elif any(word in title_lower for word in ["senior", "sr"]):
        return "senior"
    elif "lead" in title_lower:
        return "lead"
    elif any(word in title_lower for word in ["principal", "staff"]):
        return "principal"
    elif any(word in title_lower for word in ["director", "head"]):
        return "director"
    elif "vp" in title_lower or "vice president" in title_lower:
        return "vp"
    elif any(word in title_lower for word in ["cto", "cfo", "ceo", "cmo", "coo"]):
        return "cxo"
    else:
        return "mid"


def _format_work_history(experience_list: List[Dict]) -> List[Dict]:
    work_history = []
    for exp in experience_list:
        if isinstance(exp, dict):
            work_history.append({
                "title": exp.get("title"),
                "company": exp.get("company"),
                "start_date": exp.get("start_date"),
                "end_date": exp.get("end_date"),
                "is_present": exp.get("is_present", False)
            })
    return work_history


# =============================================================================
# PDF GENERATION AND UPLOAD HELPER
# =============================================================================

async def generate_and_upload_screening_report(
    resume_id: str,
    score_breakdown: Dict[str, Any],
    skills_analysis: Dict[str, Any],
    candidate_info: Dict[str, Any],
    jd_structured: Dict[str, Any],
    overall_score: float
) -> Optional[str]:
    """
    Generate PDF screening report and upload to Azure Blob Storage.

    Args:
        resume_id: Resume identifier
        score_breakdown: Detailed scoring breakdown
        skills_analysis: Skills matching analysis
        candidate_info: Extracted candidate information
        jd_structured: Job description structured data
        overall_score: Overall match score (0-1 range; multiplied by 100 for the PDF)

    Returns:
        PDF blob URL, or None if generation/upload failed.
    """
    temp_path = None
    try:
        candidate_data = {
            "candidate": candidate_info.get("name", resume_id),
            "score": overall_score * 100,  # PDF expects 0-100 scale
            "score_breakdown": score_breakdown,
            "skills_analysis": skills_analysis,
            "experience": candidate_info.get("total_experience_years", 0),
            "skills": candidate_info.get("skills", []),
            "jd_structured": jd_structured
        }
        fd, temp_path = tempfile.mkstemp(suffix='.pdf')
        os.close(fd)  
        try:
            # --- Step 1: Generate PDF (synchronous / blocking) ---
            print(f"[PDF] Generating screening report for resume {resume_id}")
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                lambda: build_candidate_pdf(
                    candidate_data=candidate_data,
                    jd_info=jd_structured,
                    output_path=temp_path,
                    batch_name="individual_screening",
                    batch_timestamp=datetime.now().isoformat(),
                    rank=0,
                    total_candidates=1,
                ),
            )
            print(f"[PDF] PDF generation complete for {resume_id}, reading bytes...")

            # --- Step 2: Read generated PDF bytes ---
            with open(temp_path, 'rb') as f:
                pdf_bytes = f.read()

            if not pdf_bytes:
                raise ValueError(f"PDF generated for '{resume_id}' is empty (0 bytes)")

            print(f"[PDF] Read {len(pdf_bytes)} bytes for {resume_id}, uploading...")

            # --- Step 3: Upload to Azure Blob Storage ---
            pdf_filename = f"{resume_id}_screening_report.pdf"
            await upload_file_to_screening_reports_async(pdf_bytes, pdf_filename)
            
            # Generate the SAS URL for the uploaded screening report
            screening_report_url = generate_screening_report_sas_url(pdf_filename)

            print(f"[PDF] Successfully uploaded screening report for {resume_id}: {screening_report_url}")
            return screening_report_url

        finally:
            # Always clean up the temp file
            if temp_path and os.path.exists(temp_path):
                os.unlink(temp_path)

    except Exception as e:
        print(f"[PDF] Error generating/uploading screening report for {resume_id}: {str(e)}")
        import traceback
        traceback.print_exc()
        return None


# =============================================================================
# MAIN SELECT FUNCTIONS
# =============================================================================

async def select_resumes_for_jd(jd_id: str) -> Dict[str, Any]:
    print(f"[SELECT_RESUME] Starting resume selection for JD: {jd_id}")
    start_time = time.time()

    try:
        jd_result = get_jd_cosmos(jd_id)
        if not jd_result:
            raise ValueError(f"Job description not found: {jd_id}")
        print(f"[SELECT_RESUME] JD found and loaded successfully")

        jd_metadata = jd_result.get("metadata", {})
        jd_text = jd_metadata.get("raw_text", json.dumps(jd_metadata))
        jd_structured = jd_metadata

    except Exception as e:
        raise ValueError(f"Job description not found: {str(e)}")

    print("[SELECT_RESUME] Fetching screening resumes from Cosmos DB")
    resumes = []
    cosmos_resumes = get_resumes_by_state("screening")
    for result in cosmos_resumes:
        try:
            if result.get("state") == "rejected":
                continue
            resumes.append({
                "id": result["id"],
                "metadata": result.get("metadata", {}),
                "state": result.get("state"),
                "interview_link": result.get("interview_link"),
                "avatar": result.get("avatar"),
                "jd_id": result.get("jd_id")
            })
        except Exception as e:
            print(f"[SELECT_RESUME] Error parsing resume {result.get('id')}: {str(e)}")
            continue

    print(f"[SELECT_RESUME] Found {len(resumes)} resumes")

    matches = []
    for idx, resume in enumerate(resumes):
        if idx % 5 == 0:
            print(f"[SELECT_RESUME] Processing resume {idx+1}/{len(resumes)}")

        resume_metadata = resume["metadata"]
        resume_text = resume_metadata.get("raw_text", json.dumps(resume_metadata))

        extracted_data = resume_metadata.get("extracted_data", resume_metadata)
        skills = []
        if isinstance(extracted_data.get("skills"), list):
            skills = extracted_data.get("skills", [])
        elif isinstance(extracted_data.get("skills"), dict):
            skills = extracted_data.get("skills", {}).get("skills", [])

        try:
            print(f"[SELECT_RESUME] Processing resume {resume['id']}")
            score_breakdown = compute_score(resume_metadata, jd_text, jd_structured)
            overall_score = score_breakdown.get("overall_score", 0) / 100
            print(f"[SELECT_RESUME] Score computed for resume {resume['id']}: {overall_score}")

            skills_analysis = skill_match_analysis(jd_structured, skills)
            actual_filename = get_resume_filename_local(resume["id"])
            pdf_url = generate_resume_sas_url(actual_filename) if actual_filename else generate_resume_sas_url(f"{resume['id']}.pdf")
            candidate_info = await extract_resume_for_matching(resume_metadata, resume_text)
            print(f"[SELECT_RESUME] Candidate info extracted for resume {resume['id']}")

            print(f"[SELECT_RESUME] Starting PDF generation for resume {resume['id']}")
            screening_report_url = await generate_and_upload_screening_report(
                resume_id=resume["id"],
                score_breakdown=score_breakdown,
                skills_analysis=skills_analysis,
                candidate_info=candidate_info,
                jd_structured=jd_structured,
                overall_score=overall_score
            )
            print(f"[SELECT_RESUME] PDF generation completed for resume {resume['id']}: {screening_report_url}")

            matches.append({
                "resume_id": resume["id"],
                "filename": f"{resume['id']}.pdf",
                "match_score": round(overall_score, 3),
                "match_details": score_breakdown,
                "skills_analysis": skills_analysis,
                "candidate_info": candidate_info,
                "pdf_url": pdf_url,
                "screening_report_url": screening_report_url,
                "state": resume.get("state"),
                "interview_link": resume.get("interview_link"),
                "avatar": resume.get("avatar"),
                "jd_id": resume.get("jd_id")
            })
        except Exception as e:
            print(f"[SELECT_RESUME] Error scoring resume {resume['id']}: {str(e)}")
            continue

    matches.sort(key=lambda x: x["match_score"], reverse=True)
    processing_time = (time.time() - start_time) * 1000

    print(f"[SELECT_RESUME] Completed in {processing_time:.2f}ms. Scored {len(matches)} resumes")

    return {
        "job_description": jd_structured,
        "matches": matches,
        "total_resumes_processed": len(resumes),
        "processing_time_ms": round(processing_time, 2)
    }


async def select_resumes_for_jd_with_list(jd_id: str, resumes_to_process: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    print(f"[SELECT_RESUME] Processing {len(resumes_to_process)} specific resumes for JD {jd_id}")
    resumes_to_process = [r for r in resumes_to_process if r.get("state") == "screening"]
    if not resumes_to_process:
        return []

    jd_result = get_jd_cosmos(jd_id)
    if not jd_result:
        raise ValueError(f"Job description not found: {jd_id}")

    jd_metadata = jd_result.get("metadata", {})
    jd_text = jd_metadata.get("raw_text", json.dumps(jd_metadata))
    jd_structured = jd_metadata

    matches = []
    for idx, resume in enumerate(resumes_to_process):
        print(f"[SELECT_RESUME] Processing resume {idx+1}/{len(resumes_to_process)}: {resume['id']}")

        resume_metadata = resume.get("metadata", {})
        resume_text = resume_metadata.get("raw_text", json.dumps(resume_metadata))

        extracted_data = resume_metadata.get("extracted_data", resume_metadata)
        skills = []
        if isinstance(extracted_data.get("skills"), list):
            skills = extracted_data.get("skills", [])
        elif isinstance(extracted_data.get("skills"), dict):
            skills = extracted_data.get("skills", {}).get("skills", [])

        try:
            print(f"[SELECT_RESUME_WITH_LIST] Processing resume {resume['id']}")
            score_breakdown = compute_score(resume_metadata, jd_text, jd_structured)
            overall_score = score_breakdown.get("overall_score", 0) / 100
            print(f"[SELECT_RESUME_WITH_LIST] Score computed for resume {resume['id']}: {overall_score}")

            skills_analysis = skill_match_analysis(jd_structured, skills)
            actual_filename = get_resume_filename(resume["id"])
            pdf_url = generate_resume_sas_url(actual_filename) if actual_filename else None
            candidate_info = await extract_resume_for_matching(resume_metadata, resume_text)
            print(f"[SELECT_RESUME_WITH_LIST] Candidate info extracted for resume {resume['id']}")

            print(f"[SELECT_RESUME_WITH_LIST] Starting PDF generation for resume {resume['id']}")
            screening_report_url = await generate_and_upload_screening_report(
                resume_id=resume["id"],
                score_breakdown=score_breakdown,
                skills_analysis=skills_analysis,
                candidate_info=candidate_info,
                jd_structured=jd_structured,
                overall_score=overall_score
            )
            print(f"[SELECT_RESUME_WITH_LIST] PDF generation completed for resume {resume['id']}: {screening_report_url}")

            matches.append({
                "resume_id": resume["id"],
                "filename": f"{resume['id']}.pdf",
                "match_score": round(overall_score, 3),
                "match_details": score_breakdown,
                "skills_analysis": skills_analysis,
                "candidate_info": candidate_info,
                "pdf_url": pdf_url,
                "screening_report_url": screening_report_url,
                "state": resume.get("state"),
                "interview_link": resume.get("interview_link"),
                "avatar": resume.get("avatar"),
                "jd_id": resume.get("jd_id")
            })
        except Exception as e:
            print(f"[SELECT_RESUME] Error scoring resume {resume['id']}: {str(e)}")
            continue

    matches.sort(key=lambda x: x["match_score"], reverse=True)
    print(f"[SELECT_RESUME] Completed processing {len(matches)} resumes for JD {jd_id}")
    return matches
