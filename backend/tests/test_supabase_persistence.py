"""Supabase (PostgREST) persistence tests with a mocked HTTP transport.

No network, no real keys: an in-memory fake PostgREST implements the subset
of filters/upserts the backend uses, and every request is recorded so tests
can assert user_id scoping and the service-role auth header.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl

import httpx
import pytest
from cryptography.fernet import Fernet

from app.core.config import Settings
from app.schemas.analysis import (
    AnalysisResultResponse,
    DocumentMetadata,
    ReferenceRange,
    ValidatedTestItem,
)
from app.schemas.document import QualityMetrics
from app.schemas.reminders import ReminderCreateRequest
from app.services import (
    profile_service,
    reminder_service,
    storage_service,
    supabase_store,
    trend_service,
)

USER_A = str(uuid.uuid4())
USER_B = str(uuid.uuid4())


class FakePostgrest:
    """Minimal in-memory PostgREST: eq/is.null/not.is.null/lt filters,
    select projection, order, limit, on_conflict upsert, PATCH, DELETE."""

    def __init__(self) -> None:
        self.tables: dict[str, list[dict]] = {}
        self.requests: list[httpx.Request] = []
        self.fail_status: int | None = None

    def _matches(self, row: dict, filters: list[tuple[str, str]]) -> bool:
        for key, expr in filters:
            if key in ("select", "order", "limit", "on_conflict"):
                continue
            value = row.get(key)
            if expr.startswith("eq."):
                normalized = str(value).lower() if isinstance(value, bool) else str(value)
                if normalized != expr[3:]:
                    return False
            elif expr == "is.null":
                if value is not None:
                    return False
            elif expr == "not.is.null":
                if value is None:
                    return False
            elif expr.startswith("lt."):
                if value is None or str(value) >= expr[3:]:
                    return False
            else:  # pragma: no cover - guard against unimplemented filters
                raise AssertionError(f"unsupported filter {key}={expr}")
        return True

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.fail_status:
            return httpx.Response(self.fail_status, json={"message": "boom"})
        table = request.url.path.rsplit("/", 1)[-1]
        params = parse_qsl(request.url.query.decode())
        param_map = dict(params)
        rows = self.tables.setdefault(table, [])
        body = json.loads(request.content) if request.content else None

        if request.method == "GET":
            matched = [dict(r) for r in rows if self._matches(r, params)]
            order = param_map.get("order")
            if order:
                for spec in reversed(order.split(",")):
                    col, _, direction = spec.partition(".")
                    matched.sort(
                        key=lambda r: (r.get(col) is None, str(r.get(col))),
                        reverse=direction == "desc",
                    )
            if "limit" in param_map:
                matched = matched[: int(param_map["limit"])]
            select = param_map.get("select", "*")
            if select != "*":
                cols = select.split(",")
                matched = [{c: r.get(c) for c in cols} for r in matched]
            return httpx.Response(200, json=matched)

        if request.method == "POST":
            incoming = body if isinstance(body, list) else [body]
            conflict_cols = (param_map.get("on_conflict") or "").split(",")
            stored = []
            for item in incoming:
                item = dict(item)
                existing = None
                if conflict_cols and all(conflict_cols):
                    for row in rows:
                        if all(str(row.get(c)) == str(item.get(c)) for c in conflict_cols):
                            existing = row
                            break
                if existing is not None:
                    existing.update(item)
                    stored.append(dict(existing))
                else:
                    item.setdefault("id", str(uuid.uuid4()))
                    rows.append(item)
                    stored.append(dict(item))
            return httpx.Response(201, json=stored)

        if request.method == "PATCH":
            updated = []
            for row in rows:
                if self._matches(row, params):
                    row.update(body or {})
                    updated.append(dict(row))
            return httpx.Response(200, json=updated)

        if request.method == "DELETE":
            deleted = [dict(r) for r in rows if self._matches(r, params)]
            self.tables[table] = [r for r in rows if not self._matches(r, params)]
            return httpx.Response(200, json=deleted)

        return httpx.Response(405, json={})


@pytest.fixture()
def fake_supa(monkeypatch):
    fake = FakePostgrest()
    settings = Settings(
        supabase_url="https://example.supabase.co",
        supabase_anon_key="anon-test-key",
        supabase_service_role_key="service-role-test-key",
        push_subscription_encryption_key=Fernet.generate_key().decode(),
        vapid_public_key="vapid-pub",
        vapid_private_key="vapid-priv",
    )
    monkeypatch.setattr(supabase_store, "get_settings", lambda: settings)
    monkeypatch.setattr(
        supabase_store,
        "_client_factory",
        lambda s: httpx.Client(
            transport=httpx.MockTransport(fake.handler),
            base_url="https://example.supabase.co/rest/v1",
            headers={
                "apikey": s.supabase_service_role_key,
                "Authorization": f"Bearer {s.supabase_service_role_key}",
                "Content-Type": "application/json",
            },
        ),
    )
    fake.settings = settings
    return fake


def _sample_analysis(analysis_id: str = "anl_test123") -> AnalysisResultResponse:
    return AnalysisResultResponse(
        analysis_id=analysis_id,
        provider="gemini",
        model="gemini-test",
        document_type="medical_report",
        requested_document_type="Medical Report",
        language="en",
        page_count=2,
        metadata=DocumentMetadata(document_date="2026-12-01"),
        quality_summary=QualityMetrics(
            status="clear", blur_score=100.0, brightness=180.0, width=800, height=600
        ),
        tests=[
            ValidatedTestItem(
                name="Hemoglobin",
                value=10.4,
                unit="g/dL",
                reference_range=ReferenceRange(lower=12.0, upper=16.0, raw="12-16"),
                range_status="below_report_range",
                source_text="Hemoglobin: 10.4 g/dL",
            )
        ],
        summary="Synthetic summary.",
    )


def test_use_supabase_routing(fake_supa):
    assert supabase_store.use_supabase(USER_A, fake_supa.settings)
    assert not supabase_store.use_supabase(f"guest-{uuid.uuid4()}", fake_supa.settings)
    assert not supabase_store.use_supabase("user-a", fake_supa.settings)
    no_key = Settings(supabase_url="https://example.supabase.co")
    assert not supabase_store.use_supabase(USER_A, no_key)


def test_analysis_save_get_history_delete_scoped_by_user(fake_supa):
    storage_service.save_analysis_record(USER_A, "report.pdf", _sample_analysis())

    # documents + analyses + extracted_fields all written, user-scoped.
    assert len(fake_supa.tables["documents"]) == 1
    assert fake_supa.tables["documents"][0]["storage_path"] is None  # no bytes uploaded
    assert len(fake_supa.tables["analyses"]) == 1
    fields = fake_supa.tables["extracted_fields"]
    assert len(fields) == 1 and fields[0]["name"] == "Hemoglobin"
    assert fields[0]["value"] == "10.4" and fields[0]["report_date"] == "2026-12-01"
    assert all(
        r.headers["authorization"] == "Bearer service-role-test-key"
        for r in fake_supa.requests
    )

    loaded = storage_service.get_analysis_record("anl_test123", USER_A)
    assert loaded is not None and loaded.summary == "Synthetic summary."
    # Another user cannot read it.
    assert storage_service.get_analysis_record("anl_test123", USER_B) is None

    history = storage_service.list_user_history(USER_A)
    assert [h.analysis_id for h in history] == ["anl_test123"]
    assert history[0].filename == "report.pdf" and history[0].page_count == 2
    assert storage_service.list_user_history(USER_B) == []

    # Re-save upserts instead of duplicating; extracted fields refresh.
    storage_service.save_analysis_record(USER_A, "report.pdf", _sample_analysis())
    assert len(fake_supa.tables["analyses"]) == 1
    assert len(fake_supa.tables["extracted_fields"]) == 1

    assert storage_service.delete_analysis_record("anl_test123", USER_B) is False
    assert storage_service.delete_analysis_record("anl_test123", USER_A) is True
    assert storage_service.list_user_history(USER_A) == []


def test_guest_still_uses_sqlite_even_when_supabase_configured(fake_supa):
    guest = f"guest-{uuid.uuid4()}"
    storage_service.save_analysis_record(guest, "demo.pdf", _sample_analysis("anl_guest1"))
    assert fake_supa.requests == []  # nothing sent to Supabase
    loaded = storage_service.get_analysis_record("anl_guest1", guest)
    assert loaded is not None
    assert storage_service.delete_analysis_record("anl_guest1", guest) is True


def test_supabase_failure_raises_instead_of_silent_sqlite(fake_supa):
    fake_supa.fail_status = 500
    with pytest.raises(supabase_store.SupabaseStoreError):
        storage_service.save_analysis_record(USER_A, "report.pdf", _sample_analysis())


def test_retention_and_audit_and_cleanup(fake_supa):
    assert storage_service.get_retention_days(USER_A) is None
    storage_service.set_retention_days(USER_A, 7)
    assert storage_service.get_retention_days(USER_A) == 7
    storage_service.set_retention_days(USER_A, None)
    assert storage_service.get_retention_days(USER_A) is None

    storage_service.record_audit_log(USER_A, "view_result", resource_id="anl_1",
                                     ip_address="192.168.1.50")
    entries = storage_service.list_audit_logs(USER_A)
    assert entries[0]["action"] == "view_result"
    assert entries[0]["ip_hash"] and "192.168" not in json.dumps(entries)
    assert storage_service.list_audit_logs(USER_B) == []

    # Retention cleanup deletes only that user's old Supabase rows.
    storage_service.set_retention_days(USER_A, 7)
    old = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
    fake_supa.tables["analyses"] = [
        {"id": str(uuid.uuid4()), "user_id": USER_A, "analysis_key": "anl_old",
         "created_at": old},
        {"id": str(uuid.uuid4()), "user_id": USER_B, "analysis_key": "anl_keep",
         "created_at": old},
    ]
    stats = storage_service.cleanup_expired_user_data()
    assert stats["deleted_analyses"] >= 1
    remaining = [r["analysis_key"] for r in fake_supa.tables["analyses"]]
    assert remaining == ["anl_keep"]


def test_reminders_notifications_push_lifecycle(fake_supa):
    future = datetime.now(timezone.utc) + timedelta(days=2)
    created = reminder_service.create_reminders(
        USER_A,
        ReminderCreateRequest(
            category="appointment",
            title="Doctor visit",
            scheduled_at=future,
            repeat="once",
            timezone="Asia/Kolkata",
            confirmed=True,
        ),
    )
    assert len(created) == 1 and created[0].enabled
    assert [r.id for r in reminder_service.list_reminders(USER_A)] == [created[0].id]
    assert reminder_service.list_reminders(USER_B) == []

    assert reminder_service.set_reminder_enabled(USER_B, created[0].id, False) is False
    assert reminder_service.set_reminder_enabled(USER_A, created[0].id, False) is True
    assert reminder_service.list_reminders(USER_A)[0].enabled is False

    reminder_service.create_analysis_notification(USER_A, "anl_test123")
    notes = reminder_service.list_notifications(USER_A)
    assert len(notes) == 1 and notes[0].category == "analysis"
    assert reminder_service.unread_notification_count(USER_A) == 1
    assert reminder_service.mark_notification_read(USER_A) == 1
    assert reminder_service.unread_notification_count(USER_A) == 0
    assert reminder_service.delete_notification(USER_A, notes[0].id) is True

    sub = {
        "endpoint": "https://fcm.googleapis.com/fcm/send/abc123",
        "keys": {"p256dh": "p256dh-test", "auth": "auth-test"},
    }
    reminder_service.save_push_subscription(USER_A, sub, fake_supa.settings)
    reminder_service.save_push_subscription(USER_A, sub, fake_supa.settings)  # upsert
    assert len(fake_supa.tables["push_subscriptions"]) == 1
    stored = fake_supa.tables["push_subscriptions"][0]["payload_encrypted"]
    assert "fcm.googleapis.com" not in stored  # encrypted at rest
    assert reminder_service.remove_push_subscriptions(USER_A) == 1

    assert reminder_service.delete_reminder(USER_A, created[0].id) is True
    assert reminder_service.list_reminders(USER_A) == []


def test_process_due_reminders_supabase(fake_supa):
    import asyncio

    past = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    fake_supa.tables["reminders"] = [
        {
            "id": "rem_due1", "user_id": USER_A, "category": "appointment",
            "title": "Checkup", "details": {}, "analysis_id": None,
            "schedule": {}, "next_at": past, "repeat": "once",
            "timezone": "UTC", "enabled": True,
            "created_at": past,
        }
    ]
    count = asyncio.run(reminder_service.process_due_reminders(fake_supa.settings))
    assert count == 1
    assert fake_supa.tables["reminders"][0]["enabled"] is False
    assert fake_supa.tables["reminders"][0]["next_at"] is None
    notes = reminder_service.list_notifications(USER_A)
    assert len(notes) == 1 and notes[0].title == "Checkup"


def test_profile_upsert_and_trend_points(fake_supa):
    profile = profile_service.UserHealthProfile(allergies=["Penicillin"], age=30)
    saved = profile_service.save_user_profile(USER_A, profile, settings=fake_supa.settings)
    assert saved.allergies == ["Penicillin"]
    assert len(fake_supa.tables["users"]) == 1
    loaded = profile_service.get_user_profile(USER_A, settings=fake_supa.settings)
    assert loaded.allergies == ["Penicillin"] and loaded.age == 30
    assert profile_service.get_user_profile(USER_B, settings=fake_supa.settings).allergies == []

    storage_service.save_analysis_record(USER_A, "a.pdf", _sample_analysis("anl_t1"))
    storage_service.save_analysis_record(USER_A, "b.pdf", _sample_analysis("anl_t2"))
    points = trend_service.get_trend(USER_A, "Hemoglobin", settings=fake_supa.settings)
    assert len(points) == 2
    assert all(p["value"] == 10.4 and p["date"] == "2026-12-01" for p in points)


def test_auth_headers_support_new_and_legacy_keys():
    # New sb_secret_ keys are not JWTs: apikey header only.
    new = supabase_store._auth_headers("sb_secret_test")
    assert new["apikey"] == "sb_secret_test"
    assert "Authorization" not in new
    # Legacy service_role JWTs go in both headers.
    legacy = supabase_store._auth_headers("eyJhbGciOiJIUzI1NiJ9.test.sig")
    assert legacy["apikey"] == "eyJhbGciOiJIUzI1NiJ9.test.sig"
    assert legacy["Authorization"] == "Bearer eyJhbGciOiJIUzI1NiJ9.test.sig"
