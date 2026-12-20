"""Generic-alternative lookup service using the offline medicine lexicon and safe phrasing."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.services.lexicon_service import find_lexicon_match
from app.services.safety_service import enforce_safe_output_text

_ALTERNATIVES_PATH = Path(__file__).resolve().parents[1] / "data" / "generic_alternatives.json"
_PHARMACIST_NOTE = (
    "Ask your pharmacist whether a generic with the same composition and strength is suitable."
)
_DEFAULT_PRICE_NOTE = (
    "Approximate & unverified: generic prices vary by manufacturer, strength, and pack size; "
    "confirm exact pricing with your pharmacist."
)


@lru_cache(maxsize=1)
def _load_alternatives_map() -> dict[str, dict[str, Any]]:
    try:
        data = json.loads(_ALTERNATIVES_PATH.read_text(encoding="utf-8"))
        comps = data.get("compositions", {})
        if isinstance(comps, dict):
            return {str(k).strip().lower(): v for k, v in comps.items()}
    except Exception:
        pass
    return {}


def get_generic_alternatives(medicine: Any) -> dict[str, Any] | None:
    """Return generic-name options and a pharmacist-consultation note for a medicine."""
    if isinstance(medicine, str):
        med_name = medicine.strip()
        generic_comp = ""
    elif hasattr(medicine, "model_dump"):
        dumped = medicine.model_dump()
        med_name = (dumped.get("name") or dumped.get("source_text") or "").strip()
        generic_comp = (dumped.get("generic_composition") or "").strip()
    elif isinstance(medicine, dict):
        med_name = (medicine.get("name") or medicine.get("source_text") or "").strip()
        generic_comp = (medicine.get("generic_composition") or "").strip()
    else:
        return None

    if not med_name:
        return None

    lex_match = find_lexicon_match(med_name)
    active_ingredient = (lex_match.generic if lex_match else "") or ""
    if not active_ingredient and generic_comp and not generic_comp.lower().startswith("nih rxnorm"):
        active_ingredient = generic_comp

    if not active_ingredient:
        return None

    alt_map = _load_alternatives_map()
    entry = alt_map.get(active_ingredient.strip().lower())
    if entry:
        generic_names = list(entry.get("generics") or [active_ingredient])
        approx_price_note = str(entry.get("approx_price_note") or _DEFAULT_PRICE_NOTE)
    else:
        generic_names = [active_ingredient]
        approx_price_note = _DEFAULT_PRICE_NOTE

    safe_note = enforce_safe_output_text(_PHARMACIST_NOTE)
    safe_price_note = enforce_safe_output_text(approx_price_note)

    return {
        "active_ingredient": active_ingredient,
        "generic_name": generic_names[0],
        "generic_names": generic_names,
        "approx_price_note": safe_price_note,
        "note": safe_note,
    }
