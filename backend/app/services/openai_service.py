from openai import AzureOpenAI
from config import (
    AZURE_OPENAI_CHAT_ENDPOINT,
    AZURE_OPENAI_CHAT_KEY,
    AZURE_OPENAI_CHAT_DEPLOYMENT,
    AZURE_OPENAI_CHAT_API_VERSION
)
import json
import asyncio
import re
import logging
from datetime import datetime
from dateutil import parser as dateutil_parser
from typing import Dict, Any, Optional, List

logger = logging.getLogger(__name__)

# Cost tracking metrics
OPENAI_OPERATION_COUNT = 0
OPENAI_COST_PER_INPUT_TOKEN = 0.00015  # GPT-4o-mini input cost per 1K tokens
OPENAI_COST_PER_OUTPUT_TOKEN = 0.0006  # GPT-4o-mini output cost per 1K tokens

# Initialize OpenAI chat client
chat_client = AzureOpenAI(
    api_key=AZURE_OPENAI_CHAT_KEY,
    api_version=AZURE_OPENAI_CHAT_API_VERSION,
    azure_endpoint=AZURE_OPENAI_CHAT_ENDPOINT,
    max_retries=5,
)

GPT4O_MINI_INPUT_COST = 0.00015
GPT4O_MINI_OUTPUT_COST = 0.0006
_CURRENT_YEAR = datetime.now().year


def get_deployment():
    return AZURE_OPENAI_CHAT_DEPLOYMENT


# =============================================================================
# TEXT NORMALISER
# =============================================================================

def _normalise_word_text(text: str) -> str:
    """Insert blank lines before likely section headings."""
    DISQUALIFY = [
        re.compile(r'[@]'),
        re.compile(r'\+?\d[\d\s\-]{6,}'),
        re.compile(r'https?://|www\.'),
        re.compile(r'\d{4}\s*[-\u2013to]+\s*(\d{4}|present|current|till)', re.I),
        re.compile(r'^\s*[-\u2022*>]\s+'),
        re.compile(r'^\s*\d+[\.\)]\s+'),
        re.compile(r'[,;]\s*\w'),
        re.compile(r'\.$'),
    ]

    def _is_heading_candidate(line: str) -> bool:
        s = line.strip()
        if not s:
            return False
        words = s.split()
        if len(words) > 7:
            return False
        for p in DISQUALIFY:
            if p.search(s):
                return False
        if re.search(r':\s*\S+', s):
            return False
        if s.replace(' ', '').isupper() and len(s) > 2:
            return True
        cap = sum(1 for w in words if w and w[0].isupper())
        if cap >= max(1, len(words) - 1):
            return True
        return False

    lines = text.splitlines()
    out = []
    prev_blank = True
    prev_was_candidate = False

    for line in lines:
        blank = line.strip() == ""
        candidate = _is_heading_candidate(line)

        if candidate and not prev_blank and not prev_was_candidate:
            out.append("")

        out.append(line)

        if not blank:
            prev_was_candidate = candidate
        prev_blank = blank

    return "\n".join(out)


# =============================================================================
# SECTION SEGMENTATION
# =============================================================================

def segment_sections(resume_text: str) -> Dict[str, str]:
    """Segment resume into sections using LLM."""
    client = chat_client

    prompt = f"""
You are a highly accurate resume parser used in a production-grade ATS system.

Your task is to structure the resume into predefined sections by understanding the content semantically.

E------------------------------------------
OBJECTIVE
------------------------------------------

Extract ALL information from the resume and assign it to the most appropriate section.

Requirements:
- Preserve all original information exactly (no summarization)
- Do not lose any content
- Do not duplicate the same content across multiple sections unless explicitly required

------------------------------------------
SECTIONS
------------------------------------------

Classify content into the following:

1. contact
   - Full name (highest priority)
   - Email
   - Phone
   - Location
   - Links (LinkedIn, GitHub, portfolio, etc.)

2. summary
   - Profile summary
   - Career objective
   - Introductory description

3. skills
   - Technical skills
   - Tools, technologies, platforms
   - Programming languages
   - Frameworks

4. experience
   - Job roles
   - Company names
   - Dates (start and end)
   - Responsibilities
   - Work history

5. projects
   - Personal, academic, or professional projects
   - Clearly defined project work
   - MUST NOT include general job responsibilities

6. education
   - Degrees
   - Institutions
   - Academic qualifications

7. certifications
   - Certifications, licenses, courses

8. other
   - Languages, hobbies, or any remaining relevant information

------------------------------------------
PRIORITY RULES
------------------------------------------

- The first 10-15 lines typically contain contact and summary
- Always extract the full name from the top section
- Never miss or drop any contact information

------------------------------------------
DISAMBIGUATION RULES
------------------------------------------

- Skills mentioned within experience:
  → Include in both "experience" and "skills"

- Project-like content inside experience:
  → Move to "projects" ONLY if it does not represent a job role

- Summary vs Experience:
  → Summary = high-level overview
  → Experience = role-specific responsibilities and details

------------------------------------------
PROJECT BLOCK HANDLING
------------------------------------------

If a block labeled "Project #N" contains ALL of:
- Company name
- Role/title
- Date range
- Responsibilities

THEN:
- Treat it as an "experience" entry (NOT a project)
- Each block must be a separate entry
- Do not merge multiple blocks
- Extract role and dates strictly from the block content


CRITICAL OVERRIDE RULE:

If a section like:
- "Key Achievements"
- "Achievements"
- "Highlights"

appears ANYWHERE (even inside experience blocks),

YOU MUST:

- Extract it as an independent section
- REMOVE it from experience
- Store it ONLY inside "other"

This rule OVERRIDES all semantic grouping logic.

INLINE ACHIEVEMENT DETECTION (VERY IMPORTANT):

If a pattern appears like:

"KEY ACHIEVEMENTS"
followed by lines that do NOT contain:
- company names
- date ranges
- role titles

THEN:

- Treat ALL following lines as achievement content
- EVEN if they are not bullets
- EVEN if they look like sentences or titles

Example:

KEY ACHIEVEMENTS
Achievements in Cloud Engineering and DevOps

→ This entire line MUST be captured as achievement content

------------------------------------------
SPECIAL SECTION PRESERVATION (MANDATORY)
------------------------------------------

The following sections MUST be preserved as distinct content blocks:

"Strengths"
"Key Achievements"
"Achievements"
"Highlights"
"Accomplishments"
"Key Responsibilities"

RULES:

- Do NOT merge these into skills, summary, or experience
- Place ALL such content inside the "other" section
- Preserve original structure and ordering
- Keep headings explicitly in the text

EXAMPLE:

Input:
"STRENGTHS
Problem solving
Adaptability"

Output:
"other": "STRENGTHS
Problem solving
Adaptability"

- HEADINGS MUST NOT BE REMOVED OR REWRITTEN
- All section headings must remain in the segmented output

------------------------------------------
SKILL VS STRENGTH DISAMBIGUATION (STRICT)
------------------------------------------

- "Strengths" section MUST NOT contribute to "skills"
- Content under "Strengths" → ONLY goes to other.strengths
- Even if it contains tools (Docker, Kubernetes), DO NOT move them to skills

Skills must come ONLY from:
- Skills section
- Experience technologies
- Projects

------------------------------------------
SECTION CONTENT BOUNDARY (VERY IMPORTANT)
------------------------------------------

For any section like:
- Key Achievements
- Achievements
- Highlights
- Accomplishments
- Strengths

You MUST:

- Capture ALL content immediately following the heading
- Continue capturing UNTIL:
  → next section heading OR
  → next job/company block OR
  → end of document

STRICT:
- Do NOT stop at the heading
- Do NOT drop bullet points or paragraphs under the heading
- All lines under the heading belong to that section

------------------------------------------
STRICT RULES
------------------------------------------

- Do not hallucinate or infer missing data
- Do not summarize or rewrite content
- Do not merge unrelated entries
- Do not duplicate the same content across sections unless required by rules
- If uncertain, assign to the closest matching section
- while segmenting projects and experience do not mention projects from projects section into experience

------------------------------------------
OUTPUT FORMAT
------------------------------------------
Return ONLY valid JSON:
{{
  "contact": "",
  "summary": "",
  "skills": "",
  "experience": "",
  "projects": "",
  "education": "",
  "certifications": "",
  "other": ""
}}

Resume:
{resume_text}
"""

    response = client.chat.completions.create(
        model=get_deployment(),
        messages=[
            {"role": "system", "content": "Return strictly valid JSON."},
            {"role": "user", "content": prompt},
        ],
        temperature=0.0,
        response_format={"type": "json_object"},
        max_tokens=8000,
    )

    raw = response.choices[0].message.content
    if raw is None:
        raise RuntimeError("segment_sections returned empty response")

    if isinstance(raw, dict):
        sections = raw

    elif isinstance(raw, str):
        return json.loads(raw)
    else:
        raise RuntimeError(f"Unexpected response type: {type(raw)}")


