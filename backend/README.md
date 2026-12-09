# AI-Based Recruitment Backend

This backend powers the AI-Based Recruitment Platform, providing APIs for resume processing, job description management, candidate screening, interview workflows, evaluation, and report generation.

## Overview

The backend is built using **FastAPI** and integrates AI services and cloud infrastructure to automate recruitment workflows.

Key capabilities include:

- User authentication and session management
- Resume and Job Description (JD) upload and processing
- Resume and JD text extraction using Docling, including OCR support
- Two-stage AI resume parsing:
  - Stage 1 (section segmentation) using **Groq**
  - Stage 2 (structured data extraction) using **Google Gemini**
- AI-based JD parsing and structured data extraction using **Groq**
- Candidate screening, matching, and ranking
- Interview-related workflows
- Interview evaluation and report generation
- Azure Blob Storage integration for document storage
- Azure Cosmos DB integration for structured data and metadata management
- Azure OpenAI integration for applicable AI-powered features

## Technology Stack

| Technology | Purpose |
|---|---|
| Python | Backend programming language |
| FastAPI | REST API framework |
| Docling | Document text extraction and OCR |
| Groq | Resume segmentation (Stage 1) and JD parsing |
| Google Gemini | Resume structured extraction (Stage 2) |
| Azure Blob Storage | Document and file storage |
| Azure Cosmos DB | Database and metadata storage |
| Azure OpenAI | Applicable AI-powered workflows |
| Pydantic | Data validation and schema management |
| Uvicorn | ASGI server |
| Docker | Containerization (optional) |

## Project Structure

```text
backend/
│
├── app/
│   ├── main.py
│   ├── auth.py
│   ├── config.py
│   │
│   ├── models/
│   │   ├── task models
│   │   ├── evaluation models
│   │   └── related schemas
│   │
│   └── services/
│       ├── document_intelligence.py   # Docling text extraction
│       ├── openai_service.py          # Groq + Gemini parsing (resume and JD)
│       ├── Azure Blob Storage services
│       ├── Cosmos DB services
│       ├── resume processing services
│       └── evaluation services
│
├── requirements.txt
├── test_llm.py
├── .env
└── docker-compose.yml
```

*Note: The structure above is a simplified overview. Actual service filenames may vary.*

## Prerequisites

Before setting up the backend, ensure the following are installed:

