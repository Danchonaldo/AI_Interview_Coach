"""Database engine, schema creation and the additive, non-destructive migration.

Team rule (2026-12-07): the existing database is never reset or deleted automatically.
`create_all` creates missing *tables* but cannot add *columns*, so `migrate()` adds v2 columns
with `ALTER TABLE ... ADD COLUMN` after copying the database file to `data/backups/`.
Columns are never dropped or renamed. If anything fails, startup stops and the copy is kept.
"""
from __future__ import annotations

import logging
import shutil
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlmodel import SQLModel, create_engine

log = logging.getLogger("interview_coach.db")

# (table, column, DDL). Defaults describe v1 rows: no follow-ups for old sessions,
# old questions are general base questions.
MIGRATIONS: list[tuple[str, str, str]] = [
    ("interviewsession", "resume_id", "INTEGER REFERENCES resume(id)"),
    ("interviewsession", "max_follow_ups", "INTEGER NOT NULL DEFAULT 0"),
    ("interviewsession", "mode", "VARCHAR NOT NULL DEFAULT 'training'"),
    ("question", "kind", "VARCHAR NOT NULL DEFAULT 'base'"),
    ("question", "parent_question_id", "INTEGER REFERENCES question(id)"),
    ("question", "source", "VARCHAR NOT NULL DEFAULT 'general'"),
    ("question", "project_ref", "VARCHAR"),
    ("answer", "input_type", "VARCHAR NOT NULL DEFAULT 'text'"),
]


class MigrationError(RuntimeError):
    pass


def _sqlite_file(database_url: str) -> Path | None:
    if database_url.startswith("sqlite:///"):
        path = database_url.removeprefix("sqlite:///")
        if path and path != ":memory:":
            return Path(path)
    return None


def make_engine(database_url: str) -> Engine:
    db_path = _sqlite_file(database_url)
    if db_path is not None:
        db_path.parent.mkdir(parents=True, exist_ok=True)
    if database_url.startswith("sqlite"):
        return create_engine(database_url, connect_args={"check_same_thread": False})
    return create_engine(database_url)


def pending_migrations(engine: Engine) -> list[tuple[str, str, str]]:
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    pending = []
    for table, column, ddl in MIGRATIONS:
        if table in tables and column not in {c["name"] for c in insp.get_columns(table)}:
            pending.append((table, column, ddl))
    return pending


def _engine_sqlite_file(engine: Engine) -> Path | None:
    # engine.url.database, not str(engine.url): the string form percent-escapes "C:" etc.
    if engine.url.get_backend_name() != "sqlite":
        return None
    database = engine.url.database
    return Path(database) if database and database != ":memory:" else None


def backup_database(engine: Engine) -> Path | None:
    db_path = _engine_sqlite_file(engine)
    if db_path is None or not db_path.exists():
        return None
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    target = db_path.parent / "backups" / f"{db_path.stem}.{stamp}{db_path.suffix}"
    target.parent.mkdir(parents=True, exist_ok=True)
    engine.dispose()  # release pooled connections before copying the file
    shutil.copy2(db_path, target)
    return target


def migrate(engine: Engine) -> list[str]:
    """Add missing v2 columns. Returns the applied column names (empty if up to date)."""
    pending = pending_migrations(engine)
    if not pending:
        return []
    backup = backup_database(engine)
    log.warning("database migration: adding %s; backup: %s",
                [f"{t}.{c}" for t, c, _ in pending], backup)
    statements = [f'ALTER TABLE "{table}" ADD COLUMN "{column}" {ddl}' for table, column, ddl in pending]
    try:
        if engine.url.get_backend_name() == "sqlite":
            # Python's sqlite3 driver auto-commits DDL; run the batch in one explicit
            # transaction so a failure leaves the schema exactly as it was.
            raw = engine.raw_connection()
            try:
                driver = raw.driver_connection
                old_isolation = driver.isolation_level
                driver.isolation_level = None
                cur = driver.cursor()
                cur.execute("BEGIN")
                try:
                    for stmt in statements:
                        cur.execute(stmt)
                    cur.execute("COMMIT")
                except Exception:
                    cur.execute("ROLLBACK")
                    raise
                finally:
                    driver.isolation_level = old_isolation
            finally:
                raw.close()
        else:
            with engine.begin() as conn:
                for stmt in statements:
                    conn.execute(text(stmt))
    except Exception as e:  # keep the backup, never delete anything
        raise MigrationError(
            f"database migration failed ({type(e).__name__}: {e}). The database was not deleted; "
            f"a copy is at {backup}."
        ) from e
    return [f"{t}.{c}" for t, c, _ in pending]


def init_db(engine: Engine) -> None:
    # Import models so their tables are registered on SQLModel.metadata.
    from app import models  # noqa: F401

    SQLModel.metadata.create_all(engine)  # creates missing tables only (e.g. `resume`)
    migrate(engine)  # adds missing columns to existing tables
