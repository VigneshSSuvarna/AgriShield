from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
import psycopg
from psycopg.rows import dict_row

# Load backend/.env if present when running locally; Render injects env vars directly
_BACKEND_DIR = Path(__file__).resolve().parent
load_dotenv(_BACKEND_DIR / ".env")


class DuplicateEmailError(Exception):
    """Raised when attempting to register a user email that already exists."""


_CREATE_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    email VARCHAR(255) NOT NULL UNIQUE,
    full_name VARCHAR(120),
    password_hash TEXT NOT NULL,
    role VARCHAR(32) NOT NULL DEFAULT 'farmer',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_users_email
    ON users (email);

CREATE TABLE IF NOT EXISTS diagnosis_logs (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    prediction TEXT NOT NULL,
    probabilities JSONB NOT NULL,
    truth_table_flags JSONB NOT NULL,
    shap_drivers JSONB NOT NULL,
    markdown_report TEXT NOT NULL,
    input_payload JSONB
);

ALTER TABLE diagnosis_logs
    ADD COLUMN IF NOT EXISTS user_id INTEGER REFERENCES users(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_diagnosis_logs_created_at
    ON diagnosis_logs (created_at DESC, id DESC);

CREATE INDEX IF NOT EXISTS idx_diagnosis_logs_user_id
    ON diagnosis_logs (user_id);
"""


def get_database_url() -> str:
    """Read DATABASE_URL from the environment and validate it is set."""
    db_url = os.getenv("DATABASE_URL", "").strip()
    if not db_url:
        raise RuntimeError(
            "DATABASE_URL is not set. Add your PostgreSQL connection URI to "
            "backend/.env (for local runs) or Render environment variables."
        )
    return db_url


def _connect() -> psycopg.Connection[Any]:
    """Open a PostgreSQL connection using DATABASE_URL."""
    return psycopg.connect(get_database_url(), row_factory=dict_row)


def init_db() -> None:
    """Create users and diagnosis_logs tables and indexes if they do not exist."""
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(_CREATE_TABLES_SQL)
        conn.commit()


def create_user(
    *,
    email: str,
    password_hash: str,
    full_name: Optional[str] = None,
    role: str = "farmer",
) -> Dict[str, Any]:
    """Insert a new user credential record and return safe profile fields."""
    normalized_email = email.strip().lower()
    cleaned_name = (
        full_name.strip()
        if isinstance(full_name, str) and full_name.strip()
        else None
    )

    insert_sql = """
    INSERT INTO users (email, full_name, password_hash, role)
    VALUES (%s, %s, %s, %s)
    RETURNING id, email, full_name, role, is_active, created_at, updated_at;
    """

    try:
        with _connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    insert_sql,
                    (normalized_email, cleaned_name, password_hash, role),
                )
                row = cur.fetchone()
            conn.commit()
    except psycopg.errors.UniqueViolation as exc:
        raise DuplicateEmailError("An account with this email already exists.") from exc

    return dict(row) if row is not None else {}


def get_user_by_email(email: str) -> Optional[Dict[str, Any]]:
    """Fetch user record (including password_hash) by normalized email."""
    normalized_email = email.strip().lower()
    query_sql = """
    SELECT
        id,
        email,
        full_name,
        password_hash,
        role,
        is_active,
        created_at,
        updated_at
    FROM users
    WHERE email = %s;
    """

    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(query_sql, (normalized_email,))
            row = cur.fetchone()

    return dict(row) if row is not None else None


def get_user_by_id(user_id: int) -> Optional[Dict[str, Any]]:
    """Fetch public/safe user profile fields by user ID."""
    query_sql = """
    SELECT
        id,
        email,
        full_name,
        role,
        is_active,
        created_at,
        updated_at
    FROM users
    WHERE id = %s;
    """

    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(query_sql, (int(user_id),))
            row = cur.fetchone()

    return dict(row) if row is not None else None


def save_diagnosis_log(
    *,
    prediction: str,
    probabilities: Dict[str, Any],
    truth_table_flags: List[Dict[str, Any]],
    shap_drivers: List[Dict[str, Any]],
    markdown_report: str,
    input_payload: Optional[Dict[str, Any]] = None,
    created_at: Optional[datetime] = None,
    user_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Insert a completed diagnosis record and return the stored row."""
    timestamp = created_at or datetime.now(timezone.utc)
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)

    insert_sql = """
    INSERT INTO diagnosis_logs (
        user_id,
        created_at,
        prediction,
        probabilities,
        truth_table_flags,
        shap_drivers,
        markdown_report,
        input_payload
    )
    VALUES (%s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s, %s::jsonb)
    RETURNING
        id,
        user_id,
        created_at,
        prediction,
        probabilities,
        truth_table_flags,
        shap_drivers,
        markdown_report,
        input_payload;
    """

    params = (
        user_id,
        timestamp,
        prediction,
        json.dumps(probabilities),
        json.dumps(truth_table_flags),
        json.dumps(shap_drivers),
        markdown_report,
        json.dumps(input_payload) if input_payload is not None else None,
    )

    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(insert_sql, params)
            row = cur.fetchone()
        conn.commit()

    return dict(row) if row is not None else {}


def list_diagnosis_logs(limit: int = 20, offset: int = 0) -> List[Dict[str, Any]]:
    """Retrieve stored diagnosis records ordered newest-first."""
    safe_limit = max(1, min(int(limit), 100))
    safe_offset = max(0, int(offset))

    query_sql = """
    SELECT
        id,
        user_id,
        created_at,
        prediction,
        probabilities,
        truth_table_flags,
        shap_drivers,
        markdown_report,
        input_payload
    FROM diagnosis_logs
    ORDER BY created_at DESC, id DESC
    LIMIT %s OFFSET %s;
    """

    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(query_sql, (safe_limit, safe_offset))
            rows = cur.fetchall()

    return [dict(r) for r in rows]


def get_diagnosis_log(log_id: int) -> Optional[Dict[str, Any]]:
    """Fetch a single diagnosis record by ID, or None if not found."""
    query_sql = """
    SELECT
        id,
        user_id,
        created_at,
        prediction,
        probabilities,
        truth_table_flags,
        shap_drivers,
        markdown_report,
        input_payload
    FROM diagnosis_logs
    WHERE id = %s;
    """

    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(query_sql, (int(log_id),))
            row = cur.fetchone()

    return dict(row) if row is not None else None


def save_diagnosis(
    *,
    prediction: str,
    probabilities: Dict[str, Any],
    truth_table_flags: List[Dict[str, Any]],
    shap_drivers: List[Dict[str, Any]],
    markdown_report: str,
    input_payload: Optional[Dict[str, Any]] = None,
    created_at: Optional[datetime] = None,
    user_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Alias for save_diagnosis_log persisting markdown_report in PostgreSQL."""
    return save_diagnosis_log(
        prediction=prediction,
        probabilities=probabilities,
        truth_table_flags=truth_table_flags,
        shap_drivers=shap_drivers,
        markdown_report=markdown_report,
        input_payload=input_payload,
        created_at=created_at,
        user_id=user_id,
    )


def clear_diagnosis_logs() -> None:
    """Delete all rows from diagnosis_logs and restart its identity sequence."""
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute("TRUNCATE TABLE diagnosis_logs RESTART IDENTITY;")
        conn.commit()