- Python 3.11 or later (verify compatibility with the project's dependencies)
- pip
- Git
- LibreOffice (required for legacy `.doc` to `.docx` conversion)
- Docker and Docker Compose (optional)

### Required External Services

Configure credentials for the services used by your application:

- Groq API (Key A: resume segmentation and JD parsing)
- Google Gemini API (Key B: resume structured extraction)
- Azure Blob Storage
- Azure Cosmos DB
- Azure OpenAI (for applicable AI-powered features)

## Environment Setup

### 1. Create a `.env` file

Create a `.env` file in the backend directory.

### 2. Configure environment variables

Add the required configuration values based on `app/config.py` and `app/services/openai_service.py`.

Example environment variables:

```env
# Authentication
JWT_SECRET_KEY=your_jwt_secret
JWT_ALGORITHM=HS256

# Azure Blob Storage
AZURE_STORAGE_CONNECTION_STRING=your_storage_connection_string
AZURE_RESUME_CONTAINER=your_resume_container
AZURE_JD_CONTAINER=your_jd_container

# Evaluation Blob Container
AZURE_BLOB_EVALUATIONS_CONTAINER=algo-evaluations

# Azure Cosmos DB
COSMOS_URL=your_cosmos_endpoint
COSMOS_KEY=your_cosmos_key
COSMOS_DB=your_database_name
COSMOS_EVALUATIONS_CONTAINER=algo-evaluations

# Key A - Groq (resume Stage 1 segmentation + JD parsing)
GROQ_API_KEY_SEG_JD=your_groq_api_key
GROQ_MODEL_SEG_JD=llama-3.3-70b-versatile
SEG_JD_REQUEST_INTERVAL=2.0

# Key B - Google Gemini (resume Stage 2 structured extraction)
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL_NAME=gemini-3.5-flash-lite
GEMINI_REQUEST_INTERVAL=4.1

# Shared LLM settings
LLM_MAX_RETRIES=5

# Azure OpenAI
AZURE_OPENAI_CHAT_ENDPOINT=your_azure_openai_endpoint
AZURE_OPENAI_CHAT_KEY=your_azure_openai_key
AZURE_OPENAI_CHAT_DEPLOYMENT=your_deployment_name
AZURE_OPENAI_CHAT_API_VERSION=your_api_version
```

**Important:**
- Use the actual variable names defined in `app/config.py`.
- Some variables may have default values.
- Do not commit `.env` files or expose API keys and credentials in source control.
- Azure Document Intelligence credentials are not required for the Docling-based extraction implementation described below.
- `GEMINI_MAX_RETRIES` has been replaced by `LLM_MAX_RETRIES`, which applies to both Groq and Gemini calls.

## Installation

### 1. Navigate to the backend directory

```bash
cd backend
```

### 2. Create a virtual environment

Windows:

```powershell
python -m venv venv
```

Activate it:

```powershell
.\venv\Scripts\Activate.ps1
```

### 3. Upgrade pip

```bash
python -m pip install --upgrade pip
```

### 4. Install dependencies

```bash
pip install -r requirements.txt
```

Make sure `requirements.txt` includes both LLM client libraries:

```text
groq
google-genai
```

## Running the Application Locally

From the backend directory:

```bash
cd app
```

Start the FastAPI server:

```bash
python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

The application will be available at:

- API Base URL: http://localhost:8000
- Swagger API Documentation: http://localhost:8000/docs
- ReDoc Documentation: http://localhost:8000/redoc

## Resume and Job Description Extraction and Parsing

The platform uses a **Docling + Groq + Gemini architecture** for processing resumes and job descriptions.

### 1. Document Text Extraction – Docling

The `app/services/document_intelligence.py` module handles document text extraction using Docling. Both the **Upload Resume** and **Upload JD** flows use this same module.

Supported formats:

- PDF (`.pdf`)
- Microsoft Word (`.docx`)
- Legacy Microsoft Word (`.doc`)

For legacy `.doc` files, LibreOffice converts the document to `.docx` before Docling processes it.

#### Docling Features

- Text extraction from PDF and Word documents
- OCR support for scanned PDFs
- Table structure extraction
- Document layout and reading-order preservation
- Header and footer text extraction
- Hyperlink extraction
- Text cleanup and normalization
- Extraction quality validation
- Full-page OCR retry when extraction quality is insufficient
- Recovery of missing text lines from the original PDF text layer

Docling exports extracted content as Markdown and plain text.

#### Local Extraction Output

Extraction outputs are saved locally by default under:

```text
backend/app/services/resume_batch2/output/
```

Generated files may include:

- `.md` – Extracted Markdown content
- `.txt` – Extracted plain text
- `.json` – Raw Docling document output
- `_validation.json` – Extraction statistics and validation report
- `_original.pdf` / `_original.docx` / `_original.doc` – Original uploaded document

The output directory can be customized using:

```env
DOCLING_OUTPUT_FOLDER=D:\resumes\output
```

To disable local output saving, configure `SAVE_OUTPUTS = False` in `document_intelligence.py`.

### 2. AI-Based Structured Parsing – Groq and Gemini

After text extraction, the content is parsed into structured JSON by `app/services/openai_service.py`. Two separate API keys are used:

| Task | API Key | Provider |
|---|---|---|
| Resume Stage 1 – Section segmentation | `GROQ_API_KEY_SEG_JD` (Key A) | Groq |
| JD parsing | `GROQ_API_KEY_SEG_JD` (Key A, same key) | Groq |
| Resume Stage 2 – Structured extraction | `GEMINI_API_KEY` (Key B) | Google Gemini |

Each key has its own client, request-rate limiter, and rate-limit (HTTP 429) cool-down, so a rate limit on one key does not slow down the other.

#### Resume Parsing (two stages)

**Stage 1 – Segmentation (Groq, Key A):** splits the resume text into sections: contact, summary, skills, experience, projects, education, certifications, and other.

**Stage 2 – Structured extraction (Gemini, Key B):** receives the segmented sections plus the start of the raw resume text (for verification) and extracts:

- Candidate name and contact details
- Professional summary
- Technical and soft skills
- Educational qualifications
- Work experience
- Projects
- Certifications
- Other relevant candidate information

The backend then computes job durations and total experience from the extracted dates.

#### Job Description Parsing (Groq, Key A)

JD parsing extracts information such as:

- Job title
- Seniority and domain
- Required and nice-to-have skills
- Required years of experience
- Roles and responsibilities
- Educational requirements
- Location
- Job intelligence: role type, core skills, secondary skills, domain focus

### LLM Configuration

| Variable | Purpose | Default |
|---|---|---|
| `GROQ_API_KEY_SEG_JD` | Key A: resume segmentation and JD parsing | *(required)* |
| `GROQ_MODEL_SEG_JD` | Groq model for Key A | `llama-3.3-70b-versatile` |
| `SEG_JD_REQUEST_INTERVAL` | Minimum delay between requests on Key A | `2.0` seconds |
| `GROQ_MAX_COMPLETION_TOKENS` | Maximum output tokens per Groq request | `8192` |
| `GROQ_TIMEOUT_SECONDS` | Groq request timeout | `120` seconds |
| `GEMINI_API_KEY` | Key B: resume structured extraction | *(required)* |
| `GEMINI_MODEL_NAME` | Gemini model for Key B | `gemini-3.5-flash-lite` |
| `GEMINI_REQUEST_INTERVAL` | Minimum delay between requests on Key B | `4.1` seconds |
| `LLM_MAX_RETRIES` | Maximum retry attempts per request (both keys) | `5` |

**Notes:**

- Check the token and request limits of your Groq plan in the Groq console. A long resume can exceed a small tokens-per-minute limit; in that case Groq returns HTTP 413 and the backend reports that the request was too large.
- A daily quota error on either key stops that request immediately instead of retrying.
- If a key is missing, a warning is logged at startup and the stage that needs it fails with a clear message naming the missing variable.

## Processing Workflow

```text
        Resume / Job Description Upload
                     |
                     v
             Document Validation
                     |
                     v
              Docling Extraction
                     |
          +----------+----------+
          |                     |
          v                     v
      Resume Text            JD Text
          |                     |
          v                     |
  Stage 1: Segmentation         |
     (Groq, Key A)              |
          |                     |
          v                     v
  Stage 2: Extraction      JD Parsing
    (Gemini, Key B)       (Groq, Key A)
          |                     |
          v                     v
    Structured Resume     Structured JD
          |                     |
          +----------+----------+
                     |
                     v
          Recruitment Workflows
                     |
                     v
       Screening / Matching / Ranking
                     |
                     v
         Interview and Evaluation
                     |
                     v
            Report Generation
```

## Azure Service Integrations

### Azure Blob Storage

Used for storing uploaded documents and generated files, depending on the workflow.

Typical document categories include:

- Resumes
- Job descriptions
- Interview evaluation PDFs
- Other recruitment-related documents

### Azure Cosmos DB

Used for storing structured application data and metadata.

Evaluation-related data uses the configured evaluation container, which defaults to:

```text
algo-evaluations
```

Legacy Cosmos DB `evaluations` and interview-file containers remain readable where supported by the application.

### Azure OpenAI

Azure OpenAI is configured separately for applicable AI-powered workflows, such as chat or evaluation functionality, depending on the service implementation.

Resume and JD structured parsing described in this README uses Groq and Google Gemini, not Azure OpenAI.

## Test Azure OpenAI Chat

From the repository root, run:

```bash
python backend/test_llm.py
```

The script:

1. Loads the root `.env` file.
2. Checks the four `AZURE_OPENAI_CHAT_*` configuration settings.
3. Sends a short request to the configured Azure OpenAI deployment.
4. Verifies the response.

The script exits with:

- `0` – Successful test
- `1` – Configuration, connection, or response failure

The API key is not printed.

## Running with Docker

If Docker Compose is configured for the project, run:

```bash
docker compose up --build
```

To run containers in the background:

```bash
docker compose up --build -d
```

To stop the containers:

```bash
docker compose down
```

## Important Notes

- Ensure all required environment variables are configured before starting the backend.
- Keep API keys, connection strings, and JWT secrets private.
- Docling performs document text extraction locally within the backend processing workflow.
- Groq (Key A) performs resume segmentation and JD parsing; Gemini (Key B) performs resume structured extraction.
- LibreOffice must be installed and accessible through the system PATH for legacy `.doc` conversion.
- Azure Blob Storage and Cosmos DB must be reachable for workflows that depend on them.
- Azure OpenAI is used only by the applicable features that call its configured client.
- The frontend must use the correct backend API base URL.
- For local development, ensure the virtual environment is activated and the required dependencies are installed.

## Summary

The recruitment backend combines document processing, generative AI, and cloud services to automate recruitment workflows.

| Component | Responsibility |
|---|---|
| FastAPI | Backend APIs |
| Docling | Resume and JD text extraction |
| Groq (Key A) | Resume segmentation and JD parsing |
| Google Gemini (Key B) | Resume structured extraction |
| Azure Blob Storage | Document storage |
| Azure Cosmos DB | Structured data and metadata storage |
| Azure OpenAI | Applicable AI-powered features |
| Docker | Application containerization |

This architecture enables automated document processing, candidate information extraction, job requirement analysis, candidate screening, interview evaluation, and recruitment reporting.