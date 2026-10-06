import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

# JWT Configuration
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM")
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "60"))

MAX_ACTIVE_SESSIONS = int(os.getenv("MAX_ACTIVE_SESSIONS", 10))
SESSION_TIMEOUT_MINUTES = int(os.getenv("SESSION_TIMEOUT_MINUTES", 5))

# Azure Storage Configuration
AZURE_STORAGE_CONNECTION_STRING = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
AZURE_RESUME_CONTAINER = os.getenv("AZURE_RESUME_CONTAINER")
AZURE_JD_CONTAINER = os.getenv("AZURE_JD_CONTAINER")
AZURE_INTERVIEW_CONTAINER = os.getenv("AZURE_INTERVIEW_CONTAINER", "interview-files")  # NEW
AZURE_SCREENING_REPORTS_CONTAINER = os.getenv("AZURE_SCREENING_REPORTS_CONTAINER","resume-screening-reports")

# Azure Cosmos DB Configuration
COSMOS_URL = os.getenv("COSMOS_URL")
COSMOS_KEY = os.getenv("COSMOS_KEY")
COSMOS_DB = os.getenv("COSMOS_DB")
COSMOS_USER_CONTAINER = os.getenv("COSMOS_USER_CONTAINER", "users")
COSMOS_RESUME_CONTAINER = os.getenv("COSMOS_RESUME_CONTAINER", "resumes")
COSMOS_JD_CONTAINER = os.getenv("COSMOS_JD_CONTAINER", "jobdescriptions")
COSMOS_SCREENING_CONTAINER = os.getenv("COSMOS_SCREENING_CONTAINER", "screened_resumes")
COSMOS_EVALUATIONS_CONTAINER = os.getenv("COSMOS_EVALUATIONS_CONTAINER", "evaluations")

# Azure Document Intelligence Configuration
AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT = os.getenv("AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT")
AZURE_DOCUMENT_INTELLIGENCE_KEY = os.getenv("AZURE_DOCUMENT_INTELLIGENCE_KEY")

# Azure OpenAI Configuration
AZURE_OPENAI_CHAT_ENDPOINT = os.getenv("AZURE_OPENAI_CHAT_ENDPOINT")
AZURE_OPENAI_CHAT_KEY = os.getenv("AZURE_OPENAI_CHAT_KEY")
AZURE_OPENAI_CHAT_DEPLOYMENT = os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT")
AZURE_OPENAI_CHAT_API_VERSION = os.getenv("AZURE_OPENAI_CHAT_API_VERSION")

AZURE_OPENAI_EMBED_ENDPOINT = os.getenv("AZURE_OPENAI_EMBED_ENDPOINT")
AZURE_OPENAI_EMBED_KEY = os.getenv("AZURE_OPENAI_EMBED_KEY")
AZURE_OPENAI_EMBED_DEPLOYMENT = os.getenv("AZURE_OPENAI_EMBED_DEPLOYMENT")
AZURE_OPENAI_EMBED_API_VERSION = os.getenv("AZURE_OPENAI_EMBED_API_VERSION")

# Azure Speech Services Configuration (NEW)
AZURE_SPEECH_KEY = os.getenv("AZURE_SPEECH_KEY")
AZURE_SPEECH_REGION = os.getenv("AZURE_SPEECH_REGION", "eastus")

# Evaluation Settings (NEW)
TEMPERATURE = float(os.getenv("TEMPERATURE", 0.7))
MAX_TOKENS = int(os.getenv("MAX_TOKENS", 2000))

AVATAR_MAPPING = {
    "Harry": {"AVATAR_STYLE": "business", "TTS_VOICE": "en-US-JacobNeural"},
    "Jeff": {"AVATAR_STYLE": "business", "TTS_VOICE": "en-US-LewisMultilingualNeural"},
    "Lisa": {"AVATAR_STYLE": "casual-sitting", "TTS_VOICE": "en-US-JennyMultilingualNeural"},
    "Lori": {"AVATAR_STYLE": "graceful", "TTS_VOICE": "en-US-NancyMultilingualNeural"},
    "Max": {"AVATAR_STYLE": "formal", "TTS_VOICE": "en-US-SamuelMultilingualNeural"},
    "Meg": {"AVATAR_STYLE": "formal", "TTS_VOICE": "en-US-SerenaMultilingualNeural"}
}

DEFAULT_AVATAR_CHARACTER = "Lisa"
BASE_URL = os.getenv("BASE_URL", "http://localhost:3000")
INTERVIEW_PATH_PREFIX = os.getenv("INTERVIEW_PATH_PREFIX", "/interview")

# Azure Cost Management Configuration (resource group scope)
AZURE_SUBSCRIPTION_ID = (os.getenv("AZURE_SUBSCRIPTION_ID") or "").strip()
AZURE_RESOURCE_GROUP = (os.getenv("AZURE_RESOURCE_GROUP") or "").strip()
AZURE_TENANT_ID = (os.getenv("AZURE_TENANT_ID") or "").strip()
AZURE_CLIENT_ID = (os.getenv("AZURE_CLIENT_ID") or "").strip()
AZURE_CLIENT_SECRET = (os.getenv("AZURE_CLIENT_SECRET") or "").strip()
