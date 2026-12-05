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

# Database Configuration (SQLite default, override with PostgreSQL URL in .env)
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DATA_DIR / 'vakalat.db'}").strip()
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

# JWT Authentication Configuration
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "vakalat-dev-secret-change-in-production")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "1440"))  # 24 hours

# Testing Mode: bypasses Phase 2 subscription paywall for all authenticated users
FREE_TESTING_MODE = os.getenv("FREE_TESTING_MODE", "true").strip().lower() == "true"
