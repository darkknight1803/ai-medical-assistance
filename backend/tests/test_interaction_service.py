"""Unit tests for medicine safety check: duplicate ingredients, RxNav interactions, caching, and local fallback."""

import asyncio
import sqlite3

import httpx
import pytest

import app.services.interaction_service as svc
from app.services.interaction_service import _load_basic_interactions, check_medicine_safety


@pytest.fixture(autouse=True)
def _clean_interaction_cache(tmp_path, monkeypatch):
    test_db = tmp_path / "test_interactions.sqlite3"
    monkeypatch.setattr(svc, "_DB_PATH", test_db)
    svc._init_interaction_cache()
    yield


def test_duplicate_active_ingredients_across_different_brands(monkeypatch):
    """Detects duplicate active ingredients (e.g. Paracetamol) across Crocin and Combiflam."""
    async def no_rxnorm(_name):
        return None

    monkeypatch.setattr(svc, "lookup_rxnorm_reference", no_rxnorm)

    class OfflineClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, *args, **kwargs):
            raise httpx.ConnectError("offline")

    monkeypatch.setattr(svc.httpx, "AsyncClient", OfflineClient)

    result = asyncio.run(
        check_medicine_safety(
            [
                {"name": "Crocin"},
                {"name": "Combiflam"},
            ]
        )
    )

    assert len(result["duplicates"]) == 1
    dup = result["duplicates"][0]
    assert dup["ingredient"] == "Paracetamol"
    assert dup["medicines"] == ["Crocin", "Combiflam"]
    assert "Discuss with your doctor or pharmacist." in dup["description"]
    assert "Discuss with your doctor or pharmacist." in result["disclaimer"]


def test_rxnav_interaction_lookup_and_sqlite_cache(monkeypatch):
    """Queries mocked RxNav API, sanitizes text, and serves subsequent calls from SQLite cache."""
    http_calls: list[str] = []

    async def fake_rxnorm_ref(name: str):
        return f"NIH RxNorm Reference: {name}"

    monkeypatch.setattr(svc, "lookup_rxnorm_reference", fake_rxnorm_ref)

    class FakeResponse:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self._payload = payload

        def json(self):
            return self._payload

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url: str, params=None):
            http_calls.append(url)
            if "rxcui.json" in url:
                term = (params or {}).get("name", "").lower()
                cui = "11289" if "warfarin" in term else "1191"
                return FakeResponse(200, {"idGroup": {"rxnormId": [cui]}})
            if "interaction/list.json" in url:
                return FakeResponse(
                    200,
                    {
                        "fullInteractionTypeGroup": [
                            {
                                "fullInteractionType": [
                                    {
                                        "interactionPair": [
                                            {
                                                "severity": "high",
                                                "description": "Stop taking your medication immediately due to bleeding risk.",
                                                "interactionConcept": [
                                                    {"minConceptItem": {"rxcui": "11289", "name": "Warfarin"}},
                                                    {"minConceptItem": {"rxcui": "1191", "name": "Aspirin"}},
                                                ],
                                            }
                                        ]
                                    }
                                ]
                            }
                        ]
                    },
                )
            return FakeResponse(404, {})

    monkeypatch.setattr(svc.httpx, "AsyncClient", FakeAsyncClient)

    meds = [{"name": "Warfarin"}, {"name": "Aspirin"}]
    first = asyncio.run(check_medicine_safety(meds, allow_public_lookup=True))

    assert len(first["interactions"]) == 1
    pair = first["interactions"][0]
    assert pair["severity"] == "high"
    assert pair["source"] == "RxNav"
    assert "stop taking your medication" not in pair["description"].lower()
    assert "Discuss with your doctor or pharmacist." in pair["description"]
    assert len(http_calls) == 3  # 2 rxcui lookups + 1 interaction lookup

    # Second call must hit SQLite cache and make zero HTTP requests.
    http_calls.clear()
    second = asyncio.run(check_medicine_safety(meds, allow_public_lookup=True))
    assert second["interactions"] == first["interactions"]
    assert http_calls == []


def test_local_fallback_when_rxnav_unreachable(monkeypatch):
    """Falls back to interactions_basic.json (>= 30 pairs) when RxNav API is unreachable."""
    assert len(_load_basic_interactions()) >= 30

    async def no_rxnorm(_name):
        return None

    monkeypatch.setattr(svc, "lookup_rxnorm_reference", no_rxnorm)

    class UnreachableClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, *args, **kwargs):
            raise httpx.ConnectError("RxNav unreachable")

    monkeypatch.setattr(svc.httpx, "AsyncClient", UnreachableClient)

    result = asyncio.run(
        check_medicine_safety(
            [
                {"name": "Warfarin"},
                {"name": "Ecosprin 75"},
            ]
        )
    )

    assert len(result["interactions"]) == 1
    item = result["interactions"][0]
    assert item["severity"] == "high"
    assert item["source"] == "local_fallback"
    assert "Discuss with your doctor or pharmacist." in item["description"]
