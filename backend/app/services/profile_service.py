"""User-owned allergy and health-condition profile persistence (SQLite + optional Supabase)."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel, Field

from app.core.paths import get_db_path
from app.core.config import Settings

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
    """Fetch user's health profile from SQLite (or Supabase users table when configured)."""
    if settings and settings.supabase_url:
        api_key = settings.supabase_service_role_key or settings.supabase_anon_key
        if api_key:
            try:
                url = f"{settings.supabase_url.rstrip('/')}/rest/v1/users"
                headers = {"apikey": api_key, "Authorization": f"Bearer {api_key}"}
                params = {
                    "id": f"eq.{user_id}",
                    "select": "allergies,pregnant,kidney_issue,liver_issue,age",
                }
                with httpx.Client(timeout=2.5) as client:
                    resp = client.get(url, headers=headers, params=params)
                if resp.status_code == 200 and isinstance(resp.json(), list) and resp.json():
                    row = resp.json()[0]
                    return UserHealthProfile(
                        allergies=row.get("allergies") or [],
                        pregnant=bool(row.get("pregnant")),
                        kidney_issue=bool(row.get("kidney_issue")),
                        liver_issue=bool(row.get("liver_issue")),
                        age=row.get("age"),
                    )
            except Exception:
                pass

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
    """Save user's health profile to SQLite and optionally Supabase users table."""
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

    if settings and settings.supabase_url:
        api_key = settings.supabase_service_role_key or settings.supabase_anon_key
        if api_key:
            try:
                url = f"{settings.supabase_url.rstrip('/')}/rest/v1/users?id=eq.{user_id}"
                headers = {
                    "apikey": api_key,
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                }
                payload: dict[str, Any] = cleaned.model_dump()
                with httpx.Client(timeout=2.5) as client:
                    client.patch(url, headers=headers, json=payload)
            except Exception:
                pass

    return cleaned
