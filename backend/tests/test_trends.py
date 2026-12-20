"""Tests for lab test synonym normalization and chronological trend aggregation."""

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

import app.services.storage_service as storage_svc
import app.services.trend_service as trend_svc
from app.core.security import AuthenticatedUser, get_current_user
from app.main import app
from app.schemas.analysis import (
    AnalysisResultResponse,
    DocumentMetadata,
    QualityMetrics,
    ReferenceRange,
    ValidatedTestItem,
)
from app.services.lab_synonyms import LAB_SYNONYMS, normalize_lab_test_name
from app.services.trend_service import get_trend, list_trend_labels, summarize_trend


@pytest.fixture(autouse=True)
def _isolated_sqlite(tmp_path, monkeypatch):
    test_db = tmp_path / "test_trends.sqlite3"
    monkeypatch.setattr(storage_svc, "_DB_PATH", test_db)
    monkeypatch.setattr(trend_svc, "_DB_PATH", test_db)
    storage_svc._init_sqlite()
    yield


def test_lab_synonym_normalization():
    """Normalizes common lab test abbreviations and spellings to canonical labels."""
    assert len(LAB_SYNONYMS) >= 40
    assert normalize_lab_test_name("Hb") == "Hemoglobin"
    assert normalize_lab_test_name("HGB") == "Hemoglobin"
    assert normalize_lab_test_name("Haemoglobin") == "Hemoglobin"
    assert normalize_lab_test_name("FBS") == "Fasting Glucose"
    assert normalize_lab_test_name("Fasting Blood Sugar") == "Fasting Glucose"
    assert normalize_lab_test_name("WBC") == "WBC Count"
    assert normalize_lab_test_name("TLC") == "WBC Count"
    assert normalize_lab_test_name("plt") == "Platelet Count"
    assert normalize_lab_test_name("SGPT") == "SGPT / ALT"
    assert normalize_lab_test_name("AST") == "SGOT / AST"
    assert normalize_lab_test_name("A1c") == "HbA1c"


def test_trend_ordering_and_endpoints():
    """Aggregates points across reports, sorts chronologically, and serves /api/trends endpoints."""
    user_id = "trend_user_1"
    quality = QualityMetrics(
        status="good",
        blur_score=100.0,
        brightness=180.0,
        width=800,
        height=600,
    )

    reports = [
        ("ana_3", "2026-03-01", "Hemoglobin", 13.2, "within_report_range"),
        ("ana_1", "2026-01-01", "Hb", 10.5, "below_report_range"),
        ("ana_2", "2026-02-01", "Haemoglobin", 11.8, "below_report_range"),
    ]
    for ana_id, report_date, test_name, val, status in reports:
        res = AnalysisResultResponse(
            analysis_id=ana_id,
            filename=f"{ana_id}.pdf",
            document_type="medical_report",
            requested_document_type="Medical Report",
            provider="gemini",
            model="gemini-2.5-flash",
            language="en",
            page_count=1,
            metadata=DocumentMetadata(document_date=report_date),
            quality_summary=quality,
            created_at=datetime.now(timezone.utc),
            summary="Lab report",
            tests=[
                ValidatedTestItem(
                    name=test_name,
                    value=val,
                    unit="g/dL",
                    reference_range=ReferenceRange(lower=12.0, upper=16.0, raw="12-16"),
                    range_status=status,
                )
            ],
        )
        storage_svc.save_analysis_record(user_id, f"{ana_id}.pdf", res)

    labels = list_trend_labels(user_id)
    assert labels == ["Hemoglobin"]

    points = get_trend(user_id, "Hb")
    assert [p["date"] for p in points] == ["2026-01-01", "2026-02-01", "2026-03-01"]
    assert [p["value"] for p in points] == [10.5, 11.8, 13.2]
    assert points[0]["ref_low"] == 12.0
    assert points[0]["ref_high"] == 16.0
    assert summarize_trend("Hemoglobin", points) == "Hemoglobin has increased over the last 3 reports."

    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        user_id=user_id,
        email="trend@example.com",
    )
    try:
        client = TestClient(app)
        resp_list = client.get("/api/trends")
        assert resp_list.status_code == 200
        assert resp_list.json() == ["Hemoglobin"]

        resp_series = client.get("/api/trends/Hemoglobin")
        assert resp_series.status_code == 200
        body = resp_series.json()
        assert body["label"] == "Hemoglobin"
        assert len(body["points"]) == 3
        assert "increased" in body["summary"]
    finally:
        app.dependency_overrides.pop(get_current_user, None)
