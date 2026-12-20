"""Deterministic parser for prescription dosage, frequency, meal-timing, and duration shorthand."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

_LEXICON_PATH = Path(__file__).resolve().parents[1] / "data" / "medicine_lexicon.json"

_DEFAULT_TIMES_BY_FREQ: dict[int, list[str]] = {
    1: ["08:00"],
    2: ["08:00", "20:00"],
    3: ["08:00", "14:00", "20:00"],
    4: ["06:00", "12:00", "18:00", "22:00"],
}

_SLOT_TIMES = ("08:00", "14:00", "20:00")


@lru_cache(maxsize=1)
def _load_abbreviations() -> dict[str, str]:
    try:
        data = json.loads(_LEXICON_PATH.read_text(encoding="utf-8"))
        abbr = data.get("abbreviations", {})
        if isinstance(abbr, dict):
            return {str(k).lower(): str(v) for k, v in abbr.items()}
    except Exception:
        pass
    return {}


def _shift_hhmm(hhmm: str, delta_minutes: int) -> str:
    hours, minutes = map(int, hhmm.split(":"))
    total = (hours * 60 + minutes + delta_minutes) % (24 * 60)
    return f"{total // 60:02d}:{total % 60:02d}"


def _parse_duration_days(norm: str) -> int | None:
    week_match = re.search(r"(?:x\s*|for\s*)?(\d+)\s*(?:weeks?|wks?|w)\b", norm)
    if week_match:
        return int(week_match.group(1)) * 7

    month_match = re.search(r"(?:x\s*|for\s*)?(\d+)\s*(?:months?|mos?)\b", norm)
    if month_match:
        return int(month_match.group(1)) * 30

    day_match = re.search(r"(?:x\s*|for\s*)?(\d+)\s*(?:days?|din(?:o|on)?|d)\b", norm)
    if day_match:
        return int(day_match.group(1))

    return None


def _parse_food_instruction(norm: str) -> str | None:
    if re.search(
        r"\b(?:ac|a\.c\.|bf|bbf|b/f|before\s+(?:food|meals?|breakfast|lunch|dinner)|empty\s+stomach)\b",
        norm,
    ):
        return "before"
    if re.search(
        r"\b(?:pc|p\.c\.|af|a/f|after\s+(?:food|meals?|breakfast|lunch|dinner))\b",
        norm,
    ):
        return "after"
    if re.search(r"\bwith\s+(?:food|meals?|breakfast|lunch|dinner)\b", norm):
        return "with"
    return None


def parse_schedule(text: str) -> dict[str, Any]:
    """Convert prescription shorthand into a structured schedule dictionary."""
    raw = text or ""
    norm = raw.strip().lower()
    _load_abbreviations()

    with_food = _parse_food_instruction(norm)
    duration_days = _parse_duration_days(norm)
    as_needed = bool(
        re.search(
            r"\b(?:sos|s\.o\.s\.|prn|p\.r\.n\.|as\s+needed|when\s+needed|if\s+required)\b",
            norm,
        )
    )
    bedtime = bool(
        re.search(r"\b(?:qhs|q\.h\.s\.|hs|h\.s\.|at\s+bedtime|bedtime)\b", norm)
    )

    times: list[str] = []
    frequency_per_day = 0

    # 1. Dash-notation regimens (e.g., 1-0-0, 0-1-0, 0-0-1, 1-1-0, 0-1-1, 1-0-1, 1-1-1)
    tri_match = re.search(r"(?<!\d)(\d+)\s*-\s*(\d+)\s*-\s*(\d+)(?!\d)", norm)
    bi_match = (
        None
        if tri_match
        else re.search(r"(?<!\d)(\d+)\s*-\s*(\d+)(?!\d)", norm)
    )

    if tri_match:
        counts = [int(tri_match.group(1)), int(tri_match.group(2)), int(tri_match.group(3))]
        times = [slot for count, slot in zip(counts, _SLOT_TIMES) if count > 0]
        if bedtime and counts == [0, 0, counts[2]] and counts[2] > 0:
            times = ["22:00"]
        frequency_per_day = len(times)
    elif bi_match:
        c1, c2 = int(bi_match.group(1)), int(bi_match.group(2))
        if c1 > 0 and c2 > 0:
            times = list(_DEFAULT_TIMES_BY_FREQ[2])
        elif c1 > 0:
            times = ["08:00"]
        elif c2 > 0:
            times = ["22:00" if bedtime else "20:00"]
        frequency_per_day = len(times)
    elif re.search(r"\b(?:qid|q\.i\.d\.|4x|four\s+times(?:\s+a\s+day|\s+daily)?)\b", norm):
        frequency_per_day = 4
        times = list(_DEFAULT_TIMES_BY_FREQ[4])
    elif re.search(
        r"\b(?:tds|t\.d\.s\.|tid|t\.i\.d\.|3x|thrice|three\s+times(?:\s+a\s+day|\s+daily)?)\b",
        norm,
    ):
        frequency_per_day = 3
        times = list(_DEFAULT_TIMES_BY_FREQ[3])
    elif re.search(
        r"\b(?:bd|b\.d\.|bid|b\.i\.d\.|2x|twice(?:\s+a\s+day|\s+daily)?)\b",
        norm,
    ):
        frequency_per_day = 2
        times = list(_DEFAULT_TIMES_BY_FREQ[2])
    elif re.search(
        r"\b(?:od|o\.d\.|qd|q\.d\.|1x|once(?:\s+a\s+day|\s+daily)?)\b",
        norm,
    ):
        frequency_per_day = 1
        times = ["22:00"] if bedtime else list(_DEFAULT_TIMES_BY_FREQ[1])
    elif bedtime:
        frequency_per_day = 1
        times = ["22:00"]
    elif re.search(r"\bstat\b", norm):
        frequency_per_day = 1
        times = list(_DEFAULT_TIMES_BY_FREQ[1])

    # Shift default times by meal timing if present (unless bedtime-only 22:00 without meal cues)
    if times and with_food in ("before", "after"):
        delta = -30 if with_food == "before" else 30
        times = [_shift_hhmm(t, delta) for t in times]

    return {
        "times": times,
        "frequency_per_day": frequency_per_day,
        "with_food": with_food,
        "duration_days": duration_days,
        "as_needed": as_needed,
        "bedtime": bedtime,
        "raw": raw,
    }
