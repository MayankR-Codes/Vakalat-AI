"""
Vakalat AI — SQLite to PostgreSQL Database Migration Script
===========================================================
Migrates all application tables (`users`, `quiz_sessions`, `quiz_attempts`, and
any future ORM tables registered on Base.metadata) from a local SQLite database
(e.g. `data/vakalat.db`) to a target PostgreSQL database, preserving primary keys
and resetting PostgreSQL auto-increment sequences.

Usage:
    # Preview source row counts without writing to PostgreSQL
    python backend/scripts/migrate_sqlite_to_postgres.py --dry-run

    # Migrate using DATABASE_URL from .env as the target PostgreSQL database
    python backend/scripts/migrate_sqlite_to_postgres.py

    # Explicit source and target URLs
    python backend/scripts/migrate_sqlite_to_postgres.py \
        --source sqlite:///data/vakalat.db \
        --target postgresql://user:password@host:5432/vakalat_db

    # Wipe target PostgreSQL tables first and perform a clean copy
    python backend/scripts/migrate_sqlite_to_postgres.py --reset
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.engine import Engine

# Support both module execution and direct CLI script execution
try:
    from ..app.config import DATA_DIR, DATABASE_URL
    from ..app.db.database import Base
    from ..app.models import history, quiz, user  # noqa: F401
except ImportError:
    CURRENT_DIR = Path(__file__).resolve().parent
    BACKEND_DIR = CURRENT_DIR.parent
    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))

    from app.config import DATA_DIR, DATABASE_URL
    from app.db.database import Base
    from app.models import history, quiz, user  # noqa: F401


def normalize_postgres_url(url: str) -> str:
    """Normalizes legacy postgres:// URLs for SQLAlchemy 2.0+."""
    cleaned = url.strip()
    if cleaned.startswith("postgres://"):
        cleaned = cleaned.replace("postgres://", "postgresql://", 1)
    return cleaned


def resolve_source_url(source: str | None) -> str:
    """Resolves the source SQLite URL, defaulting to data/vakalat.db."""
    if source:
        return source.strip()
    return f"sqlite:///{DATA_DIR / 'vakalat.db'}"


def resolve_target_url(target: str | None) -> str:
    """Resolves and validates the target PostgreSQL URL."""
    url = normalize_postgres_url(target or os.getenv("POSTGRES_URL") or DATABASE_URL)
    if not url.startswith("postgresql"):
        raise ValueError(
            "Target DATABASE_URL must be a PostgreSQL connection string "
            "(e.g. postgresql://user:pass@host:5432/vakalat_db). "
            f"Got: {url.split('://', 1)[0]}://"
        )
    return url


def count_rows(engine: Engine) -> dict[str, int]:
    """Returns row counts for every table registered in Base.metadata."""
    counts: dict[str, int] = {}
    with engine.connect() as conn:
        available = set(inspect(conn).get_table_names())
        for table in Base.metadata.sorted_tables:
            if table.name not in available:
                counts[table.name] = 0
                continue
            total = conn.execute(select(func.count()).select_from(table)).scalar() or 0
            counts[table.name] = int(total)
    return counts


def reset_postgres_sequences(target_engine: Engine) -> None:
    """Aligns PostgreSQL serial/identity sequences after explicit-ID inserts."""
    with target_engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            pk_cols = list(table.primary_key.columns)
            if len(pk_cols) != 1:
                continue
            pk_name = pk_cols[0].name
            conn.execute(
                text(
                    "SELECT setval("
                    f"pg_get_serial_sequence('{table.name}', '{pk_name}'), "
                    f"COALESCE((SELECT MAX({pk_name}) FROM {table.name}), 1), "
                    f"(SELECT COUNT(*) > 0 FROM {table.name})"
                    ")"
                )
            )


def migrate_sqlite_to_postgres(
    source_url: str,
    target_url: str | None = None,
    *,
    reset: bool = False,
    dry_run: bool = False,
) -> dict[str, int]:
    """Copies all ORM tables in foreign-key order from source DB to target DB."""
    if source_url.startswith("sqlite:///"):
        sqlite_path = Path(source_url.replace("sqlite:///", "", 1))
        if not sqlite_path.exists():
            raise FileNotFoundError(f"Source SQLite database not found: {sqlite_path}")

    source_engine = create_engine(
        source_url,
        connect_args={"check_same_thread": False} if source_url.startswith("sqlite") else {},
    )
    source_counts = count_rows(source_engine)

    print("Source tables & row counts:")
    for name, total in source_counts.items():
        print(f"  - {name}: {total}")

    if dry_run:
        print("\n[DRY RUN] No changes written to PostgreSQL.")
        return source_counts

    resolved_target = resolve_target_url(target_url)
    target_engine = create_engine(resolved_target, pool_pre_ping=True, pool_recycle=1800)

    # Ensure target schema exists on PostgreSQL
    Base.metadata.create_all(bind=target_engine)

    inserted_counts: dict[str, int] = {}
    with target_engine.begin() as target_conn, source_engine.connect() as source_conn:
        if reset:
            table_names = ", ".join(t.name for t in reversed(Base.metadata.sorted_tables))
            if table_names:
                target_conn.execute(text(f"TRUNCATE TABLE {table_names} RESTART IDENTITY CASCADE"))

        for table in Base.metadata.sorted_tables:
            if not source_counts[table.name]:
                inserted_counts[table.name] = 0
                continue
            rows = source_conn.execute(select(table)).mappings().all()
            if not rows:
                inserted_counts[table.name] = 0
                continue

            pk_cols = list(table.primary_key.columns)
            existing_ids: set = set()
            if not reset and len(pk_cols) == 1:
                pk_col = pk_cols[0]
                existing_ids = set(target_conn.execute(select(pk_col)).scalars().all())

            to_insert = [
                dict(row)
                for row in rows
                if len(pk_cols) != 1 or row[pk_cols[0].name] not in existing_ids
            ]

            if to_insert:
                target_conn.execute(table.insert(), to_insert)
            inserted_counts[table.name] = len(to_insert)

    reset_postgres_sequences(target_engine)

    print("\nMigration to PostgreSQL complete:")
    for name, inserted in inserted_counts.items():
        print(f"  - {name}: inserted {inserted} row(s)")
    return inserted_counts


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Migrate Vakalat AI database from SQLite to PostgreSQL."
    )
    parser.add_argument(
        "--source",
        default=None,
        help="Source SQLite SQLAlchemy URL (default: sqlite:///data/vakalat.db).",
    )
    parser.add_argument(
        "--target",
        default=None,
        help="Target PostgreSQL URL (default: POSTGRES_URL or DATABASE_URL from .env).",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Truncate target PostgreSQL tables before migrating.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Inspect source SQLite row counts without writing to PostgreSQL.",
    )
    args = parser.parse_args()

    try:
        migrate_sqlite_to_postgres(
            source_url=resolve_source_url(args.source),
            target_url=args.target,
            reset=args.reset,
            dry_run=args.dry_run,
        )
    except Exception as exc:
        print(f"[ERROR] Migration failed: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
