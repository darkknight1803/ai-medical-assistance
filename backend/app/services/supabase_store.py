"""Supabase (PostgREST) persistence for real, signed-in users.

Design contract (see migrations/003_supabase_persistence.sql):

- Active only when BOTH ``SUPABASE_URL`` and ``SUPABASE_SERVICE_ROLE_KEY``
  are set. The service-role key is backend-only: it bypasses RLS, so every
  query here MUST scope by ``user_id`` explicitly (all helpers below take a
  user_id and add the ``user_id=eq.<uuid>`` filter). RLS policies in the
  migrations still protect direct anon/authenticated access from clients.
- Only real Supabase Auth users (UUID ``user_id``) are stored in Supabase.
  Demo guests (``guest-<uuid>``) and local test users keep using SQLite, so
  demo mode works with no Supabase project at all.
- Failures raise :class:`SupabaseStoreError`. Callers must NOT silently fall
  back to ephemeral SQLite for a signed-in user and pretend the data was
  saved durably (on Render's free tier the disk is wiped on restart).
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

import httpx

from app.core.config import Settings, get_settings

logger = logging.getLogger("ai_medical.supabase_store")

_TIMEOUT = httpx.Timeout(10.0, connect=5.0)


class SupabaseStoreError(RuntimeError):
    """Supabase persistence failed; the write/read did NOT succeed."""


def is_uuid_user(user_id: str | None) -> bool:
    """True only for a bare UUID (a real Supabase Auth user id)."""
    if not user_id or not isinstance(user_id, str):
        return False
    try:
        return str(uuid.UUID(user_id)) == user_id.lower()
    except (ValueError, AttributeError):
        return False


def supabase_configured(settings: Settings | None = None) -> bool:
    settings = settings or get_settings()
    return bool(settings.supabase_url.strip() and settings.supabase_service_role_key.strip())


def use_supabase(user_id: str | None, settings: Settings | None = None) -> bool:
    """Route this user's data to Supabase (vs local SQLite demo storage)."""
    return is_uuid_user(user_id) and supabase_configured(settings)


def _auth_headers(key: str) -> dict[str, str]:
    """Headers for the backend Supabase key, whichever format was pasted.

    Legacy ``service_role`` keys are JWTs and go in both ``apikey`` and
    ``Authorization: Bearer``. New ``sb_secret_...`` keys are not JWTs:
    Supabase requires them on the ``apikey`` header only, and anything
    verifying the Authorization header as a JWT rejects them.
    """
    headers = {"apikey": key, "Content-Type": "application/json"}
    if not key.startswith("sb_"):
        headers["Authorization"] = f"Bearer {key}"
    return headers


def _client(settings: Settings) -> httpx.Client:
    key = settings.supabase_service_role_key.strip()
    return httpx.Client(
        base_url=f"{settings.supabase_url.rstrip('/')}/rest/v1",
        timeout=_TIMEOUT,
        headers=_auth_headers(key),
    )


# Test seam: unit tests monkeypatch this factory with an httpx.MockTransport
# client. Production code always builds a real client from settings.
_client_factory = _client


def _request(
    method: str,
    table: str,
    *,
    settings: Settings | None = None,
    params: dict[str, str] | None = None,
    json_body: Any = None,
    prefer: str | None = None,
) -> list[dict[str, Any]]:
    """One PostgREST call. Returns decoded rows ([] for empty/no-content)."""
    settings = settings or get_settings()
    if not supabase_configured(settings):
        raise SupabaseStoreError("Supabase persistence is not configured.")
    headers = {"Prefer": prefer} if prefer else {}
    try:
        with _client_factory(settings) as client:
            resp = client.request(
                method,
                f"/{table}",
                params=params or {},
                json=json_body,
                headers=headers,
            )
    except httpx.HTTPError as exc:
        # Never log the key or row contents; type + table is enough.
        logger.warning("Supabase %s %s network error: %s", method, table, type(exc).__name__)
        raise SupabaseStoreError(
            f"Could not reach Supabase storage ({method} {table})."
        ) from exc
    if resp.status_code >= 400:
        logger.warning(
            "Supabase %s %s failed with HTTP %s", method, table, resp.status_code
        )
        raise SupabaseStoreError(
            f"Supabase storage request failed ({method} {table}, HTTP {resp.status_code}). "
            "Check that migrations 001-003 have been run in the Supabase SQL editor."
        )
    if resp.status_code == 204 or not resp.content:
        return []
    try:
        data = resp.json()
    except ValueError as exc:
        raise SupabaseStoreError(f"Supabase returned invalid JSON ({method} {table}).") from exc
    if isinstance(data, list):
        return [row for row in data if isinstance(row, dict)]
    return [data] if isinstance(data, dict) else []


def select_rows(
    table: str,
    user_id: str,
    *,
    select: str = "*",
    filters: dict[str, str] | None = None,
    order: str | None = None,
    limit: int | None = None,
    settings: Settings | None = None,
    user_column: str = "user_id",
) -> list[dict[str, Any]]:
    """SELECT rows owned by ``user_id`` (filter always applied)."""
    params: dict[str, str] = {"select": select, user_column: f"eq.{user_id}"}
    if filters:
        params.update(filters)
    if order:
        params["order"] = order
    if limit is not None:
        params["limit"] = str(int(limit))
    return _request("GET", table, settings=settings, params=params)


def upsert_rows(
    table: str,
    rows: list[dict[str, Any]],
    *,
    on_conflict: str,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    """INSERT ... ON CONFLICT DO UPDATE; returns the stored rows."""
    if not rows:
        return []
    return _request(
        "POST",
        table,
        settings=settings,
        params={"on_conflict": on_conflict},
        json_body=rows,
        prefer="resolution=merge-duplicates,return=representation",
    )


def insert_rows(
    table: str,
    rows: list[dict[str, Any]],
    *,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    if not rows:
        return []
    return _request(
        "POST",
        table,
        settings=settings,
        json_body=rows,
        prefer="return=representation",
    )


def update_rows(
    table: str,
    user_id: str,
    values: dict[str, Any],
    *,
    filters: dict[str, str] | None = None,
    settings: Settings | None = None,
    user_column: str = "user_id",
) -> list[dict[str, Any]]:
    """UPDATE rows owned by ``user_id``; returns updated rows (for rowcount)."""
    params: dict[str, str] = {user_column: f"eq.{user_id}"}
    if filters:
        params.update(filters)
    return _request(
        "PATCH",
        table,
        settings=settings,
        params=params,
        json_body=values,
        prefer="return=representation",
    )


def delete_rows(
    table: str,
    user_id: str,
    *,
    filters: dict[str, str] | None = None,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    """DELETE rows owned by ``user_id``; returns deleted rows (for rowcount)."""
    params: dict[str, str] = {"user_id": f"eq.{user_id}"}
    if filters:
        params.update(filters)
    return _request(
        "DELETE",
        table,
        settings=settings,
        params=params,
        prefer="return=representation",
    )


def select_all_rows(
    table: str,
    *,
    select: str = "*",
    filters: dict[str, str] | None = None,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    """SELECT across users. Scheduler/maintenance use ONLY (retention sweep);
    never use to serve a user request."""
    params: dict[str, str] = {"select": select}
    if filters:
        params.update(filters)
    return _request("GET", table, settings=settings, params=params)
