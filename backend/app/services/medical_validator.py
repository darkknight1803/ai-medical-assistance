"""Deterministic Python medical validation (never LLM-guessed ranges or diagnoses)."""

import json
import re
from functools import lru_cache
from pathlib import Path

from app.schemas.analysis import (
    RawExtractedTest,
    ReferenceRange,
    ValidatedTestItem,
)
from app.schemas.common import RangeStatus, ReliabilityLevel
from app.services.lab_synonyms import normalize_lab_test_name

_CRITICAL_VALUES_PATH = Path(__file__).resolve().parents[1] / "data" / "critical_values.json"


@lru_cache(maxsize=1)
def _load_critical_thresholds() -> dict[str, dict]:
    try:
        data = json.loads(_CRITICAL_VALUES_PATH.read_text(encoding="utf-8"))
        thresholds = data.get("thresholds", {})
        return thresholds if isinstance(thresholds, dict) else {}
    except Exception:
        return {}


def _normalize_unit(unit: str | None) -> str:
    u = (unit or "").strip().lower().replace(" ", "").replace("µ", "u").replace("μ", "u")
    aliases = {"gm/dl": "g/dl", "gms/dl": "g/dl", "mg%": "mg/dl", "cells/cumm": "cells/ul",
               "/cumm": "/ul", "perul": "/ul", "x10^9/l": "10^9/l"}
    return aliases.get(u, u)


def check_critical_threshold(
    test_name: str | None, value: float | None, unit: str | None = None
) -> bool:
    """True only if value crosses a critical threshold AND units match.

    Unit-blind comparison false-flags normal SI results (e.g. glucose
    5.5 mmol/L, Hb 130 g/L), so a mismatched/unknown unit never flags.
    Callers that know the unit must pass it; unit=None keeps legacy
    behaviour only for internal synthetic seed data.
    """
    if value is None or not test_name:
        return False
    canonical = normalize_lab_test_name(test_name)
    rule = _load_critical_thresholds().get(canonical)
    if not rule:
        return False
    if unit is not None and _normalize_unit(unit) != _normalize_unit(rule.get("unit")):
        return False
    low = rule.get("low")
    high = rule.get("high")
    if low is not None and value < float(low):
        return True
    if high is not None and value > float(high):
        return True
    return False

_NUMERIC_PREFIX_RE = re.compile(r"^\s*([+-]?\d+(?:,\d{3})*(?:\.\d+)?)\s*$")


def parse_numeric_value(raw_value: float | str | None) -> float | None:
    """Parse strict numeric test results cleanly without guessing partial strings."""
    if raw_value is None or isinstance(raw_value, bool):
        return None
    if isinstance(raw_value, (int, float)):
        return float(raw_value)
    match = _NUMERIC_PREFIX_RE.match(str(raw_value))
    if not match:
        return None
    try:
        return float(match.group(1).replace(",", ""))
    except ValueError:
        return None


def check_reference_range(
    value: float | None,
    lower: float | None,
    upper: float | None,
) -> RangeStatus:
    """Compare a numeric test value deterministically against report-printed bounds."""
    if lower is None and upper is None:
        return "range_not_provided"
    if value is None:
        return "unknown"
    if lower is not None and upper is not None and lower > upper:
        return "invalid_range"
    if lower is not None and value < lower:
        return "below_report_range"
    if upper is not None and value > upper:
        return "above_report_range"
    return "within_report_range"


def clamp_normalized_bbox(bbox: list[float] | list[int] | None) -> list[float] | None:
    """Validate and clamp a bounding box to normalized [x, y, w, h] in [0.0, 1.0]."""
    if not bbox or len(bbox) != 4:
        return None
    try:
        vals = [float(c) for c in bbox]
    except (TypeError, ValueError):
        return None
    if any(v != v for v in vals):  # NaN check
        return None

    # Support legacy 0..1000 [ymin, xmin, ymax, xmax] if any coordinate exceeds 1.0
    if max(vals) > 1.0:
        ymin, xmin, ymax, xmax = [max(0.0, min(1000.0, v)) for v in vals]
        x = xmin / 1000.0
        y = ymin / 1000.0
        w = max(0.0, (xmax - xmin) / 1000.0)
        h = max(0.0, (ymax - ymin) / 1000.0)
    else:
        x, y, w, h = [max(0.0, min(1.0, v)) for v in vals]

    w = min(w, 1.0 - x)
    h = min(h, 1.0 - y)
    if w <= 0.0 or h <= 0.0:
        return None
    return [round(x, 4), round(y, 4), round(w, 4), round(h, 4)]


def validate_test_item(
    raw: RawExtractedTest,
    reliability: ReliabilityLevel,
) -> ValidatedTestItem:
    """Validate an extracted test record and compute deterministic range status."""
    label = (raw.name or "").strip() or "Unidentified Test"
    ref: ReferenceRange | None = raw.reference_range

    numeric_val = parse_numeric_value(raw.value)
    lower = ref.lower if ref else None
    upper = ref.upper if ref else None

    range_status = check_reference_range(numeric_val, lower, upper)
    is_critical = check_critical_threshold(label, numeric_val, unit=raw.unit or '')

    return ValidatedTestItem(
        name=label,
        value=numeric_val if numeric_val is not None else raw.value,
        unit=(raw.unit or "").strip() or None,
        reference_range=ref,
        range_status=range_status,
        critical=is_critical,
        source_text=raw.source_text,
        readability=raw.readability,
        reliability=reliability,
        page_number=max(1, raw.page_number),
        bbox=clamp_normalized_bbox(raw.bbox),
    )
