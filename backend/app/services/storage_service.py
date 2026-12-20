"""SQLite persistence with optional Fernet at-rest encryption, retention cleanup, and audit logging."""

from __future__ import annotations

import asyncio
import hashlib
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Iterator

from cryptography.fernet import Fernet, InvalidToken

from app.core.paths import get_db_path
from app.core.config import get_settings
from app.schemas.analysis import AnalysisResultResponse
from app.schemas.chat import HistoryEntry

_DB_PATH = get_db_path()
_ENC_PREFIX = "enc::"
_VALID_RETENTION_DAYS = {7, 30, 90}


def _get_fernet(key_override: str | None = None) -> Fernet | None:
    key = (
        key_override
        or os.getenv("ANALYSIS_ENCRYPTION_KEY", "")
        or get_settings().analysis_encryption_key
    ).strip()
    if not key:
        return None
    return Fernet(key.encode("utf-8"))


def encrypt_payload_json(raw_json: str, fernet: Fernet | None = None) -> str:
    """Encrypt `raw_json` with Fernet when an encryption key is configured."""
    f = fernet or _get_fernet()
    if f is None:
        return raw_json
    token = f.encrypt(raw_json.encode("utf-8")).decode("utf-8")
    return f"{_ENC_PREFIX}{token}"


def decrypt_payload_json(stored: str, fernet: Fernet | None = None) -> str:
    """Decrypt Fernet-encrypted `payload_json`, falling back cleanly for legacy unencrypted rows."""
    if not stored:
        return stored
    if stored.startswith(_ENC_PREFIX):
        f = fernet or _get_fernet()
        if f is None:
            raise RuntimeError("ANALYSIS_ENCRYPTION_KEY is required to read encrypted analyses.")
        token = stored[len(_ENC_PREFIX) :]
        return f.decrypt(token.encode("utf-8")).decode("utf-8")
    # Also handle raw Fernet tokens without prefix if present
    if stored.startswith("gAAAAA"):
        f = fernet or _get_fernet()
        if f is not None:
            try:
                return f.decrypt(stored.encode("utf-8")).decode("utf-8")
            except InvalidToken:
                pass
    return stored


