"""
Vakalat AI — SQLAlchemy Database Setup
======================================
PostgreSQL application storage with support for existing SQLite installations.
Configure via DATABASE_URL in .env.
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from ..config import DATABASE_URL

# SQLite requires check_same_thread=False; PostgreSQL benefits from pool_recycle
is_sqlite = DATABASE_URL.startswith("sqlite")
connect_args = {"check_same_thread": False} if is_sqlite else {}
engine_kwargs = {"pool_pre_ping": True, "hide_parameters": True}
if not is_sqlite:
    engine_kwargs["pool_recycle"] = 1800

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    **engine_kwargs,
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
    from ..models import user, quiz, history  # noqa: F401
    Base.metadata.create_all(bind=engine)
