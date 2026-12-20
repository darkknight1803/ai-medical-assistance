"""Tests for prescription dosage schedule parser and reminder creation from analysis."""

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.core.security import AuthenticatedUser, get_current_user
from app.main import app
from app.schemas.analysis import AnalysisResultResponse, QualityMetrics, ValidatedMedicineItem
from app.services.reminder_service import create_reminders_from_schedule, init_reminder_storage
from app.services.schedule_parser import parse_schedule
from app.services.storage_service import save_analysis_record


@pytest.mark.parametrize(
    ("text", "expected_times", "expected_freq", "expected_food", "expected_days", "expected_as_needed", "expected_bedtime"),
    [
        ("od", ["08:00"], 1, None, None, False, False),
        ("qd", ["08:00"], 1, None, None, False, False),
        ("bd", ["08:00", "20:00"], 2, None, None, False, False),
        ("bid", ["08:00", "20:00"], 2, None, None, False, False),
        ("tds", ["08:00", "14:00", "20:00"], 3, None, None, False, False),
        ("tid", ["08:00", "14:00", "20:00"], 3, None, None, False, False),
        ("qid", ["06:00", "12:00", "18:00", "22:00"], 4, None, None, False, False),
        ("hs", ["22:00"], 1, None, None, False, True),
        ("qhs", ["22:00"], 1, None, None, False, True),
        ("sos", [], 0, None, None, True, False),
        ("prn", [], 0, None, None, True, False),
        ("stat", ["08:00"], 1, None, None, False, False),
        ("od ac", ["07:30"], 1, "before", None, False, False),
        ("bd pc", ["08:30", "20:30"], 2, "after", None, False, False),
        ("od bf", ["07:30"], 1, "before", None, False, False),
        ("tds af", ["08:30", "14:30", "20:30"], 3, "after", None, False, False),
        ("bd with food", ["08:00", "20:00"], 2, "with", None, False, False),
        ("1-0-0", ["08:00"], 1, None, None, False, False),
        ("0-1-0", ["14:00"], 1, None, None, False, False),
        ("0-0-1", ["20:00"], 1, None, None, False, False),
        ("1-1-0", ["08:00", "14:00"], 2, None, None, False, False),
        ("0-1-1", ["14:00", "20:00"], 2, None, None, False, False),
        ("1-0-1", ["08:00", "20:00"], 2, None, None, False, False),
        ("1-1-1", ["08:00", "14:00", "20:00"], 3, None, None, False, False),
        ("2-2", ["08:00", "20:00"], 2, None, None, False, False),
        ("1-0-1 x 5 days", ["08:00", "20:00"], 2, None, 5, False, False),
        ("bd for 1 week", ["08:00", "20:00"], 2, None, 7, False, False),
        ("tds 5 din", ["08:00", "14:00", "20:00"], 3, None, 5, False, False),
        ("1-1-1 pc 7d", ["08:30", "14:30", "20:30"], 3, "after", 7, False, False),
        ("0-0-1 hs x 2 weeks", ["22:00"], 1, None, 14, False, True),
        ("bd sos", ["08:00", "20:00"], 2, None, None, True, False),
    ],
)
def test_parse_schedule_shorthand_cases(
    text: str,
    expected_times: list[str],
    expected_freq: int,
    expected_food: str | None,
    expected_days: int | None,
    expected_as_needed: bool,
    expected_bedtime: bool,
):
    result = parse_schedule(text)
    assert result["times"] == expected_times
    assert result["frequency_per_day"] == expected_freq
    assert result["with_food"] == expected_food
    assert result["duration_days"] == expected_days
    assert result["as_needed"] is expected_as_needed
    assert result["bedtime"] is expected_bedtime
    assert result["raw"] == text


def test_create_reminders_from_schedule_and_endpoint():
    init_reminder_storage()

    user_id = "test_schedule_user"
    med = ValidatedMedicineItem(
        name="Amoxicillin 500mg",
        dosage="500 mg",
        frequency="1-0-1",
        duration="x 5 days",
        food_instruction="after food",
        schedule=parse_schedule("1-0-1 pc x 5 days"),
    )

    direct = create_reminders_from_schedule(user_id, "ana_direct", med, timezone_name="UTC")
    assert len(direct) == 2
    assert all(r.repeat == "daily" for r in direct)
    assert all(r.next_at is not None for r in direct)
    assert all(r.analysis_id == "ana_direct" for r in direct)

    analysis = AnalysisResultResponse(
        analysis_id="ana_bulk_001",
        filename="rx.png",
        document_type="prescription",
        requested_document_type="prescription",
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
        summary="Prescription summary",
        medicines=[
            med,
            ValidatedMedicineItem(
                name="Cetirizine 10mg",
                dosage="10 mg",
                frequency="hs",
                duration="7d",
                schedule=parse_schedule("hs 7d"),
            ),
        ],
    )
    save_analysis_record(user_id, "rx.png", analysis)

    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        user_id=user_id,
        email="test@example.com",
    )
    try:
        client = TestClient(app)
        resp = client.post(
            "/api/reminders/from-analysis/ana_bulk_001",
            json={
                "timezone": "UTC",
                "confirmed": True,
                "medicines": [
                    {"index": 0, "times": ["09:00", "21:00"], "duration_days": 5},
                ],
            },
        )
        assert resp.status_code == 200
        items = resp.json()
        # 2 times for Amoxicillin + 1 time (22:00) for Cetirizine
        assert len(items) == 3
        assert {item["title"] for item in items} == {"Amoxicillin 500mg", "Cetirizine 10mg"}
    finally:
        app.dependency_overrides.pop(get_current_user, None)