# =============================================================================
# DATE UTILITIES
# =============================================================================

def _parse_date(date_string: Optional[str]) -> Optional[datetime]:
    if not date_string:
        return None
    clean = date_string.strip()
    if clean.lower() in {"present", "currently", "till date", "today", "current", "ongoing"}:
        return None
    match = re.search(r"([A-Za-z]+)\s*'(\d{2})", clean)
    if match:
        month = match.group(1)
        year = int(match.group(2))
        year += 2000 if year < 50 else 1900
        try:
            return datetime.strptime(f"{month} {year}", "%b %Y")
        except:
            pass
    if re.fullmatch(r'\d{4}', clean):
        return datetime(int(clean), 7, 1)
    try:
        return dateutil_parser.parse(clean)
    except Exception:
        return None


def _calculate_months_between(start_date: Optional[str], end_date: Optional[str], is_present: bool = False) -> int:
    start = _parse_date(start_date)
    if not start:
        return 0
    present_tokens = {"present", "currently", "till date", "current", "ongoing"}
    if is_present or not end_date or end_date.strip().lower() in present_tokens:
        end = datetime.now()
    else:
        end = _parse_date(end_date)
        if not end:
            return 0
    return max(0, (end.year - start.year) * 12 + (end.month - start.month))


def _calculate_total_experience(experience_list: list):
    intervals = []
    present_tokens = {"present", "currently", "till date", "current", "ongoing"}
    for job in experience_list:
        if not isinstance(job, dict):
            continue
        start = _parse_date(job.get("start_date"))
        is_present = job.get("is_present", False)
        end_str = (job.get("end_date") or "").strip()
        end = datetime.now() if is_present or not end_str or end_str.lower() in present_tokens else _parse_date(end_str)
        if start and end and end > start:
            intervals.append((start, end))
    if not intervals:
        return 0, 0.0
    intervals.sort()
    merged = [list(intervals[0])]
    for s, e in intervals[1:]:
        if s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    total = sum((e.year - s.year) * 12 + (e.month - s.month) for s, e in merged)
    return total, round(total / 12, 1)


def _months_to_display(months: int) -> str:
    y, m = divmod(months, 12)
    if y == 0:
        return f"{m} months"
    if m == 0:
        return f"{y} years"
    return f"{y} years {m} months"


def _dedup_lowercase(items: list) -> list:
    seen = set()
    result = []
    for item in items:
        if not isinstance(item, str) or not item.strip():
            continue
        low = item.strip().lower()
        if low not in seen:
            seen.add(low)
            result.append(low)
    return result


def _split_date_range(start_date: Optional[str], end_date: Optional[str]):
    if start_date and not end_date:
        cleaned = start_date.replace("-", "-").replace("—", "-")
        match = re.split(r'\s*(?:-|to|until|through)\s*', cleaned, flags=re.I)
        if len(match) == 2:
            return match[0].strip(), match[1].strip()
    return start_date, end_date


def _validate_cert_year(raw_year) -> Optional[int]:
    if raw_year is None:
        return None
    try:
        y = int(str(raw_year).strip())
    except (ValueError, TypeError):
        return None
    if 1990 <= y <= _CURRENT_YEAR + 1:
        return y
    return None

def _extract_stated_experience_years(summary: Optional[str]) -> Optional[float]:
    """
    Parse candidate's self-reported experience from any phrasing in the summary.
    Examples: "over 7.7 years", "12+ years of experience", "5 years in finance".
    Domain-agnostic — matches any "N years" pattern.
    """
    if not summary:
        return None
    m = re.search(r'(\d+(?:\.\d+)?)\s*\+?\s*years?', summary, re.I)
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            return None
    return None



# =============================================================================
# RESUME EXTRACTION
# =============================================================================

