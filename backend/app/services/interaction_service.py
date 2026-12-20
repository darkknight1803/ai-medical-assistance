"""Medicine safety check: duplicate active ingredients and drug-drug interaction screening."""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

import httpx

from app.core.paths import get_db_path
from app.services.lexicon_service import (
    extract_dosage_form_prefix,
    find_lexicon_match,
    lookup_rxnorm_reference,
)
from app.services.safety_service import enforce_safe_output_text

_DB_PATH = get_db_path()
_BASIC_INTERACTIONS_PATH = Path(__file__).resolve().parents[1] / "data" / "interactions_basic.json"
_RXNAV_RXCUI_URL = "https://rxnav.nlm.nih.gov/REST/rxcui.json"
_RXNAV_INTERACTION_URL = "https://rxnav.nlm.nih.gov/REST/interaction/list.json"

_SAFETY_GUIDANCE_SUFFIX = "Discuss with your doctor or pharmacist."
_SAFETY_DISCLAIMER = (
    "This medicine safety check is for informational assistance only and may not list "
    "every possible interaction. Never stop or change a medicine on your own. "
    "Discuss with your doctor or pharmacist."
)

_INGREDIENT_SYNONYMS = {
    "acetaminophen": "paracetamol",
    "paracetamol": "paracetamol",
    "acetylsalicylic acid": "aspirin",
    "cholecalciferol": "vitamin d3",
}


