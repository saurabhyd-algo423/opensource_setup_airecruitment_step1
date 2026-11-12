# AI-Based Recruitment Backend

This backend powers the AI recruitment platform for resume screening, job description management, interview processing, evaluation, and report generation.

## Overview

The service is built with FastAPI and provides APIs for:
- user authentication and session management
- resume and job description upload
- candidate screening and ranking
- interview-related workflows
- evaluation and report generation
- integration with Azure Storage, Cosmos DB, OpenAI, and Document Intelligence

## Project Structure

- app/main.py - FastAPI application entry point
- app/auth.py - authentication and JWT helpers
- app/config.py - environment variables and service configuration
- app/models/ - Pydantic models for tasks, evaluations, and related entities
- app/services/ - integrations for Azure Blob, Cosmos DB, OpenAI, resumes, and evaluations

## Prerequisites

- Python 3.11+
- pip
- Docker (optional)
- Azure credentials for:
  - Azure Blob Storage
  - Azure Cosmos DB
  - Azure OpenAI
  - Azure Document Intelligence
  - Azure Speech Services

## Environment Setup

1. Create a .env file in this folder.
2. Add the required environment variables for the services used in app/config.py.
3. Example variables include:
   - JWT_SECRET_KEY
   - JWT_ALGORITHM
   - AZURE_STORAGE_CONNECTION_STRING
   - AZURE_RESUME_CONTAINER
   - AZURE_JD_CONTAINER
   - AZURE_BLOB_EVALUATIONS_CONTAINER (defaults to `algo-evaluations`)
   - COSMOS_URL
   - COSMOS_KEY
   - COSMOS_DB
   - COSMOS_EVALUATIONS_CONTAINER (defaults to `algo-evaluations`)
   - AZURE_OPENAI_CHAT_ENDPOINT
   - AZURE_OPENAI_CHAT_KEY
   - AZURE_OPENAI_CHAT_DEPLOYMENT
   - AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT
   - AZURE_DOCUMENT_INTELLIGENCE_KEY

## Installation

```bash
pip install -r requirements.txt
```

## Run Locally

```bash
cd app
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

The API documentation will be available at:
- http://localhost:8000/docs
- http://localhost:8000/redoc

## Test Azure OpenAI chat

From the repository root, run:

```bash
python backend/test_llm.py
```

The script loads the root `.env`, checks the four `AZURE_OPENAI_CHAT_*` settings,
sends a short request to the configured deployment, and verifies the response.
It exits with status 0 on success and 1 on configuration, connection, or response
failure. It does not print the API key.

## Run with Docker

```bash
docker compose up --build
```

## Notes

- The backend expects the frontend to call the API at the configured base URL.
- Interview evaluation metadata and PDFs use the `algo-evaluations` Cosmos DB and Blob Storage containers by default. Legacy Cosmos `evaluations` and interview-file containers remain readable.
- Ensure your Azure resources are reachable and credentials are valid before starting the service.
- For local development, make sure the required environment variables are loaded correctly.
