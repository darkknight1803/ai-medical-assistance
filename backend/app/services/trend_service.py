"""Lab value trend aggregation across stored SQLite analyses and optional Supabase extracted_fields."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx

from app.core.paths import get_db_path
from app.core.config import Settings
from app.services.lab_synonyms import normalize_lab_test_name
from app.services.storage_service import decrypt_payload_json

_DB_PATH = get_db_path()


def _parse_sort_date(raw_date: str | None, fallback_iso: str) -> str:
    for candidate in (raw_date, fallback_iso):
        if not candidate:
            continue
        text = str(candidate).strip()
        try:
            dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
            return dt.date().isoformat()
        except ValueError:
            pass
        for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%m/%d/%Y"):
            try:
                return datetime.strptime(text[:10], fmt).date().isoformat()
            except ValueError:
                continue
    return str(fallback_iso)[:10] if fallback_iso else ""


def _read_sqlite_points(user_id: str) -> list[tuple[str, dict[str, Any]]]:
    """Return list of (canonical_label, point_dict) from local SQLite analyses_store."""
    if not _DB_PATH.exists():
        return []
    points: list[tuple[str, dict[str, Any]]] = []
    with sqlite3.connect(_DB_PATH, timeout=10) as conn:
        rows = conn.execute(
            "SELECT analysis_id, payload_json, created_at FROM analyses_store WHERE user_id = ?",
            (user_id,),
        ).fetchall()

    for analysis_id, payload_json, created_at in rows:
        try:
            payload = json.loads(decrypt_payload_json(payload_json))
        except Exception:
            continue
        meta = payload.get("metadata") or {}
        point_date = _parse_sort_date(
            meta.get("report_date") or meta.get("document_date"),
            created_at,
        )
        for test in payload.get("tests") or []:
            val = test.get("value")
            if val is None:
                continue
            try:
                numeric_val = float(val)
            except (TypeError, ValueError):
                continue
            canonical = normalize_lab_test_name(test.get("name"))
            if not canonical:
                continue
            ref = test.get("reference_range") or {}
            points.append(
                (
                    canonical,
                    {
                        "date": point_date,
                        "value": numeric_val,
                        "unit": test.get("unit") or "",
                        "ref_low": ref.get("lower"),
                        "ref_high": ref.get("upper"),
                        "range_status": test.get("range_status") or "unknown",
                        "analysis_id": analysis_id,
                    },
                )
            )
    return points


def _read_supabase_points(user_id: str, settings: Settings | None) -> list[tuple[str, dict[str, Any]]]:
    """Read extracted_fields from Supabase REST API when configured; fail silently offline."""
    if settings is None or not settings.supabase_url:
        return []
    api_key = settings.supabase_service_role_key or settings.supabase_anon_key
    if not api_key:
        return []

    url = f"{settings.supabase_url.rstrip('/')}/rest/v1/extracted_fields"
    headers = {
        "apikey": api_key,
        "Authorization": f"Bearer {api_key}",
    }
    params = {
        "user_id": f"eq.{user_id}",
        "select": "analysis_id,name,value,unit,ref_low,ref_high,range_status,report_date,created_at",
    }
    try:
        with httpx.Client(timeout=3.0) as client:
            resp = client.get(url, headers=headers, params=params)
        if resp.status_code != 200:
            return []
        rows = resp.json()
        if not isinstance(rows, list):
            return []
    except Exception:
        return []

    points: list[tuple[str, dict[str, Any]]] = []
    for row in rows:
        val = row.get("value")
        if val is None:
            continue
        try:
            numeric_val = float(val)
        except (TypeError, ValueError):
            continue
        canonical = normalize_lab_test_name(row.get("name"))
        if not canonical:
            continue
        point_date = _parse_sort_date(row.get("report_date"), row.get("created_at") or "")
        points.append(
            (
                canonical,
                {
                    "date": point_date,
                    "value": numeric_val,
                    "unit": row.get("unit") or "",
                    "ref_low": row.get("ref_low"),
                    "ref_high": row.get("ref_high"),
                    "range_status": row.get("range_status") or "unknown",
                    "analysis_id": row.get("analysis_id") or "",
                },
            )
        )
    return points


def _collect_user_points(user_id: str, settings: Settings | None = None) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    seen: set[tuple[str, str, str, float]] = set()

    for canonical, pt in _read_sqlite_points(user_id) + _read_supabase_points(user_id, settings):
        dedupe_key = (canonical, pt["analysis_id"], pt["date"], pt["value"])
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        grouped.setdefault(canonical, []).append(pt)

    for canonical in grouped:
        grouped[canonical].sort(key=lambda item: (item["date"], item["analysis_id"]))
    return grouped


def list_trend_labels(user_id: str, settings: Settings | None = None) -> list[str]:
    """Return canonical lab test labels that have at least 2 recorded data points."""
    grouped = _collect_user_points(user_id, settings)
    return sorted(label for label, pts in grouped.items() if len(pts) >= 2)


def get_trend(
    user_id: str,
    canonical_label: str,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    """Return chronologically sorted lab data points for `canonical_label`."""
    target = normalize_lab_test_name(canonical_label)
    grouped = _collect_user_points(user_id, settings)
    if target in grouped:
        return grouped[target]
    for label, pts in grouped.items():
        if label.lower() == canonical_label.strip().lower():
            return pts
    return []


def summarize_trend(canonical_label: str, points: list[dict[str, Any]]) -> str:
    """Return a neutral, non-diagnostic plain-language summary of the lab trend."""
    if not points:
        return f"No recorded values found for {canonical_label}."
    if len(points) == 1:
        return f"Only 1 report recorded for {canonical_label} so far."

    first = points[0]["value"]
    last = points[-1]["value"]
    count = len(points)
    if first == 0:
        direction = "changed"
    else:
        pct_change = (last - first) / abs(first)
        if pct_change > 0.03:
            direction = "increased"
        elif pct_change < -0.03:
            direction = "decreased"
        else:
            direction = "remained stable"

    return f"{canonical_label} has {direction} over the last {count} reports."