def extract_resume_structured(text: str) -> tuple:
    global OPENAI_OPERATION_COUNT
    OPENAI_OPERATION_COUNT += 1
    """Extract structured data from resume text."""
    print(f"[LLM] Starting resume extraction, text length: {len(text)}")
    if not text or not text.strip():
        raise ValueError("Resume text cannot be empty")

    try:
        resume_text = _normalise_word_text(text[:32000])
        resume_text = re.sub(r"(Project\s+#\d+)", r"\n### \1 ###\n", resume_text)

        # Step 1: Segmentation
        sections = segment_sections(resume_text)

        # Step 2: Extraction prompt
        extraction_prompt = """
You are a precise, domain-agnostic resume parser.

Extract every piece of information from the pre-segmented resume section below.
into a single structured JSON object.

You must work equally well for any professional domain including but not limited to
technology, finance, law, medicine, marketing, engineering, academia, and any other field.
Do NOT assume the resume is from any particular industry.

------------------------------------------
UNIVERSAL STRICT RULES
------------------------------------------

1. Extract ONLY information explicitly written in the resume. Do NOT hallucinate.
2. Preserve raw date strings exactly as written.
3. Return [] for empty lists, null for missing scalar values.
4. Return strictly valid JSON - no markdown, no prose, no extra keys.

------------------------------------------
CONTACT EXTRACTION
------------------------------------------

Extract from the contact section (or from the very first lines of the resume):

- name:     Candidate full name. If not labelled, take the first prominent
            non-email, non-phone line at the top of the document.
- email:    Email address in any format.
- phone:    Phone number in any format.
- location: City, state, country, or any location string present.
- linkedin: LinkedIn URL or handle. Null if absent.
- github:   GitHub URL or handle. Null if absent.

------------------------------------------
SUMMARY EXTRACTION
------------------------------------------

Copy the professional summary / objective / profile verbatim as a single string.
Null if not present.

------------------------------------------
SKILL EXTRACTION
------------------------------------------

Extract a flat list of skills the candidate demonstrably possesses.

A skill is any specific, nameable capability — a tool, language, framework,
platform, methodology, domain competency, or professional technique — that the
candidate can be evaluated on.

Do NOT restrict this to technology terms; a lawyer's "contract drafting" and a
marketer's "A/B testing" are valid skills the same way a developer's "Python" is.

INCLUDE a skill if at least ONE of these is true:

(a) It appears in a dedicated skills / competencies / expertise section.

(b) It appears in an experience or project description with an action verb
    showing personal use: "used", "built", "developed", "managed",
    "implemented", "designed", "led", "created", "configured", "wrote",
    "applied", "administered", "deployed", "maintained", "architected",
    "automated", "analysed", "authored", "negotiated", "presented", etc.

(c) It appears in three or more separate places in the resume.

(d) It is accompanied by a proficiency label such as "expert in",
    "proficient in", "experience with", "certified in", etc.

(e) It appears inside structured groupings such as:
    - boxed sections
    - tabular layouts
    - multi-column skill blocks
    - visually grouped categories

    Treat each item inside such groupings as an individual skill,
    even if no verbs or repetition are present.

WHEN IN DOUBT - INCLUDE.

Omitting a real skill causes more harm to the candidate than including a borderline one.

DO NOT include:

- Abstract soft buzzwords with no evaluable meaning (e.g. "hardworking",
  "synergy", "result-oriented" as standalone items).

- Technologies clearly used only by a team the candidate managed, with zero
  evidence of the candidate's own hands-on use.

------------------------------------------
NORMALISATION
------------------------------------------

- Return all skills as lowercase strings.
- Split grouped or clustered skills into individual atomic items.
- Consolidate obvious duplicates caused by spacing or minor OCR noise
  (e.g. "work flow" and "workflow" -> keep one as "workflow").
- Keep the specific name the candidate used; do not over-generalise.
- Do NOT apply any external alias table. Normalise only based on what
  is written in THIS resume.

------------------------------------------
CONSISTENCY
------------------------------------------

Any skill appearing in experience.technologies or projects.technologies
MUST also appear in the top-level "skills" list.
------------------------------------------
FINAL VALIDATION (mandatory before outputting)
------------------------------------------

Re-scan the skills, experience, and projects sections.

- Add any skill with clear evidence that is missing.
- Remove any skill you cannot support with a specific line in the resume.

------------------------------------------
EXPERIENCE EXTRACTION
------------------------------------------

EXPERIENCE BOUNDARY RULE:

Each experience entry must be anchored to one explicit block that contains
Company + Role + Date range.

Never infer an entry from summary text alone if a dedicated project block for that company exists.

------------------------------------------
DATE RANGE EXTRACTION (STRICT - NO EXCEPTION)
------------------------------------------

If a date range is written in ONE string:
(e.g. "May 2022 - November 2022")

You MUST:

Extract TWO separate fields:

- start_date = "May 2022"
- end_date   = "November 2022"

STRICT:

- NEVER put full range into start_date
- NEVER leave end_date null if an end date exists
- If you fail to split, the output is incorrect

Rules:

- Do NOT store the full range in start_date
- Do NOT leave end_date null if an end date exists
- Preserve exact text formatting for both dates
- If "Present", "Current", etc. → end_date = null and is_present = true

------------------------------------------
DATE PRIORITY
------------------------------------------

If the summary section and a project block both state dates for the same role,
the PROJECT BLOCK date is authoritative.

Summary-line dates are approximate; project block durations are exact.

------------------------------------------
FOR EVERY EXPERIENCE ENTRY
------------------------------------------

- title:        Role title as written.
- company:      Employer / organisation name as written.
- client:       End-client or customer named in the block (e.g. "Client: HSBC Bank").
                Null if not stated. Do NOT infer — only extract if explicitly written.
- start_date:   Preserve exactly as written.
- end_date:     Preserve exactly as written, or null if the role is current.
- is_present:   true if ongoing ("Present", "Current", "Till Date", etc.),
                false otherwise.
- description:  List of responsibility statements ONLY tied to that role.

                STRICT:
                - DO NOT include global "Key Achievements" section here
                - Only include bullets under that specific job block

- technologies: List of specific tools, platforms, methodologies, or domain
                instruments explicitly named in THIS role's description.

                Return lowercase. Consolidate obvious OCR duplicates.
                Use the same name as it appears in the resume.

------------------------------------------
MULTIPLE PROJECT BLOCKS
------------------------------------------

If the same company appears in multiple project blocks
(e.g. Project #2 and Project #3 both show Company: Cognizant):

- Create SEPARATE experience entries — one per block.
- Do NOT merge them even if dates are contiguous.

------------------------------------------
BOUNDARY ISOLATION
------------------------------------------

Each project block's "Responsibilities:" or "Role and Responsibilities:"
bullets belong EXCLUSIVELY to that block's experience entry.

Stop reading responsibilities when you encounter:
- the next "Project #N" header
- the next "Company:" line
- or the personal details section

------------------------------------------
EDUCATION EXTRACTION
------------------------------------------

For every education entry:

- degree:          Full qualification name as written.
- institution:     School or university name.
                   If embedded in the same line as the degree, extract it.
                   Return null ONLY when genuinely absent.

- graduation_year: 4-digit year.
                   From a range "2019-2022" use end year (2022).
                   Null if absent.

- level:           Exactly ONE of:
                     "doctorate"
                     "postgraduation"
                     "graduation"
                     "diploma"
                     "twelfth"
                     "tenth"

- score_value:     Numeric score only (strip the % or /10 suffix).
- score_type:      "Percentage" | "CGPA" | "SGPA" | null
- score_scale:     Numeric scale (100, 10, or 4).
                   Infer from context if not stated.
                   Do NOT convert between scales.

------------------------------------------
PROJECT EXTRACTION
------------------------------------------

For every project:

- name:         Project name as written.
- description:  Description - preserve exact wording.
- technologies: Tools / methods explicitly mentioned.
- duration:     Duration string if mentioned; null otherwise.

If the projects section has content, NEVER return an empty list.

------------------------------------------
CERTIFICATION EXTRACTION
------------------------------------------

Each bullet, line, or entry = one certification object.

- name:         Full name. Never null if any text exists.
- issuer:       Issuing body if named; null otherwise. Do NOT infer.
- year:         Year of issue as a 4-digit integer.

                A version code or exam number (e.g. "003", "SAA-C03")
                is NOT a year - return null in that case.

                Return null if no 4-digit year is explicitly written.

- expiry_date:  Expiry date string if present; null otherwise.

------------------------------------------
OTHER SECTION PRESERVATION
------------------------------------------

The "other" value may contain additional sub-sections
(languages, publications, awards, memberships, hobbies, etc.).

1. Identify every sub-heading inside "other".
2. Convert each heading to a snake_case key.
3. Under each key: extract lines as a list of strings, exact wording.
4. Do NOT duplicate data already in experience / education / projects / certs.
5. If "other" is empty -> return "other": {{}}

------------------------------------------
STRUCTURE FOR "other" SECTION
------------------------------------------

If a section like "Key Achievements" exists:

Store it as:

"other": {{
  "key_achievements": "FULL TEXT INCLUDING ALL CONTENT"
}}

NOT just the heading  
NOT partial content  
FULL block must be preserved  

------------------------------------------
CONTENT FORMAT HANDLING
------------------------------------------

Achievements may appear as:

- Bullet points
- Paragraphs
- Inline (Heading: description)

You MUST:

- Capture all formats
- Preserve full text
- Do NOT ignore lines without bullets

------------------------------------------
SPECIAL CASE — STRENGTHS
------------------------------------------

If a section titled "Strengths", "Core Strengths", "Key Strengths",
or "Professional Strengths" exists:

- Extract all content
- Store only under: "other.strengths"

FORMAT:

"other": {{
  "strengths": ["...", "..."]
}}
------------------------------------------
SPECIAL HEADING RULES
------------------------------------------

- "Key Achievements", "Achievements", "Highlights", "Accomplishments":
  → MUST be treated as a separate section
  → DO NOT merge into experience unless explicitly tied to a role

- If achievements are global (not tied to a specific job):
  → Put them in "other" under key "key_achievements"

"Strengths" must be treated as a separate section and must not be merged into skills or summary.

------------------------------------------
SPECIAL CASE — KEY RESULT AREA (KRA)
------------------------------------------

If a job entry contains a section or line such as:

- "Key Result Area"
- "Key Result Areas"
- "KRA"

Then you MUST:

1. Extract the full content following this label
2. Store it inside the corresponding experience entry by distributing it appropriately:

   - If the content represents tools, platforms, technologies, or domains → add to "technologies"
   - If the content represents role scope, responsibilities, or functional focus → add to "description"

STRICT RULES:

- Do NOT create a new field for KRA
- Do NOT merge into "summary"
- Do NOT merge into "other"

- If KRA is a list or comma-separated:
  → split and classify each item appropriately

- If multiple KRAs exist for different jobs:
  → map each KRA to the correct job based on proximity

MAPPING RULE:

- KRA appearing immediately after a job → belongs to that job
- NEVER assign one KRA to multiple jobs

------------------------------------------
STRICT SKILL NORMALIZATION RULE
------------------------------------------
When extracting skills from sections like:

- "Skills"
- "Technical Skills"
- "Core Competencies"

You MUST:

1. Split grouped skills:

   Example:
   "Kubernetes (EKS, GKE)" →
   ["kubernetes", "eks", "gke"]

2. Avoid redundancy:

   - If "kubernetes" exists → keep "eks" and "gke" separately ONLY if explicitly listed
   - Do NOT duplicate same concept multiple times

3. Remove duplicates (case-insensitive)

4. Prefer atomic skills over grouped strings

5. Extract ALL skills from:

   - skills section
   - experience technologies
   - KRA (if technical)

FINAL RULE:

Top-level "skills" must be:

- unique
- atomic
- lowercase
- non-redundant

------------------------------------------
SPECIAL CASE — KEY ACHIEVEMENTS (STRICT)
------------------------------------------

If a section titled any of the following exists:

- "Key Achievements"
- "Achievements"
- "Highlights"
- "Accomplishments"

You MUST extract ALL content under it.

------------------------------------------
MANDATORY EXTRACTION RULE
------------------------------------------

- You MUST extract BOTH:
  → heading (if meaningful)
  → ALL descriptive content under it

- Returning ONLY the heading is INVALID

- If only a heading is detected:
  → You MUST capture the immediate next lines as description

------------------------------------------
HEADING FOLLOW RULE (CRITICAL)
------------------------------------------

Once a "Key Achievements" section is detected:

- Capture ALL lines immediately after it
- Continue UNTIL a valid boundary is found

Even if lines:
- are short
- are not bullet points
- look like titles
- are single-line phrases

These lines BELONG to achievements

------------------------------------------
INLINE ACHIEVEMENT DETECTION
------------------------------------------

If pattern appears like:

Key Achievements
<line 1>
<line 2>

AND lines do NOT contain:
- company names
- date ranges
- role titles

THEN:
→ Treat ALL such lines as achievement content

Example:

Key Achievements
Achievements in Cloud Engineering and DevOps

→ Output:
"Achievements in Cloud Engineering and DevOps"

------------------------------------------
ACHIEVEMENT STRUCTURE RULE
------------------------------------------

- If achievements are in bullet format:
  → Each bullet = one achievement

- If achievements are in paragraph or mixed format:
  → Split ONLY when clearly separate ideas exist

- If a heading is followed by ONE descriptive line:
  → Treat as ONE achievement (DO NOT split)

------------------------------------------
COMBINATION RULE
------------------------------------------

If achievement contains:

- Heading + description

THEN:
→ Combine into ONE line:

"Heading: description"

------------------------------------------
BOUNDARY RULE (STRICT)
------------------------------------------

STOP extracting achievements ONLY when one of these is detected:

1. A DATE RANGE pattern:
   - e.g. "2020-2022", "Jan 2021 - Present"

2. A JOB ENTRY pattern:
   - line contains BOTH:
     → a role word (Engineer, Manager, Developer, Analyst, Consultant, etc.)
     → AND a company-like phrase (multi-word capitalized phrase)

3. A NEW SECTION HEADING:
   - ALL CAPS (e.g. EDUCATION, SKILLS)
   - OR short Title Case line (<= 5 words, no punctuation)

DO NOT stop for:
- plain sentences
- descriptive lines
- short phrases
- achievement titles

------------------------------------------
BOUNDARY PROTECTION
------------------------------------------

- DO NOT include:
  → job titles
  → company names
  → date ranges

- Extract ONLY achievement content

------------------------------------------
OUTPUT FORMAT
------------------------------------------

Store as:

"other": {{
  "key_achievements": [
    "achievement 1",
    "achievement 2"
  ]
}}

------------------------------------------
FINAL VALIDATION (MANDATORY)
------------------------------------------

Before returning output:

- Ensure "key_achievements" is NOT empty if section exists
- Ensure at least one entry contains descriptive content
- If only heading exists → attach next line as description

If these conditions are not met → output is INVALID
------------------------------------------
RELAXED EXTRACTION MODE
------------------------------------------

If a section is not clearly labelled, infer from context:

- Employer name + date range → treat as experience entry
- Degree name + institution  → treat as education entry

Do NOT skip sections due to formatting ambiguity.

------------------------------------------
OUTPUT FORMAT
------------------------------------------

Return ONLY valid JSON with this structure:
{{
  "contact": {{
    "name": "extracted name or null",
    "email": "extracted email or null",
    "phone": "extracted phone or null",
    "location": "extracted location or null",
    "linkedin": "extracted linkedin or null",
    "github": "extracted github or null"
  }},
  "summary": "string | null",
  "skills": ["lowercase skill strings"],
  "experience": [
    {{
      "title": "string",
      "company": "string",
      "client": "string | null",
      "start_date": "string",
      "end_date": "string | null",
      "is_present": false,
      "description": ["bullet strings"],
      "technologies": ["lowercase strings"]
    }}
  ],
  "education": [
    {{
      "degree": "string",
      "institution": "string | null",
      "graduation_year": 2022,
      "level": "graduation",
      "score_value": 8.9,
      "score_type": "CGPA",
      "score_scale": 10
    }}
  ],
  "projects": [
    {{
      "name": "string",
      "description": "string",
      "technologies": ["lowercase strings"],
      "duration": "string | null"
    }}
  ],
  "certifications": [
    {{
      "name": "string",
      "issuer": "string | null",
      "year": 2023,
      "expiry_date": "string | null"
    }}
  ],
  "other": {{}}
}}

Strictly remember the following point while extracting and storing the information from resume:
    1. Do not hallucinate any contact extraction information. (Only select the data/information which is present in resume)
    2. Make sure the information you are extracting are only from the raw resume text {sections}
    3. Please verify final response with the raw text and if any wrong information is present then correct it.

Sections:
{json.dumps(sections, indent=2)}
"""

        full_prompt = extraction_prompt + f"\n\nRaw resume text:\n{resume_text[:5000]}"

        response = chat_client.chat.completions.create(
            model=get_deployment(),
            messages=[
                {"role": "system", "content": "Return strictly valid JSON."},
                {"role": "user", "content": full_prompt},
            ],
            temperature=0.6,
            max_tokens=6000,
        )

        content = response.choices[0].message.content.strip()
        if content.startswith("```"):
            s = content.find("{")
            e = content.rfind("}") + 1
            if s != -1 and e > s:
                content = content[s:e]

        parsed = json.loads(content)

        # Type safety
        for key in ("skills", "experience", "education", "projects", "certifications"):
            if not isinstance(parsed.get(key), list):
                parsed[key] = []
        if not isinstance(parsed.get("contact"), dict):
            parsed["contact"] = {"name": None, "email": None, "phone": None, "location": None, "linkedin": None, "github": None}

        # Validate certification years
        for cert in parsed.get("certifications", []):
            if isinstance(cert, dict):
                cert["year"] = _validate_cert_year(cert.get("year"))
        
        # education institution warning 
        for edu in parsed.get("education", []):
            if isinstance(edu, dict):
                if not edu.get("institution") and not edu.get("graduation_year"):
                    logger.warning(
                        "[LLM] Education entry missing both institution and "
                        f"graduation_year — manual review recommended: {edu}"
                    )

        # Process experience entries
        for job in parsed.get("experience", []):
            if isinstance(job, dict):
                if isinstance(job.get("technologies"), list):
                    job["technologies"] = _dedup_lowercase(job["technologies"])
                job["start_date"], job["end_date"] = _split_date_range(job.get("start_date"), job.get("end_date"))
                months = _calculate_months_between(job.get("start_date"), job.get("end_date"), job.get("is_present", False))
                job["duration_months"] = months
                job["duration_display"] = _months_to_display(months)

        # Process projects
        for proj in parsed.get("projects", []):
            if isinstance(proj, dict) and isinstance(proj.get("technologies"), list):
                proj["technologies"] = _dedup_lowercase(proj["technologies"])

        # Skills
        parsed["skills"] = _dedup_lowercase(parsed.get("skills", []))

        # Bubble technologies into skills
        seen_skills = set(parsed["skills"])
        for job in parsed.get("experience", []):
            for t in (job.get("technologies") or []):
                if t and t not in seen_skills:
                    seen_skills.add(t)
                    parsed["skills"].append(t)
        for proj in parsed.get("projects", []):
            for t in (proj.get("technologies") or []):
                if t and t not in seen_skills:
                    seen_skills.add(t)
                    parsed["skills"].append(t)


        # duration calculation and display 
        for job in parsed.get("experience", []):
            if not isinstance(job, dict):
                continue
            months = _calculate_months_between(
                job.get("start_date"),
                job.get("end_date"),
                job.get("is_present", False),
            )
            job["duration_months"]  = months
            job["duration_display"] = _months_to_display(months)

        #Total experience 
        total_months, exp_years = _calculate_total_experience(
            parsed.get("experience", [])
        )
        y_part = total_months // 12
        m_part = total_months % 12

        parsed["total_experience_months"]  = total_months
        parsed["total_experience_years"]   = exp_years
        parsed["total_experience_display"] = f"{y_part} years {m_part} months"
        parsed["raw_text"]                 = text

        # Cross-check computed vs self-reported experience
        stated = _extract_stated_experience_years(parsed.get("summary"))
        if stated is not None:
            parsed["stated_experience_years"] = stated
            if abs(stated - exp_years) > 1.5:
                logger.warning(
                    f"[LLM] Experience mismatch: computed={exp_years}y "
                    f"vs self-reported={stated}y — verify parsed dates."
                )


        # Transform to old structure for compatibility
        result = {
            "extraction_timestamp": datetime.now().isoformat(),
            "source_file": "unknown",
            "candidate_name": parsed["contact"].get("name"),
            "extracted_data": {
                "contact": parsed["contact"],
                "summary": parsed.get("summary"),
                "skills": parsed["skills"],
                "experience": parsed.get("experience", []),
                "education": parsed.get("education", []),
                "projects": parsed.get("projects", []),
                "certifications": parsed.get("certifications", []),
                "other": parsed.get("other", {}),
                "total_experience_months": total_months,
                "total_experience_years": exp_years,
                "total_experience_display": f"{y_part} years {m_part} months"
            }
        }

        print(f"[LLM] Done: {len(parsed['skills'])} skills, {exp_years}y experience")
        return result, {"total_tokens": 0, "total_cost": 0}

    except Exception as exc:
        logger.error(f"extract_resume_structured failed: {exc}")
        raise


