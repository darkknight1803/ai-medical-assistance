"""Tests for at-rest payload encryption, rate limiting, retention cleanup, audit logs, and transcribe routing."""

import sqlite3
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

import app.services.reminder_service as reminder_svc
import app.services.storage_service as storage_svc
from app.core.security import AuthenticatedUser, get_current_user, limiter
from app.main import app
from app.schemas.analysis import AnalysisResultResponse, QualityMetrics


@pytest.fixture(autouse=True)
def _isolated_hardening_db(tmp_path, monkeypatch):
    test_db = tmp_path / "test_hardening.sqlite3"
    monkeypatch.setattr(storage_svc, "_DB_PATH", test_db)
    monkeypatch.setattr(reminder_svc, "_DB_PATH", test_db)
    storage_svc._init_sqlite()
    reminder_svc.init_reminder_storage()
    limiter.reset()
    yield
    limiter.reset()


def _sample_analysis(analysis_id: str) -> AnalysisResultResponse:
    return AnalysisResultResponse(
        analysis_id=analysis_id,
        filename="sample.png",
        document_type="medical_report",
        requested_document_type="Medical Report",
        provider="gemini",
        model="gemini-2.5-flash",
        language="en",
        page_count=1,
        quality_summary=QualityMetrics(
            status="good",
            blur_score=100.0,
            brightness=180.0,
            width=800,
            height=600,
        ),
        created_at=datetime.now(timezone.utc),
        summary="Sample summary",
    )


def test_encryption_round_trip_and_legacy_fallback(monkeypatch):
    key = Fernet.generate_key().decode("utf-8")
    monkeypatch.setenv("ANALYSIS_ENCRYPTION_KEY", key)

    res = _sample_analysis("ana_enc_1")
    storage_svc.save_analysis_record("user_enc", "sample.png", res)

    with sqlite3.connect(storage_svc._DB_PATH) as conn:
        raw_stored = conn.execute(
            "SELECT payload_json FROM analyses_store WHERE analysis_id = 'ana_enc_1'"
        ).fetchone()[0]
    assert raw_stored.startswith("enc::")
    assert "Sample summary" not in raw_stored

    loaded = storage_svc.get_analysis_record("ana_enc_1", "user_enc")
    assert loaded is not None
    assert loaded.summary == "Sample summary"

    # Legacy unencrypted row fallback + migration
    with sqlite3.connect(storage_svc._DB_PATH) as conn:
        conn.execute(
            """
            INSERT INTO analyses_store (
                analysis_id, user_id, filename, document_type,
                language, page_count, summary, payload_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "ana_legacy",
                "user_enc",
                "legacy.png",
                "medical_report",
                "en",
                1,
                "Legacy summary",
                res.model_copy(update={"analysis_id": "ana_legacy", "summary": "Legacy summary"}).model_dump_json(),
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        conn.commit()

    legacy_loaded = storage_svc.get_analysis_record("ana_legacy", "user_enc")
    assert legacy_loaded is not None
    assert legacy_loaded.summary == "Legacy summary"

    migrated = storage_svc.migrate_encrypt_existing_analyses()
    assert migrated == 1
    with sqlite3.connect(storage_svc._DB_PATH) as conn:
        migrated_raw = conn.execute(
            "SELECT payload_json FROM analyses_store WHERE analysis_id = 'ana_legacy'"
        ).fetchone()[0]
    assert migrated_raw.startswith("enc::")


def test_retention_cleanup_deletes_expired_analyses_and_notifications():
    now = datetime.now(timezone.utc)
    old_iso = (now - timedelta(days=10)).isoformat()
    recent_iso = (now - timedelta(days=2)).isoformat()

    storage_svc.set_retention_days("user_7d", 7)
    storage_svc.set_retention_days("user_keep", None)

    sample = _sample_analysis("ana_old").model_dump_json()
    with sqlite3.connect(storage_svc._DB_PATH) as conn:
        for ana_id, uid, ts in [
            ("ana_old_7d", "user_7d", old_iso),
            ("ana_new_7d", "user_7d", recent_iso),
            ("ana_old_keep", "user_keep", old_iso),
        ]:
            conn.execute(
                """
                INSERT INTO analyses_store (
                    analysis_id, user_id, filename, document_type,
                    language, page_count, summary, payload_json, created_at
                ) VALUES (?, ?, 'f.png', 'medical_report', 'en', 1, 's', ?, ?)
                """,
                (ana_id, uid, sample, ts),
            )
        for notif_id, uid, ts in [
            ("not_old_7d", "user_7d", old_iso),
            ("not_new_7d", "user_7d", recent_iso),
            ("not_old_keep", "user_keep", old_iso),
        ]:
            conn.execute(
                """
                INSERT INTO notifications (
                    id, user_id, category, title, body, created_at
                ) VALUES (?, ?, 'analysis', 't', 'b', ?)
                """,
                (notif_id, uid, ts),
            )
        conn.commit()

    stats = storage_svc.cleanup_expired_user_data(now=now)
    assert stats["deleted_analyses"] == 1
    assert stats["deleted_notifications"] == 1

    assert storage_svc.get_analysis_record("ana_old_7d", "user_7d") is None
    assert storage_svc.get_analysis_record("ana_new_7d", "user_7d") is not None
    assert storage_svc.get_analysis_record("ana_old_keep", "user_keep") is not None


def test_rate_limit_enforced_at_20_per_minute(monkeypatch):
    import app.api.routes_voice as rv

    async def fake_tts(text: str, language: str) -> bytes:
        return b"ID3-mock-mp3"

    monkeypatch.setattr(rv, "synthesize_speech_mp3", fake_tts)
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        user_id="rl_user",
        email="rl@example.com",
    )
    try:
        client = TestClient(app)
        statuses = []
        for _ in range(21):
            resp = client.post(
                "/api/voice/synthesize",
                json={"text": "Hello", "language": "en"},
            )
            statuses.append(resp.status_code)
        assert 200 in statuses
        assert 429 in statuses
    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_audit_logs_and_single_transcribe_route():
    paths = app.openapi()["paths"]
    assert "/api/voice/transcribe" in paths
    assert "/api/transcribe" not in paths

    storage_svc.record_audit_log("aud_user", "view_result", resource_id="ana_1", ip_address="192.168.1.50")
    entries = storage_svc.list_audit_logs("aud_user", limit=50)
    assert len(entries) == 1
    assert entries[0]["resource_id"] == "ana_1"
    assert entries[0]["ip_hash"] is not None
    assert "192.168.1.50" not in entries[0]["ip_hash"]
