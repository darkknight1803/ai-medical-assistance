"""User-owned allergy/health profile: Supabase users table for signed-in
users (service-role key), SQLite for demo guests/local runs."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from app.core.paths import get_db_path
from app.core.config import Settings, get_settings
from app.services import supabase_store

_DB_PATH = get_db_path()


class UserHealthProfile(BaseModel):
    allergies: list[str] = Field(default_factory=list)
    pregnant: bool = False
    kidney_issue: bool = False
    liver_issue: bool = False
    age: int | None = Field(default=None, ge=0, le=130)


def _init_profile_storage() -> None:
    with sqlite3.connect(_DB_PATH, timeout=10) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS user_health_profiles (
                user_id TEXT PRIMARY KEY,
                allergies_json TEXT NOT NULL DEFAULT '[]',
                pregnant INTEGER NOT NULL DEFAULT 0,
                kidney_issue INTEGER NOT NULL DEFAULT 0,
                liver_issue INTEGER NOT NULL DEFAULT 0,
                age INTEGER,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


_init_profile_storage()


def get_user_profile(user_id: str, settings: Settings | None = None) -> UserHealthProfile:
    """Fetch user's health profile from Supabase (signed-in) or SQLite (guest)."""
    settings = settings or get_settings()
    if supabase_store.use_supabase(user_id, settings):
        rows = supabase_store.select_rows(
            "users", user_id,
            select="allergies,pregnant,kidney_issue,liver_issue,age",
            limit=1, settings=settings, user_column="id",
        )
        if not rows:
            return UserHealthProfile()
        row = rows[0]
        return UserHealthProfile(
            allergies=row.get("allergies") or [],
            pregnant=bool(row.get("pregnant")),
            kidney_issue=bool(row.get("kidney_issue")),
            liver_issue=bool(row.get("liver_issue")),
            age=row.get("age"),
        )

    _init_profile_storage()
    with sqlite3.connect(_DB_PATH, timeout=10) as conn:
        row = conn.execute(
            """
            SELECT allergies_json, pregnant, kidney_issue, liver_issue, age
            FROM user_health_profiles
            WHERE user_id = ?
            """,
            (user_id,),
        ).fetchone()
    if not row:
        return UserHealthProfile()
    try:
        allergies = json.loads(row[0]) if row[0] else []
    except Exception:
        allergies = []
    return UserHealthProfile(
        allergies=[str(a).strip() for a in allergies if str(a).strip()],
        pregnant=bool(row[1]),
        kidney_issue=bool(row[2]),
        liver_issue=bool(row[3]),
        age=row[4],
    )


def save_user_profile(
    user_id: str,
    profile: UserHealthProfile,
    settings: Settings | None = None,
) -> UserHealthProfile:
    """Save user's health profile to Supabase (signed-in) or SQLite (guest)."""
    cleaned_allergies = list(
        dict.fromkeys(a.strip() for a in profile.allergies if a and a.strip())
    )
    cleaned = UserHealthProfile(
        allergies=cleaned_allergies,
        pregnant=bool(profile.pregnant),
        kidney_issue=bool(profile.kidney_issue),
        liver_issue=bool(profile.liver_issue),
        age=profile.age,
    )
    now_iso = datetime.now(timezone.utc).isoformat()
    settings = settings or get_settings()
    if supabase_store.use_supabase(user_id, settings):
        # Upsert (not PATCH): the public.users row may not exist yet for a
        # freshly signed-up auth user.
        supabase_store.upsert_rows(
            "users",
            [{"id": user_id, **cleaned.model_dump()}],
            on_conflict="id",
            settings=settings,
        )
        return cleaned
    _init_profile_storage()
    with sqlite3.connect(_DB_PATH, timeout=10) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO user_health_profiles (
                user_id, allergies_json, pregnant, kidney_issue, liver_issue, age, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                json.dumps(cleaned.allergies),
                int(cleaned.pregnant),
                int(cleaned.kidney_issue),
                int(cleaned.liver_issue),
                cleaned.age,
                now_iso,
            ),
        )
        conn.commit()
    return cleaned