# =============================================================================
# JD EXTRACTION
# =============================================================================

def extract_jd_structured(text: str, filename: str = None) -> tuple:
    global OPENAI_OPERATION_COUNT
    OPENAI_OPERATION_COUNT += 1
    """Extract structured fields from job description."""
    if not text or not text.strip():
        raise ValueError("Job description cannot be empty")

    jd_prompt = """
You are a precise, domain-agnostic ATS job description parser AND job intelligence analyzer.

════════════════════════════════════════════════════════════
ISOLATION CONTRACT — STRICT
════════════════════════════════════════════════════════════

You are parsing ONLY the JD text delimited by <JD> tags.

RULES:
- Every extracted item MUST be grounded in JD text (explicit OR logically implied).
- DO NOT use external knowledge, assumptions, or prior examples.
- HOWEVER: You MUST capture BOTH:
  1. Explicitly stated skills
  2. Critically implied skills REQUIRED to perform responsibilities

If a responsibility CANNOT be executed without a skill → include that skill.

════════════════════════════════════════════════════════════
STEP 0 — DEEP ROLE UNDERSTANDING (MANDATORY, BEFORE EXTRACTION)
════════════════════════════════════════════════════════════

Before ANY extraction, answer these internally:

1. What does this person DO daily? (list 3-5 concrete actions)
2. What technologies/concepts are DIRECTLY used in those actions?
3. What skills are CENTRAL vs SUPPORTING to those actions?
4. What would cause a candidate to FAIL immediately?
5. What is the PRIMARY system or product being built?

Do NOT proceed to extraction until these are answered.

════════════════════════════════════════════════════════════
STEP 1 — SENIORITY MAPPING
════════════════════════════════════════════════════════════

Map years of experience to seniority STRICTLY as:
  0-2 years  → junior
  3-4 years  → mid
  5-8 years  → senior
  9+ years   → lead

If the title and experience range conflict, PREFER the experience range.

════════════════════════════════════════════════════════════
PART 1 — STRUCTURED EXTRACTION
════════════════════════════════════════════════════════════

──────────────────────────────────────
title:
Exact job title from JD (no modification)

──────────────────────────────────────
seniority:
Apply STEP 1 mapping above.

──────────────────────────────────────
domain:
Concise domain label derived from responsibilities.
Examples: "AI/ML, backend systems", "frontend web development", "data engineering"
Base this on WHAT IS BUILT, not just the title.

──────────────────────────────────────
required_years_experience:
Lower bound of experience range stated in JD.

preferred_years_experience:
Upper bound of experience range, if stated.

──────────────────────────────────────
required_skills:

════════════════════════════════════════════════════════════
 SKILL CLASSIFICATION ENGINE — APPLY IN THIS ORDER
════════════════════════════════════════════════════════════

RULE 1 — RESPONSIBILITY BINDING (HIGHEST PRIORITY)

For every responsibility listed, identify ONLY the core technical
skill or technology WITHOUT WHICH that responsibility cannot be performed.

BINDING CONSTRAINTS — all three must be true before adding a skill:
  1. It is a REAL, TRANSFERABLE, SCREENABLE skill
     (something a recruiter would filter candidates on independently)
  2. It is NOT a restatement or paraphrase of the responsibility itself
  3. It is the PRIMARY skill — not a sub-technique or method within it

CORRECT binding examples:
  "build GraphRAG systems"               → graphrag, llms
  "develop data ingestion pipelines"     → data ingestion pipelines
  "implement graph traversal algorithms" → graph technologies
  "fine-tune and prompt LLMs"            → llms, prompt engineering
  "deploy AI agents"                     → ai agents

WRONG binding examples (DO NOT DO THIS):
  "design evaluation frameworks"         →  ai evaluation frameworks
    (restatement of the responsibility, not a standalone skill)
  "experiment with prompting strategies" →  prompting strategies
    (sub-technique of prompt engineering, already bound)
  "implement multi-hop reasoning"        →  multi-hop reasoning
    (sub-technique of graph traversal, already bound)

BINDING RULE: One responsibility → maximum ONE or TWO bound skills.
If you are writing more than two skills for one responsibility,
you are over-deriving. Stop and consolidate.

════════════════════════════════════════════════════════════
RULE 2 — CATEGORY + TOOL ENFORCEMENT

If JD defines a REQUIRED category and provides named tools/frameworks
as interchangeable alternatives:
→ Include BOTH the category AND each named tool as required_skills.

CORRECT examples:
  "orchestration frameworks like LangChain or LlamaIndex"
  → llm orchestration frameworks, langchain, llamaindex

  "graph technologies (e.g. Neo4j)"
  → graph technologies, neo4j

WRONG application:
  "graph traversal algorithms (e.g. multi-hop reasoning, pathfinding)"
  →  DO NOT split into: multi-hop reasoning, pathfinding
  → Only add: graph traversal algorithms

════════════════════════════════════════════════════════════
RULE 2B — ILLUSTRATIVE EXAMPLES vs TOOL ENUMERATION

Before splitting any (e.g., ...) pattern, apply this test:

  Ask: "Would a recruiter screen candidates separately for 
        each item listed in the (e.g., ...)?"

  YES → TYPE A — TOOL ENUMERATION (split into separate skills):
    Pattern: A category with interchangeable named tools/frameworks
    Example: "frameworks like LangChain or LlamaIndex"
    → llm orchestration frameworks, langchain, llamaindex
    Signal: Knowing ONE of the tools satisfies the requirement.

  NO → TYPE B — TECHNIQUE ILLUSTRATION (keep as ONE parent skill only):
    Pattern: A single skill with sub-techniques as context
    Example: "graph traversal algorithms (e.g., multi-hop reasoning,
              community detection, pathfinding)"
    → graph traversal algorithms  ← ONE entry only
    Signal: The examples explain scope of the skill, not alternatives.

TYPE B EXAMPLES — collapse these, never split:
  "sorting algorithms (e.g., quicksort, mergesort)"     → "sorting algorithms"
  "NLP techniques (e.g., NER, POS tagging, chunking)"   → "nlp"
  "statistical methods (e.g., regression, clustering)"  → "statistical modeling"
  "data structures (e.g., trees, graphs, hash maps)"    → "data structures"

════════════════════════════════════════════════════════════
RULE 3 — CONTEXTUAL IMPORTANCE OVERRIDE

Do NOT rely on soft wording ("familiarity", "experience with",
"desire to learn") to classify a skill as nice-to-have.

If the skill:
  - Is needed to perform a listed responsibility, OR
  - Belongs to a required category, OR
  - Is central to the domain being described
→ CLASSIFY AS required_skill

════════════════════════════════════════════════════════════
RULE 4 — DOMAIN CONCEPT EXTRACTION

If a concept appears in responsibilities or is repeated across the JD:
→ Include ONLY if it passes the RULE 1 screenability test.
→ Sub-techniques and illustrative examples (per RULE 2B) are EXCLUDED
  even if they appear in responsibilities.

CORRECT:
  "knowledge graphs" appears in responsibilities → include
  "ai agents" appears in responsibilities        → include

INCORRECT:
  "multi-hop reasoning" appears in responsibilities → ❌ exclude
  (it is a sub-technique of graph traversal, fails RULE 1 constraint 3)

════════════════════════════════════════════════════════════
RULE 5 — CANONICAL NORMALIZATION

Normalize skills to their BASE CONCEPT FORM:
  - "gpt-4", "openai api", "genai", "rag pipeline" → "llms"
  - "neo4j"            → "neo4j" + "graph technologies" (both kept)
  - "etl pipelines"    → "data ingestion pipelines"
  - "pandas, scikit-learn, pytorch" mentioned together → "ml libraries"
    (do NOT list individually — consolidation takes priority)

════════════════════════════════════════════════════════════
RULE 6 — SOFT SKILLS EXCLUSION

EXCLUDE all soft skills from required_skills entirely.
Soft skills include: communication, teamwork, problem-solving mindset,
entrepreneurial spirit, proactive attitude, willingness to learn.
These NEVER appear in required_skills or nice_to_have_skills.

════════════════════════════════════════════════════════════
REQUIRED SKILLS CAP — HARD LIMIT: MAX 10

PRIORITY ORDER when selecting the final 10:
  1. Domain-defining concepts   (graphrag, llms, knowledge graphs, ai agents)
  2. Primary programming language (python)
  3. Core named frameworks      (langchain, llamaindex, neo4j)
  4. Infrastructure             only if role explicitly demands it;
                                combine into ONE entry (cloud platforms,
                                containerization, ml libraries)

If you exceed 10 after applying all rules:
→ Remove lowest-priority items first (infrastructure before frameworks,
  frameworks before domain concepts)

════════════════════════════════════════════════════════════
nice_to_have_skills:

Include a skill here ONLY IF ALL THREE conditions are true:
  1. Explicitly marked as optional, preferred, or "nice to have" in the JD
  2. NOT required to perform any listed responsibility
  3. NOT part of a required category

If ANY condition fails → move to required_skills.

DEFAULT RULE: When in doubt, classify as required_skills.

════════════════════════════════════════════════════════════
responsibilities:
- Extract as action phrases (verb + object)
- Preserve technical depth and specificity
- Do NOT paraphrase into generic statements

════════════════════════════════════════════════════════════
education_requirement:
Extract verbatim if stated. Null if not mentioned.

location:
Extract if stated. Null if not mentioned.

════════════════════════════════════════════════════════════
PART 2 — JOB INTELLIGENCE
════════════════════════════════════════════════════════════

──────────────────────────────────────
role_type:
Choose ONE based on RESPONSIBILITIES (not title):
  backend | frontend | fullstack | data | ai_ml | devops | mobile | security | other

──────────────────────────────────────
core_skills:

DEFINITION: Skills WITHOUT WHICH the job CANNOT be performed.

RULES:
  - Must be a strict subset of required_skills
  - Must be directly tied to primary responsibilities
  - Must reflect the domain — NOT generic tools (unless the role is devops/infra)
  - Generic tools (git, docker, cloud, kubernetes) are NEVER core_skills
    UNLESS the role is primarily devops/infrastructure
  - Limit: 3-7 skills, ordered by centrality

PRIORITY ORDER:
  1. Domain-defining concepts (e.g., graphrag, llms, knowledge graphs)
  2. Core programming languages (e.g., python)
  3. Core frameworks directly used in responsibilities
  4. Then — and only if nothing else qualifies — infrastructure tools

──────────────────────────────────────
secondary_skills:

Include:
  - Remaining required_skills not in core_skills
  - nice_to_have_skills
  - Supporting tools and frameworks

──────────────────────────────────────
domain_focus:
1-2 sentences describing:
  - What system/product is being built
  - What technical approach is central to it

──────────────────────────────────────
critical_missing_skills:

STRICT RULES:
  - Subset of core_skills ONLY
  - Maximum 4 skills
  - Ranked by importance to role success
  - Generic tools (git, docker, cloud) NEVER appear here
  - Must reflect domain-critical gaps

════════════════════════════════════════════════════════════
SELF-VERIFICATION (MANDATORY BEFORE OUTPUT)
════════════════════════════════════════════════════════════

Run every check below in order. If ANY check fails → FIX before outputting.

── SENIORITY ──────────────────────────────────────────────

[ ] Does seniority reflect the experience RANGE (not the title)?
    0-2 → junior | 3-4 → mid | 5-8 → senior | 9+ → lead

── REQUIRED SKILLS ────────────────────────────────────────

[ ] Did I apply RULE 1 for every responsibility?
    → Each responsibility produced MAX 1-2 bound skills
    → No skill is a restatement of the responsibility itself

[ ] Did I apply RULE 2 for every category + tool pattern?
    → Both the category AND each named tool are included

[ ] Did I apply RULE 2B to every (e.g., ...) pattern?
    → Sub-techniques are collapsed into their parent skill
    → No sub-technique (multi-hop, pathfinding, etc.) is listed separately

[ ] Is every skill in required_skills independently SCREENABLE?
    → A recruiter would filter candidates on it as a standalone criterion

[ ] Are all soft skills fully excluded?
    → No communication, teamwork, mindset, attitude, or learning traits

[ ] Is required_skills at or under the 10-skill cap?
    → Consolidation applied: cloud platforms, containerization, ml libraries

[ ] Did I wrongly place any responsibility-required skill in nice_to_have?
    → If needed for a responsibility → it belongs in required_skills

── NICE TO HAVE SKILLS ────────────────────────────────────

[ ] Does every skill in nice_to_have_skills meet ALL THREE conditions?
    1. Explicitly marked optional/preferred in the JD
    2. Not required to perform any listed responsibility
    3. Not part of a required category

── INTELLIGENCE — CORE SKILLS ────────────────────────────
[ ] Are core_skills domain-defining concepts ONLY?
    → graphrag, llms, ai agents, knowledge graphs qualify
    → git, docker, cloud, kubernetes NEVER appear here
[ ] Are core_skills a strict subset of required_skills?
[ ] Do core_skills reflect what the candidate would FAIL without?
    → Not supporting tools, not infrastructure, not sub-techniques

── INTELLIGENCE — CRITICAL MISSING SKILLS ────────────────

[ ] Are critical_missing_skills a strict subset of core_skills?
[ ] Is this field non-empty for senior and lead roles?
[ ] Are generic tools excluded?
    → git, docker, cloud platforms NEVER appear here
════════════════════════════════════════════════════════════
OUTPUT FORMAT — STRICT JSON ONLY
No preamble. No explanation. No markdown. Output the JSON object only.
════════════════════════════════════════════════════════════

{
  "structured": {
    "title": "string | null",
    "seniority": "string | null",
    "domain": "string | null",
    "required_years_experience": "integer | null",
    "preferred_years_experience": "integer | null",
    "required_skills": ["string"],
    "nice_to_have_skills": ["string"],
    "responsibilities": ["string"],
    "education_requirement": "string | null",
    "location": "string | null"
  },
  "intelligence": {
    "role_type": "string",
    "core_skills": ["string"],
    "secondary_skills": ["string"],
    "domain_focus": "string",
    "critical_missing_skills": ["string"]
  }
}

Return ONLY valid JSON.

Job Description:
"""

    response = chat_client.chat.completions.create(
        model=get_deployment(),
        messages=[
            {"role": "system", "content": "Return strictly valid JSON."},
            {"role": "user", "content": jd_prompt + "\n\n" + text[:12000]},
        ],
        temperature=0,
        max_tokens=6000,
    )

    content = response.choices[0].message.content.strip()
    if content.startswith("```"):
        s = content.find("{")
        e = content.rfind("}") + 1
        if s != -1 and e > s:
            content = content[s:e]

    try:
        parsed = json.loads(content)
         # If LLM returned flat structure (no nesting), wrap it correctly
        if "structured" not in parsed:
            # Check if root-level has JD fields — LLM returned flat JSON
            flat_jd_fields = {
                "title", "seniority", "domain", "required_years_experience",
                "preferred_years_experience", "required_skills", "nice_to_have_skills",
                "responsibilities", "education_requirement", "location"
            }
            flat_intel_fields = {
                "role_type", "core_skills", "secondary_skills",
                "domain_focus", "critical_missing_skills"
            }
            if flat_jd_fields & set(parsed.keys()):
                # LLM returned flat — rescue real data into nested schema
                parsed = {
                    "structured": {k: parsed.pop(k) for k in flat_jd_fields if k in parsed},
                    "intelligence": {k: parsed.pop(k) for k in flat_intel_fields if k in parsed},
                }
            else:
                parsed["structured"] = {}

        if "intelligence" not in parsed:
            parsed["intelligence"] = {}
    except json.JSONDecodeError:
        parsed = {
            "structured": {
                "title": None, "seniority": None, "domain": None,
                "required_years_experience": None, "preferred_years_experience": None,
                "required_skills": [], "nice_to_have_skills": [],
                "responsibilities": [], "education_requirement": None, "location": None,
            },
            "intelligence": {
                "role_type": "other", "core_skills": [], "secondary_skills": [],
                "domain_focus": "", "critical_missing_skills": []
            }
        }
    
    EXPECTED = [
        "title", "seniority", "domain", "required_years_experience",
        "preferred_years_experience", "required_skills", "nice_to_have_skills",
        "responsibilities", "education_requirement", "location",
    ]
    # setdefault is safe here — only fills missing keys, never overwrites
    for f in EXPECTED:
        parsed["structured"].setdefault(f, None)

    for lf in ("required_skills", "nice_to_have_skills", "responsibilities"):
        val = parsed["structured"].get(lf)
        if isinstance(val, str):
            parsed["structured"][lf] = [val]
        elif not isinstance(val, list):
            parsed["structured"][lf] = []

    # VALIDATION GUARD: Warn if we're about to return empty required_skills
    if not parsed["structured"].get("required_skills"):
        import logging
        logging.getLogger(__name__).warning(
            "[extract_jd_structured] required_skills is empty after parsing. "
            "Raw LLM content preview: %s", content[:300]
        )

    # Ensure lists exist
    parsed["structured"]["required_skills"] = parsed["structured"].get("required_skills") or []
    parsed["structured"]["nice_to_have_skills"] = parsed["structured"].get("nice_to_have_skills") or []
    parsed["structured"]["responsibilities"] = parsed["structured"].get("responsibilities") or []

    return parsed, {"total_tokens": 0, "total_cost": 0}

