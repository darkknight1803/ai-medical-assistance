"""Tests for critical value alerts and user allergy/condition profile warnings."""

import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

import app.services.interaction_service as interaction_svc
import app.services.profile_service as profile_svc
from app.core.security import AuthenticatedUser, get_current_user
from app.main import app
from app.schemas.analysis import RawExtractedTest, ReferenceRange
from app.services.medical_validator import check_critical_threshold, validate_test_item
from app.services.profile_service import UserHealthProfile


@pytest.fixture(autouse=True)
def _isolated_profile_db(tmp_path, monkeypatch):
    test_db = tmp_path / "test_safety_features.sqlite3"
    monkeypatch.setattr(profile_svc, "_DB_PATH", test_db)
    monkeypatch.setattr(interaction_svc, "_DB_PATH", test_db)
    profile_svc._init_profile_storage()
    interaction_svc._init_interaction_cache()
    yield


def test_critical_value_thresholds_and_validate_test_item():
    assert check_critical_threshold("Potassium", 6.8) is True
    assert check_critical_threshold("Potassium", 4.2) is False
    assert check_critical_threshold("Hb", 5.5) is True
    assert check_critical_threshold("Platelets", 15000) is True
    assert check_critical_threshold("Serum Creatinine", 5.2) is True

    raw_crit = RawExtractedTest(
        name="Potassium",
        value=6.8,
        unit="mmol/L",
        reference_range=ReferenceRange(lower=3.5, upper=5.1, raw="3.5-5.1"),
        readability="clear",
    )
    validated = validate_test_item(raw_crit, reliability="high_reliability")
    assert validated.critical is True
    assert validated.range_status == "above_report_range"

    raw_normal = RawExtractedTest(
        name="Potassium",
        value=4.1,
        unit="mmol/L",
        reference_range=ReferenceRange(lower=3.5, upper=5.1, raw="3.5-5.1"),
        readability="clear",
    )
    assert validate_test_item(raw_normal, reliability="high_reliability").critical is False


def test_profile_persistence_endpoints_and_safety_warnings(monkeypatch):
    user_id = "profile_test_user"
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        user_id=user_id,
        email="profile@example.com",
    )
    try:
        client = TestClient(app)
        put_resp = client.put(
            "/api/profile",
            json={
                "allergies": ["Penicillin"],
                "pregnant": True,
                "kidney_issue": True,
                "liver_issue": True,
                "age": 12,
            },
        )
        assert put_resp.status_code == 200
        assert put_resp.json()["allergies"] == ["Penicillin"]
        assert put_resp.json()["pregnant"] is True

        get_resp = client.get("/api/profile")
        assert get_resp.status_code == 200
        saved_profile = UserHealthProfile.model_validate(get_resp.json())
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    async def no_rxnorm(_name):
        return None

    monkeypatch.setattr(interaction_svc, "lookup_rxnorm_reference", no_rxnorm)

    class OfflineClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, *args, **kwargs):
            raise httpx.ConnectError("offline")

    monkeypatch.setattr(interaction_svc.httpx, "AsyncClient", OfflineClient)

    safety = asyncio.run(
        interaction_svc.check_medicine_safety(
            [
                {"name": "Augmentin 625"},  # Amoxicillin -> Penicillin allergy
                {"name": "Brufen"},         # Ibuprofen -> pregnancy + kidney_issue
                {"name": "Dolo 650"},       # Paracetamol -> liver_issue
                {"name": "Ecosprin 75"},    # Aspirin -> age < 16 + pregnancy + kidney
            ],
            user_profile=saved_profile,
        )
    )
    warnings = safety["profile_warnings"]
    assert len(warnings) >= 4
    conditions = {w["condition"] for w in warnings}
    assert "allergy (penicillin)" in conditions
    assert "pregnancy" in conditions
    assert "kidney_issue" in conditions
    assert "liver_issue" in conditions
    assert "age (<16)" in conditions
    for w in warnings:
        assert w["description"].endswith("Discuss with your doctor or pharmacist.")