def _init_sqlite() -> None:
    with sqlite3.connect(_DB_PATH, timeout=10) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS analyses_store (
                analysis_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                filename TEXT NOT NULL,
                document_type TEXT NOT NULL,
                language TEXT NOT NULL,
                page_count INTEGER NOT NULL,
                summary TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS user_retention_settings (
                user_id TEXT PRIMARY KEY,
                retention_days INTEGER,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS audit_logs (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                action TEXT NOT NULL,
                resource_id TEXT,
                ip_hash TEXT,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_audit_logs_user
                ON audit_logs(user_id, created_at);
            """
        )
        # Migrate older audit_logs schemas if needed
        cols = {row[1] for row in conn.execute("PRAGMA table_info(audit_logs)").fetchall()}
        if "resource_id" not in cols:
            conn.execute("ALTER TABLE audit_logs ADD COLUMN resource_id TEXT")
        if "ip_hash" not in cols:
            conn.execute("ALTER TABLE audit_logs ADD COLUMN ip_hash TEXT")
        conn.commit()


_init_sqlite()


def migrate_encrypt_existing_analyses(fernet: Fernet | None = None) -> int:
    """Encrypt any legacy unencrypted rows in `analyses_store`."""
    f = fernet or _get_fernet()
    if f is None:
        return 0
    _init_sqlite()
    migrated = 0
    with sqlite3.connect(_DB_PATH, timeout=10) as conn:
        rows = conn.execute("SELECT analysis_id, payload_json FROM analyses_store").fetchall()
        for analysis_id, payload_json in rows:
            if not payload_json or payload_json.startswith(_ENC_PREFIX):
                continue
            encrypted = encrypt_payload_json(payload_json, fernet=f)
            conn.execute(
                "UPDATE analyses_store SET payload_json = ? WHERE analysis_id = ?",
                (encrypted, analysis_id),
            )
            migrated += 1
        conn.commit()
    return migrated


@contextmanager
def controlled_temp_workspace(prefix: str = "aimed_") -> Iterator[Path]:
    """Create an isolated temporary directory that is always wiped on exit."""
    with TemporaryDirectory(prefix=prefix) as tmp_dir:
        yield Path(tmp_dir)


def save_analysis_record(
    user_id: str,
    filename: str,
    result: AnalysisResultResponse,
) -> None:
    """Persist validated structured analysis per user_id (encrypted at rest when key set)."""
    now_iso = datetime.now(timezone.utc).isoformat()
    stored_payload = encrypt_payload_json(result.model_dump_json())
    _init_sqlite()
    with sqlite3.connect(_DB_PATH, timeout=10) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO analyses_store (
                analysis_id, user_id, filename, document_type,
                language, page_count, summary, payload_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                result.analysis_id,
                user_id,
                filename,
                result.document_type,
                result.language,
                result.page_count,
                result.summary,
                stored_payload,
                now_iso,
            ),
        )
        conn.commit()


def get_analysis_record(analysis_id: str, user_id: str) -> AnalysisResultResponse | None:
    """Fetch a stored analysis strictly checking user ownership."""
    _init_sqlite()
    with sqlite3.connect(_DB_PATH, timeout=10) as conn:
        row = conn.execute(
            "SELECT payload_json FROM analyses_store WHERE analysis_id = ? AND user_id = ?",
            (analysis_id, user_id),
        ).fetchone()
    if not row:
        return None
    raw_json = decrypt_payload_json(row[0])
    return AnalysisResultResponse.model_validate_json(raw_json)


def list_user_history(user_id: str, limit: int = 25) -> list[HistoryEntry]:
    """List analysis history belonging exclusively to user_id."""
    _init_sqlite()
    with sqlite3.connect(_DB_PATH, timeout=10) as conn:
        rows = conn.execute(
            """
            SELECT analysis_id, filename, document_type, language,
                   page_count, created_at, summary
            FROM analyses_store
            WHERE user_id = ?
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()

    return [
        HistoryEntry(
            analysis_id=r[0],
            filename=r[1],
            document_type=r[2],
            language=r[3],
            page_count=r[4],
            created_at=r[5],
            summary=r[6],
        )
        for r in rows
    ]


def delete_analysis_record(analysis_id: str, user_id: str) -> bool:
    """Delete an analysis owned by user_id."""
    _init_sqlite()
    with sqlite3.connect(_DB_PATH, timeout=10) as conn:
        cursor = conn.execute(
            "DELETE FROM analyses_store WHERE analysis_id = ? AND user_id = ?",
            (analysis_id, user_id),
        )
        conn.commit()
    return cursor.rowcount == 1


def get_retention_days(user_id: str) -> int | None:
    """Return configured retention days (7, 30, 90) or None for 'keep'."""
    _init_sqlite()
    with sqlite3.connect(_DB_PATH, timeout=10) as conn:
        row = conn.execute(
            "SELECT retention_days FROM user_retention_settings WHERE user_id = ?",
            (user_id,),
        ).fetchone()
    return row[0] if row else None


def set_retention_days(user_id: str, retention_days: int | None) -> int | None:
    """Set retention days (7, 30, 90, or None for 'keep')."""
    if retention_days is not None and retention_days not in _VALID_RETENTION_DAYS:
        raise ValueError("retention_days must be 7, 30, 90, or null ('keep').")
    now_iso = datetime.now(timezone.utc).isoformat()
    _init_sqlite()
    with sqlite3.connect(_DB_PATH, timeout=10) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO user_retention_settings (user_id, retention_days, updated_at)
            VALUES (?, ?, ?)
            """,
            (user_id, retention_days, now_iso),
        )
        conn.commit()
    return retention_days


def cleanup_expired_user_data(now: datetime | None = None) -> dict[str, int]:
    """Delete analyses and notifications older than each user's configured retention_days."""
    _init_sqlite()
    ref_now = now or datetime.now(timezone.utc)
    deleted_analyses = 0
    deleted_notifications = 0

    with sqlite3.connect(_DB_PATH, timeout=10) as conn:
        policies = conn.execute(
            "SELECT user_id, retention_days FROM user_retention_settings WHERE retention_days IS NOT NULL"
        ).fetchall()
        has_notifications = bool(
            conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='notifications'"
            ).fetchone()
        )
        for user_id, days in policies:
            if not isinstance(days, int) or days <= 0:
                continue
            cutoff_iso = (ref_now - timedelta(days=days)).isoformat()
            cur_a = conn.execute(
                "DELETE FROM analyses_store WHERE user_id = ? AND created_at < ?",
                (user_id, cutoff_iso),
            )
            deleted_analyses += cur_a.rowcount
            if has_notifications:
                cur_n = conn.execute(
                    "DELETE FROM notifications WHERE user_id = ? AND created_at < ?",
                    (user_id, cutoff_iso),
                )
                deleted_notifications += cur_n.rowcount
        conn.commit()

    return {
        "deleted_analyses": deleted_analyses,
        "deleted_notifications": deleted_notifications,
    }


async def retention_cleanup_scheduler(interval_seconds: int = 3600) -> None:
    """Background task that periodically enforces user data retention policies."""
    while True:
        try:
            cleanup_expired_user_data()
        except Exception:
            pass
        await asyncio.sleep(interval_seconds)


def hash_ip(ip_address: str | None, salt: str | None = None) -> str | None:
    """Hash a client IP address with a salt (never store raw IP)."""
    if not ip_address:
        return None
    effective_salt = salt or get_settings().audit_ip_salt
    digest = hashlib.sha256(f"{effective_salt}:{ip_address}".encode("utf-8")).hexdigest()
    return digest[:16]


def record_audit_log(
    user_id: str,
    action: str,
    resource_id: str | None = None,
    ip_address: str | None = None,
) -> None:
    """Record a privacy-safe audit log entry with resource_id and salted ip_hash."""
    _init_sqlite()
    entry_id = f"aud_{uuid.uuid4().hex[:16]}"
    now_iso = datetime.now(timezone.utc).isoformat()
    ip_hashed = hash_ip(ip_address)
    with sqlite3.connect(_DB_PATH, timeout=10) as conn:
        conn.execute(
            """
            INSERT INTO audit_logs (id, user_id, action, resource_id, ip_hash, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (entry_id, user_id, action, resource_id, ip_hashed, now_iso),
        )
        conn.commit()


def list_audit_logs(user_id: str, limit: int = 50) -> list[dict[str, Any]]:
    """Return the most recent audit log entries for `user_id`."""
    _init_sqlite()
    with sqlite3.connect(_DB_PATH, timeout=10) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT id, action, resource_id, ip_hash, created_at
            FROM audit_logs
            WHERE user_id = ?
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()
    return [dict(r) for r in rows]