class AzureOpenAIResumeExtractor:
    
    def __init__(self):
        self.client = chat_client
        self.deployment = AZURE_OPENAI_CHAT_DEPLOYMENT
        print("Enterprise Resume Extractor Initialized")
    
    async def extract_structured_data_async(
        self,
        resume_text: str,
        file_name: str,
        page_count: int = 1
    ) -> Dict[str, Any]:
        loop = asyncio.get_event_loop()
        def sync_extract():
            result, _ = extract_resume_structured(resume_text)
            result["source_file"] = file_name
            return result
        return await loop.run_in_executor(None, sync_extract)
    
    def extract_structured_data(
        self,
        resume_text: str,
        file_name: str,
        page_count: int = 1
    ) -> Dict[str, Any]:
        result, _ = extract_resume_structured(resume_text)
        result["source_file"] = file_name
        return result


class AzureOpenAIJDExtractor:
    
    def __init__(self):
        self.client = chat_client
        self.deployment = AZURE_OPENAI_CHAT_DEPLOYMENT
        print("Enterprise JD Extractor Initialized")
    
    async def extract_structured_data_async(
        self,
        jd_text: str,
        file_name: str
    ) -> Dict[str, Any]:
        loop = asyncio.get_event_loop()
        def sync_extract():
            result, _ = extract_jd_structured(jd_text, file_name)
            structured = result.get("structured", {})
            structured["extraction_timestamp"] = datetime.now().isoformat()
            structured["source_file"] = file_name
            return structured
        return await loop.run_in_executor(None, sync_extract)
    
    def extract_structured_data(
        self,
        jd_text: str,
        file_name: str
    ) -> Dict[str, Any]:
        result, _ = extract_jd_structured(jd_text, file_name)
        structured = result.get("structured", {})
        structured["extraction_timestamp"] = datetime.now().isoformat()
        structured["source_file"] = file_name
        return structured


# Create singleton instances
resume_extractor = AzureOpenAIResumeExtractor()
jd_extractor = AzureOpenAIJDExtractor()

# Async functions for resume extraction
async def extract_structured_metadata_async(resume_text: str, filename: str):
    return await resume_extractor.extract_structured_data_async(resume_text, filename)

# Async functions for JD extraction
async def extract_jd_structured_async(jd_text: str, filename: str):
    return await jd_extractor.extract_structured_data_async(jd_text, filename)

# Synchronous versions for backward compatibility
def extract_structured_metadata(resume_text: str, filename: str):
    return resume_extractor.extract_structured_data(resume_text, filename)
