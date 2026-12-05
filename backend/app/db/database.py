"""
Vakalat AI — SQLAlchemy Database Setup
======================================
Supports SQLite (default for local development) and PostgreSQL (production).
Configure via DATABASE_URL in .env.
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from ..config import DATABASE_URL

# SQLite requires check_same_thread=False for FastAPI multi-threaded requests
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    """
    FastAPI dependency that yields a database session and ensures it closes.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """
    Creates all database tables if they do not exist.
    Called on FastAPI application startup.
    """
    # Import models so Base.metadata registers all tables
    from ..models import user, quiz  # noqa: F401
    Base.metadata.create_all(bind=engine)
