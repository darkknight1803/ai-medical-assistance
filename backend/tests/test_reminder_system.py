"""Focused tests for Gemini image input and user-confirmed reminders."""

import asyncio
import json
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from app.core.config import Settings
from app.schemas.reminders import ReminderCreateRequest
from app.services import analysis_pipeline, reminder_service
from app.services.upload_validator import validate_upload_bytes
from tests.conftest import MockVisionProvider, make_synthetic_report_png


class ImageSpyProvider(MockVisionProvider):
    def __init__(self) -> None:
        super().__init__()
        self.image_inputs: list[tuple[bytes, str]] = []

    async def analyze_image(self, image_bytes, mime_type, prompt, schema):
        self.image_inputs.append((image_bytes, mime_type))
        return await super().analyze_image(image_bytes, mime_type, prompt, schema)


def test_original_image_is_passed_to_vision_provider(monkeypatch):
    image = make_synthetic_report_png()
    settings = Settings(enable_public_drug_lookup=False)
    upload = validate_upload_bytes(
        data=image,
        filename="report.png",
        declared_mime="image/png",
        settings=settings,
    )
    provider = ImageSpyProvider()
    monkeypatch.setattr(analysis_pipeline, "save_analysis_record", lambda **_: None)

    asyncio.run(
        analysis_pipeline.run_document_analysis(
            upload=upload,
            requested_document_type="Medical Report",
            target_language="en",
            user_id="test-user",
            settings=settings,
            provider=provider,
        )
    )

    assert provider.image_inputs
    assert all(image_bytes == image for image_bytes, _ in provider.image_inputs)
    assert all(mime_type == "image/png" for _, mime_type in provider.image_inputs)


def test_reminders_require_explicit_confirmation():
    with pytest.raises(ValidationError, match="Confirm the reminder details"):
        ReminderCreateRequest(
            category="appointment",
            title="Cardiology review",
            scheduled_at=datetime.now(timezone.utc) + timedelta(days=1),
            confirmed=False,
        )


def test_appointment_lead_time_must_still_be_in_the_future(monkeypatch, tmp_path):
    monkeypatch.setattr(reminder_service, "_DB_PATH", tmp_path / "reminders.sqlite3")
    reminder_service.init_reminder_storage()
    request = ReminderCreateRequest(
        category="appointment",
        title="Cardiology review",
        scheduled_at=datetime.now(timezone.utc) + timedelta(minutes=10),
        lead_minutes=15,
        confirmed=True,
    )

    with pytest.raises(ValueError, match="date and time must be in the future"):
        reminder_service.create_reminders("user-a", request)


def test_reminder_notifications_are_user_scoped_and_repeat(monkeypatch, tmp_path):
    monkeypatch.setattr(reminder_service, "_DB_PATH", tmp_path / "reminders.sqlite3")
    reminder_service.init_reminder_storage()
    start = datetime.now(timezone.utc).date() + timedelta(days=1)
    reminder = ReminderCreateRequest(
        category="medicine",
        title="Verified medication",
        details={"dosage": "500 mg"},
        times=["08:00", "20:00"],
        repeat="daily",
        start_date=start,
        end_date=start + timedelta(days=3),
        timezone="UTC",
        confirmed=True,
    )
    created = reminder_service.create_reminders("user-a", reminder)
    assert len(created) == 2

    with reminder_service._connect() as conn:
        conn.execute("UPDATE reminders SET next_at = ?", (
            (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),
        ))
        conn.commit()

    assert asyncio.run(reminder_service.process_due_reminders(Settings())) == 2
    assert reminder_service.unread_notification_count("user-a") == 2
    assert reminder_service.unread_notification_count("user-b") == 0
    assert all(item.enabled for item in reminder_service.list_reminders("user-a"))
    assert all(item.next_at and item.next_at > datetime.now(timezone.utc) for item in reminder_service.list_reminders("user-a"))


def test_analysis_notifications_do_not_store_document_summary(monkeypatch, tmp_path):
    monkeypatch.setattr(reminder_service, "_DB_PATH", tmp_path / "reminders.sqlite3")
    reminder_service.init_reminder_storage()
    with reminder_service._connect() as conn:
        conn.execute(
            """
            INSERT INTO notifications (
                id, user_id, category, title, body, created_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                "old-analysis",
                "user-a",
                "analysis",
                "Medical document analysis complete",
                "Sensitive extracted patient summary",
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        conn.commit()

    reminder_service.init_reminder_storage()
    reminder_service.create_analysis_notification("user-a", "analysis-new")
    notifications = reminder_service.list_notifications("user-a")

    assert len(notifications) == 2
    assert all(item.body == "Your document analysis is ready to review." for item in notifications)
    assert all("Sensitive extracted" not in item.body for item in notifications)


def test_push_subscription_is_encrypted_and_requires_https(monkeypatch, tmp_path):
    monkeypatch.setattr(reminder_service, "_DB_PATH", tmp_path / "reminders.sqlite3")
    reminder_service.init_reminder_storage()
    settings = Settings(push_subscription_encryption_key=Fernet.generate_key().decode())
    subscription = {
        "endpoint": "https://fcm.googleapis.com/fcm/send/subscription-secret",
        "keys": {"p256dh": "public-key", "auth": "auth-secret"},
    }

    reminder_service.save_push_subscription("user-a", subscription, settings)
    with reminder_service._connect() as conn:
        row = conn.execute("SELECT payload_encrypted FROM push_subscriptions").fetchone()
    assert row is not None
    assert b"subscription-secret" not in row["payload_encrypted"]
    assert json.loads(
        reminder_service._fernet(settings).decrypt(row["payload_encrypted"])
    ) == subscription

    subscription["endpoint"] = "http://push.example.test/subscription-secret"
    with pytest.raises(ValueError, match="not an allowed push service"):
        reminder_service.save_push_subscription("user-a", subscription, settings)
