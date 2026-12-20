"""Reminder persistence, scheduling, in-app notifications, and Web Push.

Signed-in users (Supabase Auth UUID + SUPABASE_URL/SERVICE_ROLE_KEY set) are
stored in Supabase (migration 003) so reminders survive Render restarts;
demo guests keep the local SQLite store. See supabase_store for the contract.
"""

import asyncio
import base64
import hashlib
import json
import logging
import sqlite3
import uuid
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from cryptography.fernet import Fernet
from pywebpush import WebPushException, webpush

from app.core.paths import get_db_path
from app.core.config import Settings, get_settings
from app.schemas.reminders import (
    NotificationResponse,
    ReminderCreateRequest,
    ReminderResponse,
)
from app.services import supabase_store
from app.services.schedule_parser import parse_schedule

logger = logging.getLogger("ai_medical.reminders")
_DB_PATH = get_db_path()


# Web Push endpoints are server-fetched at delivery time, so an arbitrary
# client-supplied endpoint is an SSRF primitive. Only known push-service
# hosts are accepted (https, no credentials, no non-standard port).
_PUSH_EXACT_HOSTS = {"fcm.googleapis.com", "web.push.apple.com"}
_PUSH_HOST_SUFFIXES = (
    ".push.services.mozilla.com",  # Mozilla autopush
    ".notify.windows.com",  # Microsoft WNS
    ".wns.windows.com",  # Microsoft WNS (alternate)
)


