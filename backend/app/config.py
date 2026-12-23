"""
Vakalat AI — Configuration Module
Loads environment variables and centralized paths for Phase 0 and beyond.
"""
from pathlib import Path
import os
from dotenv import load_dotenv

# Base directories
BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent

# Load .env file from project root or backend dir
env_path = PROJECT_ROOT / ".env"
if env_path.exists():
    load_dotenv(dotenv_path=env_path)
else:
    load_dotenv()

# Data Paths
DATA_DIR = PROJECT_ROOT / "data"
ACTS_DIR = DATA_DIR / "Acts"

_chroma_env = os.getenv("CHROMA_PERSIST_DIR", "").strip()
if _chroma_env:
    _chroma_path = Path(_chroma_env)
    CHROMA_DIR = _chroma_path if _chroma_path.is_absolute() else (PROJECT_ROOT / _chroma_path)
else:
    CHROMA_DIR = DATA_DIR / "chroma_db"

CHUNKS_DIR = DATA_DIR / "chunks"

# Auto-build ChromaDB from data/Acts/*.pdf on startup if collection is empty (useful on fresh cloud hosts)
AUTO_INGEST_ON_EMPTY = os.getenv("AUTO_INGEST_ON_EMPTY", "true").strip().lower() == "true"

# Ensure runtime directories exist
CHROMA_DIR.mkdir(parents=True, exist_ok=True)
CHUNKS_DIR.mkdir(parents=True, exist_ok=True)

# Chunking Configuration
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "1000"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "200"))

# Vector DB Configuration
COLLECTION_NAME = os.getenv("CHROMA_COLLECTION_NAME", "indian_laws")

# API Keys and Embedding Configuration
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "").strip()
EMBEDDING_PROVIDER = os.getenv("EMBEDDING_PROVIDER", "local").strip().lower()

# Embedding Models
GEMINI_EMBEDDING_MODEL = os.getenv("GEMINI_EMBEDDING_MODEL", "models/text-embedding-004")
LOCAL_EMBEDDING_MODEL = os.getenv("LOCAL_EMBEDDING_MODEL", "all-MiniLM-L6-v2")

# LLM Model Configuration
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
GEMINI_SMALL_MODEL = os.getenv("GEMINI_SMALL_MODEL", "gemini-3.1-flash-lite").strip()
GEMINI_FALLBACK_MODEL = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-3.1-flash-lite").strip()
ANSWER_CACHE_TTL_SECONDS = max(0, int(os.getenv("ANSWER_CACHE_TTL_SECONDS", "900")))

# Application database (local libpq defaults unless DATABASE_URL is set)
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql:///vakalat_db").strip()
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

# JWT Authentication Configuration
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "vakalat-dev-secret-change-in-production")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "1440"))  # 24 hours

# Google web sign-in. Leave these empty to keep password-only sign-in.
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "").strip()
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
GOOGLE_REDIRECT_URI = os.getenv("GOOGLE_REDIRECT_URI", "").strip()
GOOGLE_FRONTEND_ORIGIN = os.getenv("GOOGLE_FRONTEND_ORIGIN", "").strip().rstrip("/")