def _init_interaction_cache() -> None:
    with sqlite3.connect(_DB_PATH, timeout=10) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS interaction_cache (
                cache_key TEXT PRIMARY KEY,
                payload_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


_init_interaction_cache()


@lru_cache(maxsize=1)
def _load_basic_interactions() -> list[dict[str, Any]]:
    try:
        data = json.loads(_BASIC_INTERACTIONS_PATH.read_text(encoding="utf-8"))
        pairs = data.get("pairs", [])
        return pairs if isinstance(pairs, list) else []
    except Exception:
        return []


def _sanitize_safety_text(text: str) -> str:
    safe = enforce_safe_output_text(text).strip()
    if _SAFETY_GUIDANCE_SUFFIX.lower() not in safe.lower():
        safe = f"{safe.rstrip('.')}." if safe else ""
        safe = f"{safe} {_SAFETY_GUIDANCE_SUFFIX}".strip()
    return safe


def _normalize_ingredient(raw: str) -> str:
    cleaned = re.sub(r"\(.*?\)", " ", raw.lower())
    cleaned = re.sub(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu|%)\b", " ", cleaned)
    cleaned = re.sub(r"[^a-z0-9\s\-]", " ", cleaned)
    cleaned = " ".join(cleaned.split())
    return _INGREDIENT_SYNONYMS.get(cleaned, cleaned)


def _extract_ingredients(med: dict[str, Any]) -> tuple[str, list[str]]:
    name = (med.get("name") or med.get("source_text") or "").strip()
    match = find_lexicon_match(name)
    generic_raw = (match.generic if match else "") or (med.get("generic_composition") or "")
    if generic_raw.lower().startswith("nih rxnorm reference:"):
        generic_raw = generic_raw.split(":", 1)[1].strip()

    ingredients: list[str] = []
    if generic_raw:
        for part in re.split(r"[+/,&]", generic_raw):
            norm = _normalize_ingredient(part)
            if norm and norm not in ("vitamin", "supplement"):
                ingredients.append(norm)

    # Also include normalized stem if generic was unavailable
    if not ingredients and name:
        _, stem = extract_dosage_form_prefix(name)
        norm_stem = _normalize_ingredient(stem)
        if norm_stem:
            ingredients.append(norm_stem)

    return name, list(dict.fromkeys(ingredients))


def _detect_duplicates(medicines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_ingredient: dict[str, list[str]] = {}
    for med in medicines:
        name, ingredients = _extract_ingredients(med)
        if not name:
            continue
        for ing in ingredients:
            by_ingredient.setdefault(ing, []).append(name)

    duplicates: list[dict[str, Any]] = []
    for ing, med_names in by_ingredient.items():
        distinct_brands = list(dict.fromkeys(med_names))
        if len(distinct_brands) >= 2:
            ing_label = ing.title()
            duplicates.append(
                {
                    "ingredient": ing_label,
                    "medicines": distinct_brands,
                    "description": _sanitize_safety_text(
                        f"Multiple listed medicines ({', '.join(distinct_brands)}) contain the active ingredient {ing_label}."
                    ),
                }
            )
    return duplicates


def _get_cached_payload(cache_key: str) -> Any | None:
    try:
        with sqlite3.connect(_DB_PATH, timeout=10) as conn:
            row = conn.execute(
                "SELECT payload_json FROM interaction_cache WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
        if row:
            return json.loads(row[0])
    except Exception:
        return None
    return None


def _set_cached_payload(cache_key: str, payload: Any) -> None:
    try:
        now_iso = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(_DB_PATH, timeout=10) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO interaction_cache (cache_key, payload_json, updated_at)
                VALUES (?, ?, ?)
                """,
                (cache_key, json.dumps(payload), now_iso),
            )
            conn.commit()
    except Exception:
        pass


async def _resolve_rxcui(term: str, client: httpx.AsyncClient) -> str | None:
    cleaned = re.sub(r"[^A-Za-z0-9\s\-]", " ", term).strip()
    if len(cleaned) < 3:
        return None

    cache_key = f"rxcui:{cleaned.lower()}"
    cached = _get_cached_payload(cache_key)
    if isinstance(cached, dict) and "rxcui" in cached:
        return cached["rxcui"]

    # Call lookup_rxnorm_reference first as requested
    ref = await lookup_rxnorm_reference(cleaned)
    query_term = cleaned
    if ref:
        m_cui = re.search(r"\b(\d{3,10})\b", ref)
        if "rxcui" in ref.lower() and m_cui:
            _set_cached_payload(cache_key, {"rxcui": m_cui.group(1)})
            return m_cui.group(1)
        if ":" in ref:
            query_term = ref.split(":", 1)[1].strip() or cleaned

    try:
        resp = await client.get(_RXNAV_RXCUI_URL, params={"name": query_term, "search": 1})
        if resp.status_code == 200:
            ids = resp.json().get("idGroup", {}).get("rxnormId", [])
            if ids:
                rxcui = str(ids[0])
                _set_cached_payload(cache_key, {"rxcui": rxcui})
                return rxcui
    except Exception:
        return None
    return None


def _normalize_severity(raw_severity: str | None) -> str:
    low = (raw_severity or "").strip().lower()
    if "high" in low or "severe" in low or "major" in low or "contraindicat" in low:
        return "high"
    if "mod" in low:
        return "moderate"
    return "low"


def _parse_rxnav_interactions(
    data: dict[str, Any],
    cui_to_name: dict[str, str],
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for group in data.get("fullInteractionTypeGroup", []) or []:
        for itype in group.get("fullInteractionType", []) or []:
            for pair in itype.get("interactionPair", []) or []:
                concepts = pair.get("interactionConcept", []) or []
                names: list[str] = []
                for concept in concepts[:2]:
                    min_c = concept.get("minConceptItem", {}) or {}
                    cui = str(min_c.get("rxcui") or "")
                    cname = cui_to_name.get(cui) or min_c.get("name") or ""
                    if cname:
                        names.append(cname)
                if len(names) < 2:
                    continue
                drug_a, drug_b = names[0], names[1]
                key = tuple(sorted([drug_a.lower(), drug_b.lower()])) + (
                    (pair.get("description") or "")[:40],
                )
                if key in seen:
                    continue
                seen.add(key)
                results.append(
                    {
                        "drug_a": drug_a,
                        "drug_b": drug_b,
                        "severity": _normalize_severity(pair.get("severity")),
                        "description": _sanitize_safety_text(
                            pair.get("description") or f"Potential interaction between {drug_a} and {drug_b}."
                        ),
                        "source": "RxNav",
                    }
                )
    return results


def _check_local_fallback_interactions(medicines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    pairs = _load_basic_interactions()
    if not pairs or len(medicines) < 2:
        return []

    med_profiles: list[tuple[str, set[str]]] = []
    for med in medicines:
        name, ingredients = _extract_ingredients(med)
        if not name:
            continue
        tokens = {name.lower(), extract_dosage_form_prefix(name)[1].lower()}
        tokens.update(ing.lower() for ing in ingredients)
        med_profiles.append((name, {t for t in tokens if t}))

    found: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str, str]] = set()

    def _matches_aliases(tokens: set[str], aliases: list[str]) -> bool:
        for alias in aliases:
            a = alias.lower()
            if any(a == tok or a in tok for tok in tokens):
                return True
        return False

    for i in range(len(med_profiles)):
        for j in range(i + 1, len(med_profiles)):
            name_a, tokens_a = med_profiles[i]
            name_b, tokens_b = med_profiles[j]
            for entry in pairs:
                aliases_a = entry.get("aliases_a", [entry.get("drug_a", "")])
                aliases_b = entry.get("aliases_b", [entry.get("drug_b", "")])
                matched = (
                    _matches_aliases(tokens_a, aliases_a) and _matches_aliases(tokens_b, aliases_b)
                ) or (
                    _matches_aliases(tokens_b, aliases_a) and _matches_aliases(tokens_a, aliases_b)
                )
                if not matched:
                    continue
                pair_key = (
                    min(name_a.lower(), name_b.lower()),
                    max(name_a.lower(), name_b.lower()),
                    entry.get("drug_a", ""),
                )
                if pair_key in seen_pairs:
                    continue
                seen_pairs.add(pair_key)
                found.append(
                    {
                        "drug_a": name_a,
                        "drug_b": name_b,
                        "severity": _normalize_severity(entry.get("severity")),
                        "description": _sanitize_safety_text(entry.get("description", "")),
                        "source": "local_fallback",
                    }
                )
    return found


_PENICILLIN_FAMILY = {"amoxicillin", "ampicillin", "penicillin", "clavulanic acid", "amoxicillin + clavulanic acid"}
_NSAID_FAMILY = {"ibuprofen", "diclofenac", "aceclofenac", "naproxen", "mefenamic acid", "ketorolac", "aspirin"}
_PREGNANCY_CAUTION = _NSAID_FAMILY | {"atorvastatin", "rosuvastatin", "simvastatin", "telmisartan", "losartan", "lisinopril", "enalapril", "ramipril", "doxycycline", "warfarin", "ciprofloxacin", "ofloxacin"}
_KIDNEY_CAUTION = _NSAID_FAMILY | {"metformin", "metformin hydrochloride", "spironolactone", "telmisartan", "lisinopril", "enalapril", "ramipril", "ciprofloxacin"}
_LIVER_CAUTION = {"paracetamol", "acetaminophen", "atorvastatin", "rosuvastatin", "simvastatin", "fluconazole", "ketoconazole", "itraconazole", "methotrexate", "azithromycin"}


def _check_profile_warnings(
    medicines: list[dict[str, Any]],
    user_profile: Any,
) -> list[dict[str, Any]]:
    if not user_profile:
        return []
    if hasattr(user_profile, "model_dump"):
        prof = user_profile.model_dump()
    elif isinstance(user_profile, dict):
        prof = user_profile
    else:
        return []

    allergies = [str(a).strip().lower() for a in (prof.get("allergies") or []) if str(a).strip()]
    pregnant = bool(prof.get("pregnant"))
    kidney_issue = bool(prof.get("kidney_issue"))
    liver_issue = bool(prof.get("liver_issue"))
    age = prof.get("age")

    warnings: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    for med in medicines:
        name, ingredients = _extract_ingredients(med)
        if not name:
            continue
        tokens = {name.lower(), extract_dosage_form_prefix(name)[1].lower()}
        tokens.update(ing.lower() for ing in ingredients)

        # 1. Allergy check
        for allergy in allergies:
            hit = any(allergy in tok or tok in allergy for tok in tokens)
            if not hit and "penicillin" in allergy:
                hit = any(any(p in tok for p in _PENICILLIN_FAMILY) for tok in tokens)
            if not hit and ("nsaid" in allergy or "aspirin" in allergy):
                hit = any(any(n in tok for n in _NSAID_FAMILY) for tok in tokens)
            if hit and ("allergy", name.lower()) not in seen:
                seen.add(("allergy", name.lower()))
                warnings.append(
                    {
                        "medicine": name,
                        "condition": f"allergy ({allergy})",
                        "severity": "high",
                        "description": _sanitize_safety_text(
                            f"{name} may contain or relate to your listed allergy ({allergy})."
                        ),
                    }
                )

        # 2. Pregnancy check
        if pregnant and any(any(c in tok for c in _PREGNANCY_CAUTION) for tok in tokens):
            if ("pregnant", name.lower()) not in seen:
                seen.add(("pregnant", name.lower()))
                warnings.append(
                    {
                        "medicine": name,
                        "condition": "pregnancy",
                        "severity": "high",
                        "description": _sanitize_safety_text(
                            f"{name} may require extra caution during pregnancy."
                        ),
                    }
                )

        # 3. Kidney issue check
        if kidney_issue and any(any(c in tok for c in _KIDNEY_CAUTION) for tok in tokens):
            if ("kidney", name.lower()) not in seen:
                seen.add(("kidney", name.lower()))
                warnings.append(
                    {
                        "medicine": name,
                        "condition": "kidney_issue",
                        "severity": "moderate",
                        "description": _sanitize_safety_text(
                            f"{name} may need dose review or extra caution with kidney conditions."
                        ),
                    }
                )

        # 4. Liver issue check
        if liver_issue and any(any(c in tok for c in _LIVER_CAUTION) for tok in tokens):
            if ("liver", name.lower()) not in seen:
                seen.add(("liver", name.lower()))
                warnings.append(
                    {
                        "medicine": name,
                        "condition": "liver_issue",
                        "severity": "moderate",
                        "description": _sanitize_safety_text(
                            f"{name} is processed by the liver and may need caution with liver conditions."
                        ),
                    }
                )

        # 5. Age check
        if isinstance(age, int) and age < 16 and any("aspirin" in tok for tok in tokens):
            if ("age", name.lower()) not in seen:
                seen.add(("age", name.lower()))
                warnings.append(
                    {
                        "medicine": name,
                        "condition": "age (<16)",
                        "severity": "high",
                        "description": _sanitize_safety_text(
                            f"Aspirin-containing products like {name} require special caution in children and teens."
                        ),
                    }
                )

    return warnings


async def check_medicine_safety(
    medicines: list[dict[str, Any]] | list[Any],
    user_profile: Any = None,
    allow_public_lookup: bool = False,
) -> dict[str, Any]:
    """Check extracted prescription medicines for duplicate ingredients and drug-drug interactions.

    Medicine names are sent to the public RxNorm/RxNav APIs only when
    ``allow_public_lookup`` is True (server config
    ``ENABLE_PUBLIC_DRUG_LOOKUP``, default off). Otherwise only the offline
    local interaction table, duplicate-ingredient and profile checks run
    -- nothing leaves the server.
    """
    normalized_meds: list[dict[str, Any]] = [
        m.model_dump() if hasattr(m, "model_dump") else dict(m)
        for m in (medicines or [])
    ]

    duplicates = _detect_duplicates(normalized_meds)
    profile_warnings = _check_profile_warnings(normalized_meds, user_profile)
    interactions: list[dict[str, Any]] = []

    if len(normalized_meds) >= 2 and allow_public_lookup:
        cui_to_name: dict[str, str] = {}
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                for med in normalized_meds:
                    name, ingredients = _extract_ingredients(med)
                    term = ingredients[0] if ingredients else name
                    if not term:
                        continue
                    cui = await _resolve_rxcui(term, client)
                    if not cui and name and term != name:
                        cui = await _resolve_rxcui(name, client)
                    if cui and cui not in cui_to_name:
                        cui_to_name[cui] = name or term

                if len(cui_to_name) >= 2:
                    sorted_cuis = sorted(cui_to_name.keys())
                    cache_key = f"rxnav:{'+'.join(sorted_cuis)}"
                    cached = _get_cached_payload(cache_key)
                    if isinstance(cached, list):
                        interactions = cached
                    else:
                        resp = await client.get(
                            _RXNAV_INTERACTION_URL,
                            params={"rxcuis": " ".join(sorted_cuis)},
                        )
                        if resp.status_code == 200:
                            interactions = _parse_rxnav_interactions(resp.json(), cui_to_name)
                            _set_cached_payload(cache_key, interactions)
        except Exception:
            interactions = []

    if len(normalized_meds) >= 2 and not interactions:
        interactions = _check_local_fallback_interactions(normalized_meds)

    return {
        "duplicates": duplicates,
        "interactions": interactions,
        "profile_warnings": profile_warnings,
        "disclaimer": _SAFETY_DISCLAIMER,
    }