def is_allowed_push_endpoint(endpoint: object) -> bool:
    """True only for https URLs on known Web Push service hosts."""
    if not isinstance(endpoint, str) or len(endpoint) > 2048:
        return False
    try:
        parsed = urlparse(endpoint)
        port = parsed.port
    except ValueError:
        return False
    if parsed.scheme != "https" or not parsed.hostname:
        return False
    if parsed.username or parsed.password:
        return False
    if port is not None and port != 443:
        return False
    host = parsed.hostname.lower().rstrip(".")
    if host in _PUSH_EXACT_HOSTS:
        return True
    # Suffix match requires a real subdomain label, so
    # "evilpush.services.mozilla.com" and the bare suffix host do not pass
    # unless they are genuine subdomains of the push service domain.
    return any(
        host.endswith(suffix) and len(host) > len(suffix)
        for suffix in _PUSH_HOST_SUFFIXES
    )


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(_DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_reminder_storage() -> None:
    with _connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS reminders (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                category TEXT NOT NULL,
                title TEXT NOT NULL,
                details_json TEXT NOT NULL,
                analysis_id TEXT,
                schedule_json TEXT NOT NULL,
                next_at TEXT,
                repeat TEXT NOT NULL,
                timezone TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_reminders_due
                ON reminders(enabled, next_at);
            CREATE INDEX IF NOT EXISTS idx_reminders_user
                ON reminders(user_id, created_at);
            CREATE TABLE IF NOT EXISTS notifications (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                category TEXT NOT NULL,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                reminder_id TEXT,
                analysis_id TEXT,
                created_at TEXT NOT NULL,
                read_at TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_notifications_user
                ON notifications(user_id, created_at);
            CREATE TABLE IF NOT EXISTS push_subscriptions (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                endpoint_hash TEXT NOT NULL,
                payload_encrypted BLOB NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(user_id, endpoint_hash)
            );
            """
        )
        conn.execute(
            """
            UPDATE notifications
            SET title = 'Medical document analysis complete',
                body = 'Your document analysis is ready to review.'
            WHERE category = 'analysis'
            """
        )


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _reminder_response(row: sqlite3.Row) -> ReminderResponse:
    return ReminderResponse(
        id=row["id"],
        category=row["category"],
        title=row["title"],
        details=json.loads(row["details_json"]),
        analysis_id=row["analysis_id"],
        next_at=_parse_datetime(row["next_at"]),
        repeat=row["repeat"],
        timezone=row["timezone"],
        enabled=bool(row["enabled"]),
        created_at=_parse_datetime(row["created_at"]),
    )


def _notification_response(row: sqlite3.Row) -> NotificationResponse:
    return NotificationResponse(
        id=row["id"],
        category=row["category"],
        title=row["title"],
        body=row["body"],
        reminder_id=row["reminder_id"],
        analysis_id=row["analysis_id"],
        created_at=_parse_datetime(row["created_at"]),
        read_at=_parse_datetime(row["read_at"]),
    )


def _reminder_response_dict(row: dict[str, Any]) -> ReminderResponse:
    """ReminderResponse from a Supabase row (details/schedule are jsonb)."""
    return ReminderResponse(
        id=row["id"],
        category=row["category"],
        title=row["title"],
        details=row.get("details") or {},
        analysis_id=row.get("analysis_id"),
        next_at=_parse_datetime(row.get("next_at")),
        repeat=row["repeat"],
        timezone=row["timezone"],
        enabled=bool(row["enabled"]),
        created_at=_parse_datetime(row["created_at"]),
    )


def _notification_response_dict(row: dict[str, Any]) -> NotificationResponse:
    return NotificationResponse(
        id=row["id"],
        category=row["category"],
        title=row["title"],
        body=row["body"],
        reminder_id=row.get("reminder_id"),
        analysis_id=row.get("analysis_id"),
        created_at=_parse_datetime(row["created_at"]),
        read_at=_parse_datetime(row.get("read_at")),
    )


def _next_repeat_at(
    repeat: str,
    timezone_name: str,
    start_date: str,
    end_date: str,
    schedule_time: str,
    selected_days: list[int],
    after: datetime | None = None,
) -> datetime | None:
    zone = ZoneInfo(timezone_name)
    now_local = (after or datetime.now(timezone.utc)).astimezone(zone)
    first_day = max(date.fromisoformat(start_date), now_local.date())
    last_day = date.fromisoformat(end_date)
    if first_day > last_day:
        return None
    local_time = time.fromisoformat(schedule_time)

    for offset in range(0, min((last_day - first_day).days + 1, 370)):
        candidate_day = first_day + timedelta(days=offset)
        if repeat == "weekly" or repeat == "custom":
            if candidate_day.weekday() not in selected_days:
                continue
        candidate = datetime.combine(candidate_day, local_time, tzinfo=zone)
        if candidate > now_local:
            return candidate.astimezone(timezone.utc)
    return None


def _build_schedule(request: ReminderCreateRequest, schedule_time: str | None = None) -> dict[str, Any]:
    return {
        "scheduled_at": request.scheduled_at.isoformat() if request.scheduled_at else None,
        "schedule_time": schedule_time,
        "start_date": request.start_date.isoformat() if request.start_date else None,
        "end_date": request.end_date.isoformat() if request.end_date else None,
        "selected_days": request.selected_days,
        "lead_minutes": request.lead_minutes,
    }


def _calculate_next_at(
    request: ReminderCreateRequest,
    schedule: dict[str, Any],
) -> datetime | None:
    if request.repeat == "once":
        scheduled_at = _parse_datetime(schedule["scheduled_at"])
        next_at = (
            scheduled_at - timedelta(minutes=request.lead_minutes)
            if scheduled_at
            else None
        )
        if next_at and next_at <= datetime.now(timezone.utc):
            raise ValueError("The reminder date and time must be in the future.")
        return next_at
    return _next_repeat_at(
        request.repeat,
        request.timezone,
        schedule["start_date"],
        schedule["end_date"],
        schedule["schedule_time"],
        schedule["selected_days"],
    )


def create_reminders(user_id: str, request: ReminderCreateRequest) -> list[ReminderResponse]:
    schedules = (
        [_build_schedule(request, scheduled_time) for scheduled_time in request.times]
        if request.category == "medicine"
        else [_build_schedule(request)]
    )
    now = datetime.now(timezone.utc).isoformat()
    entries: list[dict[str, Any]] = []
    for schedule in schedules:
        next_at = _calculate_next_at(request, schedule)
        if next_at is None:
            raise ValueError("No future reminder time falls within the selected date range.")
        entries.append(
            {
                "id": f"rem_{uuid.uuid4().hex[:16]}",
                "user_id": user_id,
                "category": request.category,
                "title": request.title.strip(),
                "details": request.details,
                "analysis_id": request.analysis_id,
                "schedule": schedule,
                "next_at": next_at.isoformat(),
                "repeat": request.repeat,
                "timezone": request.timezone,
                "enabled": True,
                "created_at": now,
            }
        )
    if supabase_store.use_supabase(user_id):
        rows = supabase_store.insert_rows("reminders", entries)
        return sorted(
            (_reminder_response_dict(r) for r in rows),
            key=lambda r: r.next_at or datetime.max.replace(tzinfo=timezone.utc),
        )
    with _connect() as conn:
        for e in entries:
            conn.execute(
                """
                INSERT INTO reminders (
                    id, user_id, category, title, details_json, analysis_id,
                    schedule_json, next_at, repeat, timezone, enabled, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    e["id"], user_id, e["category"], e["title"],
                    json.dumps(e["details"], ensure_ascii=False), e["analysis_id"],
                    json.dumps(e["schedule"]), e["next_at"], e["repeat"],
                    e["timezone"], now,
                ),
            )
        conn.commit()
        placeholders = ",".join("?" for _ in entries)
        rows = conn.execute(
            f"SELECT * FROM reminders WHERE id IN ({placeholders}) ORDER BY next_at",
            [e["id"] for e in entries],
        ).fetchall()
    return [_reminder_response(row) for row in rows]


def list_reminders(user_id: str) -> list[ReminderResponse]:
    if supabase_store.use_supabase(user_id):
        rows = supabase_store.select_rows(
            "reminders", user_id, order="enabled.desc,next_at.asc"
        )
        return [_reminder_response_dict(r) for r in rows]
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM reminders WHERE user_id = ? ORDER BY enabled DESC, next_at",
            (user_id,),
        ).fetchall()
    return [_reminder_response(row) for row in rows]


def create_reminders_from_schedule(
    user_id: str,
    analysis_id: str | None,
    medicine: Any,
    timezone_name: str = "UTC",
    override_times: list[str] | None = None,
    override_duration_days: int | None = None,
) -> list[ReminderResponse]:
    """Create repeating medicine reminders from a medicine's parsed dosage schedule."""
    if hasattr(medicine, "model_dump"):
        med = medicine.model_dump()
    elif isinstance(medicine, dict):
        med = dict(medicine)
    else:
        raise ValueError("Invalid medicine payload.")

    title = (med.get("name") or med.get("source_text") or "Medicine").strip()
    schedule = med.get("schedule")
    if not isinstance(schedule, dict) or not schedule:
        parts = [
            p
            for p in (
                med.get("frequency"),
                med.get("duration"),
                med.get("food_instruction"),
                med.get("instructions"),
                med.get("source_text"),
            )
            if p
        ]
        schedule = parse_schedule(" ".join(str(p) for p in parts))

    times = list(override_times) if override_times is not None else list(schedule.get("times") or [])
    times = [t.strip() for t in times if isinstance(t, str) and t.strip()]
    if not times:
        return []

    ZoneInfo(timezone_name)  # validate timezone
    zone = ZoneInfo(timezone_name)
    today_local = datetime.now(timezone.utc).astimezone(zone).date()

    raw_duration = override_duration_days if override_duration_days is not None else schedule.get("duration_days")
    duration_days = int(raw_duration) if raw_duration and int(raw_duration) > 0 else 7
    start_date = today_local.isoformat()
    end_date_obj = today_local + timedelta(days=max(duration_days - 1, 0))
    end_date = end_date_obj.isoformat()
    repeat = "daily"

    details = {
        "dosage": med.get("dosage") or "",
        "frequency": med.get("frequency") or "",
        "duration": med.get("duration") or "",
        "food_instruction": med.get("food_instruction") or schedule.get("with_food") or "",
        "source_text": med.get("source_text") or "",
        "parsed_schedule": schedule,
        "notification_body": " · ".join(
            p
            for p in (
                med.get("dosage") or "",
                med.get("food_instruction") or schedule.get("with_food") or "",
            )
            if p
        ),
    }

    now = datetime.now(timezone.utc).isoformat()
    entries: list[dict[str, Any]] = []
    if True:
        for schedule_time in times:
            next_at = _next_repeat_at(
                repeat,
                timezone_name,
                start_date,
                end_date,
                schedule_time,
                [],
            )
            effective_end_date = end_date
            if next_at is None:
                # If all today's slots already passed for a 1-day course, schedule tomorrow.
                effective_end_date = (end_date_obj + timedelta(days=1)).isoformat()
                next_at = _next_repeat_at(
                    repeat,
                    timezone_name,
                    start_date,
                    effective_end_date,
                    schedule_time,
                    [],
                )
            if next_at is None:
                continue

            schedule_payload = {
                "scheduled_at": None,
                "schedule_time": schedule_time,
                "start_date": start_date,
                "end_date": effective_end_date,
                "selected_days": [],
                "lead_minutes": 0,
                "parsed_schedule": schedule,
            }
            entries.append(
                {
                    "id": f"rem_{uuid.uuid4().hex[:16]}",
                    "user_id": user_id,
                    "category": "medicine",
                    "title": title,
                    "details": details,
                    "analysis_id": analysis_id,
                    "schedule": schedule_payload,
                    "next_at": next_at.isoformat(),
                    "repeat": repeat,
                    "timezone": timezone_name,
                    "enabled": True,
                    "created_at": now,
                }
            )
    if not entries:
        return []
    if supabase_store.use_supabase(user_id):
        rows = supabase_store.insert_rows("reminders", entries)
        return sorted(
            (_reminder_response_dict(r) for r in rows),
            key=lambda r: r.next_at or datetime.max.replace(tzinfo=timezone.utc),
        )
    with _connect() as conn:
        for e in entries:
            conn.execute(
                """
                INSERT INTO reminders (
                    id, user_id, category, title, details_json, analysis_id,
                    schedule_json, next_at, repeat, timezone, enabled, created_at
                ) VALUES (?, ?, 'medicine', ?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    e["id"], user_id, title,
                    json.dumps(details, ensure_ascii=False), analysis_id,
                    json.dumps(e["schedule"]), e["next_at"], repeat,
                    timezone_name, now,
                ),
            )
        conn.commit()
        placeholders = ",".join("?" for _ in entries)
        rows = conn.execute(
            f"SELECT * FROM reminders WHERE id IN ({placeholders}) ORDER BY next_at",
            [e["id"] for e in entries],
        ).fetchall()
    return [_reminder_response(row) for row in rows]


def set_reminder_enabled(user_id: str, reminder_id: str, enabled: bool) -> bool:
    if supabase_store.use_supabase(user_id):
        rows = supabase_store.select_rows(
            "reminders", user_id, select="next_at",
            filters={"id": f"eq.{reminder_id}"}, limit=1,
        )
        if not rows:
            return False
        if enabled and rows[0].get("next_at") is None:
            raise ValueError("A completed reminder cannot be re-enabled.")
        updated = supabase_store.update_rows(
            "reminders", user_id, {"enabled": enabled},
            filters={"id": f"eq.{reminder_id}"},
        )
        return len(updated) == 1
    with _connect() as conn:
        row = conn.execute(
            "SELECT next_at FROM reminders WHERE id = ? AND user_id = ?",
            (reminder_id, user_id),
        ).fetchone()
        if row is None:
            return False
        if enabled and row["next_at"] is None:
            raise ValueError("A completed reminder cannot be re-enabled.")
        cursor = conn.execute(
            "UPDATE reminders SET enabled = ? WHERE id = ? AND user_id = ?",
            (int(enabled), reminder_id, user_id),
        )
        conn.commit()
    return cursor.rowcount == 1


def delete_reminder(user_id: str, reminder_id: str) -> bool:
    if supabase_store.use_supabase(user_id):
        return len(
            supabase_store.delete_rows(
                "reminders", user_id, filters={"id": f"eq.{reminder_id}"}
            )
        ) == 1
    with _connect() as conn:
        cursor = conn.execute(
            "DELETE FROM reminders WHERE id = ? AND user_id = ?",
            (reminder_id, user_id),
        )
        conn.commit()
    return cursor.rowcount == 1


def _insert_notification(
    conn: sqlite3.Connection,
    user_id: str,
    category: str,
    title: str,
    body: str,
    reminder_id: str | None = None,
    analysis_id: str | None = None,
    notification_id: str | None = None,
) -> str:
    notification_id = notification_id or f"ntf_{uuid.uuid4().hex[:16]}"
    conn.execute(
        """
        INSERT INTO notifications (
            id, user_id, category, title, body, reminder_id, analysis_id, created_at, read_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL)
        """,
        (
            notification_id,
            user_id,
            category,
            title[:180],
            body[:1000],
            reminder_id,
            analysis_id,
            datetime.now(timezone.utc).isoformat(),
        ),
    )
    return notification_id


def _create_notification(
    user_id: str,
    category: str,
    title: str,
    body: str,
    reminder_id: str | None = None,
    analysis_id: str | None = None,
) -> dict[str, Any]:
    """Insert a notification in Supabase (signed-in) or SQLite (guest)."""
    entry = {
        "id": f"ntf_{uuid.uuid4().hex[:16]}",
        "user_id": user_id,
        "category": category,
        "title": title[:180],
        "body": body[:1000],
        "reminder_id": reminder_id,
        "analysis_id": analysis_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "read_at": None,
    }
    if supabase_store.use_supabase(user_id):
        rows = supabase_store.insert_rows("notifications", [entry])
        return rows[0] if rows else entry
    with _connect() as conn:
        _insert_notification(
            conn, user_id, category, title, body,
            reminder_id=reminder_id, analysis_id=analysis_id,
            notification_id=entry["id"],
        )
        conn.commit()
    return entry


def create_analysis_notification(user_id: str, analysis_id: str) -> None:
    _create_notification(
        user_id,
        "analysis",
        "Medical document analysis complete",
        "Your document analysis is ready to review.",
        analysis_id=analysis_id,
    )


def list_notifications(
    user_id: str,
    category: str | None = None,
    limit: int = 100,
) -> list[NotificationResponse]:
    if supabase_store.use_supabase(user_id):
        rows = supabase_store.select_rows(
            "notifications", user_id,
            filters={"category": f"eq.{category}"} if category else None,
            order="created_at.desc", limit=limit,
        )
        return [_notification_response_dict(r) for r in rows]
    with _connect() as conn:
        if category:
            rows = conn.execute(
                """
                SELECT * FROM notifications
                WHERE user_id = ? AND category = ?
                ORDER BY created_at DESC LIMIT ?
                """,
                (user_id, category, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM notifications WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                (user_id, limit),
            ).fetchall()
    return [_notification_response(row) for row in rows]


def unread_notification_count(user_id: str) -> int:
    if supabase_store.use_supabase(user_id):
        rows = supabase_store.select_rows(
            "notifications", user_id, select="id",
            filters={"read_at": "is.null"},
        )
        return len(rows)
    with _connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) FROM notifications WHERE user_id = ? AND read_at IS NULL",
            (user_id,),
        ).fetchone()
    return int(row[0])


def mark_notification_read(user_id: str, notification_id: str | None = None) -> int:
    now = datetime.now(timezone.utc).isoformat()
    if supabase_store.use_supabase(user_id):
        filters = {"read_at": "is.null"}
        if notification_id:
            filters["id"] = f"eq.{notification_id}"
        return len(
            supabase_store.update_rows(
                "notifications", user_id, {"read_at": now}, filters=filters
            )
        )
    with _connect() as conn:
        if notification_id:
            cursor = conn.execute(
                "UPDATE notifications SET read_at = ? WHERE id = ? AND user_id = ? AND read_at IS NULL",
                (now, notification_id, user_id),
            )
        else:
            cursor = conn.execute(
                "UPDATE notifications SET read_at = ? WHERE user_id = ? AND read_at IS NULL",
                (now, user_id),
            )
        conn.commit()
    return cursor.rowcount


def delete_notification(user_id: str, notification_id: str) -> bool:
    if supabase_store.use_supabase(user_id):
        return len(
            supabase_store.delete_rows(
                "notifications", user_id, filters={"id": f"eq.{notification_id}"}
            )
        ) == 1
    with _connect() as conn:
        cursor = conn.execute(
            "DELETE FROM notifications WHERE id = ? AND user_id = ?",
            (notification_id, user_id),
        )
        conn.commit()
    return cursor.rowcount == 1


def _fernet(settings: Settings) -> Fernet:
    if not settings.push_subscription_encryption_key:
        raise ValueError("PUSH_SUBSCRIPTION_ENCRYPTION_KEY is not configured.")
    return Fernet(settings.push_subscription_encryption_key.encode("ascii"))


def save_push_subscription(
    user_id: str,
    subscription: dict[str, Any],
    settings: Settings,
) -> None:
    endpoint = subscription.get("endpoint")
    keys = subscription.get("keys")
    if not is_allowed_push_endpoint(endpoint):
        raise ValueError(
            "Web Push endpoint host is not an allowed push service "
            "(FCM, Mozilla autopush, Apple Web Push, or Microsoft WNS)."
        )
    if not isinstance(keys, dict) or not keys.get("p256dh") or not keys.get("auth"):
        raise ValueError("The browser subscription is missing encryption keys.")
    cipher = _fernet(settings)
    encrypted = cipher.encrypt(json.dumps(subscription).encode("utf-8"))
    endpoint_hash = hashlib.sha256(endpoint.encode("utf-8")).hexdigest()
    if supabase_store.use_supabase(user_id, settings):
        supabase_store.upsert_rows(
            "push_subscriptions",
            [
                {
                    "id": f"push_{uuid.uuid4().hex[:16]}",
                    "user_id": user_id,
                    "endpoint_hash": endpoint_hash,
                    # Fernet token bytes as base64 text (jsonb/text-safe).
                    "payload_encrypted": base64.b64encode(encrypted).decode("ascii"),
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }
            ],
            on_conflict="user_id,endpoint_hash",
            settings=settings,
        )
        return
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO push_subscriptions (id, user_id, endpoint_hash, payload_encrypted, created_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(user_id, endpoint_hash) DO UPDATE SET
                payload_encrypted = excluded.payload_encrypted,
                created_at = excluded.created_at
            """,
            (
                f"push_{uuid.uuid4().hex[:16]}",
                user_id,
                endpoint_hash,
                encrypted,
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        conn.commit()


def remove_push_subscriptions(user_id: str) -> int:
    if supabase_store.use_supabase(user_id):
        return len(supabase_store.delete_rows("push_subscriptions", user_id))
    with _connect() as conn:
        cursor = conn.execute("DELETE FROM push_subscriptions WHERE user_id = ?", (user_id,))
        conn.commit()
    return cursor.rowcount


async def _send_push_to_user(
    user_id: str,
    notification: NotificationResponse,
    settings: Settings,
) -> None:
    if not (
        settings.vapid_public_key
        and settings.vapid_private_key
        and settings.push_subscription_encryption_key
    ):
        return
    use_supa = supabase_store.use_supabase(user_id, settings)
    if use_supa:
        raw_rows = supabase_store.select_rows(
            "push_subscriptions", user_id,
            select="id,payload_encrypted", settings=settings,
        )
        rows = [
            {
                "id": r["id"],
                "payload_encrypted": base64.b64decode(r["payload_encrypted"]),
            }
            for r in raw_rows
        ]
    else:
        with _connect() as conn:
            rows = [
                dict(r)
                for r in conn.execute(
                    "SELECT id, payload_encrypted FROM push_subscriptions WHERE user_id = ?",
                    (user_id,),
                ).fetchall()
            ]

    def _drop_subscription(sub_id: str) -> None:
        if use_supa:
            supabase_store.delete_rows(
                "push_subscriptions", user_id,
                filters={"id": f"eq.{sub_id}"}, settings=settings,
            )
        else:
            with _connect() as conn:
                conn.execute("DELETE FROM push_subscriptions WHERE id = ?", (sub_id,))
                conn.commit()
    cipher = _fernet(settings)
    payload = json.dumps(
        {
            "title": notification.title,
            "body": notification.body,
            "url": "/?view=reminders",
        }
    )
    for row in rows:
        try:
            subscription = json.loads(cipher.decrypt(row["payload_encrypted"]).decode("utf-8"))
        except Exception as exc:
            logger.error("Could not decrypt stored push subscription (%s).", type(exc).__name__)
            continue

        if not is_allowed_push_endpoint(subscription.get("endpoint")):
            logger.warning("Dropping push subscription with disallowed endpoint host.")
            _drop_subscription(row["id"])
            continue

        def send_one() -> None:
            webpush(
                subscription_info=subscription,
                data=payload,
                vapid_private_key=settings.vapid_private_key,
                vapid_claims={"sub": settings.vapid_subject},
            )

        try:
            await asyncio.to_thread(send_one)
        except WebPushException as exc:
            response = getattr(exc, "response", None)
            status_code = getattr(response, "status_code", None)
            if status_code in (404, 410):
                _drop_subscription(row["id"])
            else:
                logger.warning("Web Push delivery failed with status %s.", status_code)
        except Exception as exc:
            logger.error("Web Push delivery failed (%s).", type(exc).__name__)


async def process_due_reminders(settings: Settings) -> int:
    now = datetime.now(timezone.utc)
    notifications: list[tuple[str, NotificationResponse]] = []
    if supabase_store.supabase_configured(settings):
        due = supabase_store.select_all_rows(
            "reminders",
            filters={"enabled": "eq.true", "next_at": "not.is.null"},
            settings=settings,
        )
        for row in due:
            due_at = _parse_datetime(row.get("next_at"))
            if not due_at or due_at > now:
                continue
            details = row.get("details") or {}
            entry = _create_notification(
                row["user_id"],
                row["category"],
                row["title"],
                str(details.get("notification_body") or details.get("dosage") or "Reminder due now."),
                reminder_id=row["id"],
                analysis_id=row.get("analysis_id"),
            )
            schedule = row.get("schedule") or {}
            if row["repeat"] == "once":
                next_at, enabled = None, False
            else:
                next_at = _next_repeat_at(
                    row["repeat"], row["timezone"],
                    schedule["start_date"], schedule["end_date"],
                    schedule["schedule_time"], schedule["selected_days"],
                    after=now,
                )
                enabled = next_at is not None
            supabase_store.update_rows(
                "reminders", row["user_id"],
                {
                    "next_at": next_at.isoformat() if next_at else None,
                    "enabled": enabled,
                },
                filters={"id": f"eq.{row['id']}"},
                settings=settings,
            )
            notifications.append(
                (row["user_id"], _notification_response_dict(entry))
            )
    with _connect() as conn:
        due_rows = conn.execute(
            "SELECT * FROM reminders WHERE enabled = 1 AND next_at IS NOT NULL"
        ).fetchall()
        for row in due_rows:
            due_at = _parse_datetime(row["next_at"])
            if not due_at or due_at > now:
                continue
            details = json.loads(row["details_json"])
            notification_id = _insert_notification(
                conn,
                row["user_id"],
                row["category"],
                row["title"],
                str(details.get("notification_body") or details.get("dosage") or "Reminder due now."),
                reminder_id=row["id"],
                analysis_id=row["analysis_id"],
            )
            schedule = json.loads(row["schedule_json"])
            if row["repeat"] == "once":
                next_at = None
                enabled = 0
            else:
                next_at = _next_repeat_at(
                    row["repeat"],
                    row["timezone"],
                    schedule["start_date"],
                    schedule["end_date"],
                    schedule["schedule_time"],
                    schedule["selected_days"],
                    after=now,
                )
                enabled = int(next_at is not None)
            conn.execute(
                "UPDATE reminders SET next_at = ?, enabled = ? WHERE id = ?",
                (next_at.isoformat() if next_at else None, enabled, row["id"]),
            )
            notification_row = conn.execute(
                "SELECT * FROM notifications WHERE id = ?", (notification_id,)
            ).fetchone()
            notifications.append((row["user_id"], _notification_response(notification_row)))
        conn.commit()
    for user_id, notification in notifications:
        await _send_push_to_user(user_id, notification, settings)
    return len(notifications)


async def reminder_scheduler(settings: Settings) -> None:
    """Run the in-process reminder scheduler (Supabase + SQLite guests); retry on error."""
    init_reminder_storage()
    while True:
        try:
            await process_due_reminders(settings)
        except Exception:
            logger.exception("Reminder scheduler tick failed.")
        await asyncio.sleep(30)


init_reminder_storage()
