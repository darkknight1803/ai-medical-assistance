"""Offline curated prescription medicine reference lexicon and abbreviation helper."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

import httpx

_LEXICON_PATH = Path(__file__).resolve().parents[1] / "data" / "medicine_lexicon.json"
_RXNORM_APPROX_URL = "https://rxnav.nlm.nih.gov/REST/approximateTerm.json"
_RXNORM_CACHE: dict[str, str | None] = {}
_FORM_PREFIX_RE = re.compile(
    r"^\s*(?:\d+[\.\)]\s*)?(?:Tab(?:let)?\.?|Cap(?:sule)?\.?|Syp\.?|Syrup|Inj(?:ection)?\.?|Drops?|Cream|Gel|Oint(?:ment)?\.?|Susp(?:ension)?\.?)\s+",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class LexiconMatch:
    """Verified reference-lexicon candidate matched at high similarity."""

    canonical_name: str
    form: str
    generic: str
    category: str
    similarity: float


@lru_cache
def _load_lexicon_data() -> dict:
    return json.loads(_LEXICON_PATH.read_text(encoding="utf-8"))


def extract_dosage_form_prefix(raw_name: str | None) -> tuple[str | None, str]:
    """Split an optional dosage form prefix ('Cap.', 'Tab.', 'Syp.') from the medicine stem."""
    if not raw_name:
        return None, ""
    cleaned = " ".join(raw_name.strip().split())
    m = _FORM_PREFIX_RE.match(cleaned)
    if not m:
        return None, cleaned
    prefix = m.group(0).strip()
    # Normalize trailing numbering if accidentally attached
    prefix = re.sub(r"^\d+[\.\)]\s*", "", prefix)
    stem = cleaned[m.end() :].strip()
    return prefix, stem


def normalize_med_stem(raw_name: str | None) -> str:
    """Lowercase alphanumeric stem after removing dosage form prefix ('Tab.', 'Cap.', 'Syp.')."""
    _, stem = extract_dosage_form_prefix(raw_name)
    return re.sub(r"[^a-z0-9]+", "", stem.lower())


def _stem_tokens(raw_stem: str) -> list[str]:
    return [t for t in re.split(r"[^a-z0-9]+", raw_stem.lower()) if t]


def _compatible_variant_tokens(tokens_a: list[str], tokens_b: list[str]) -> bool:
    """Prevent dangerous cross-variant substitutions (e.g. 'Telma' vs 'Telma AM', '-P' vs '-SP')."""
    if len(tokens_a) != len(tokens_b):
        # Allow matching only when a numeric strength at the end was extracted separately into dosage
        if abs(len(tokens_a) - len(tokens_b)) == 1 and (
            (len(tokens_a) > len(tokens_b) and tokens_a[-1].isdigit())
            or (len(tokens_b) > len(tokens_a) and tokens_b[-1].isdigit())
        ):
            short_len = min(len(tokens_a), len(tokens_b))
            tokens_a = tokens_a[:short_len]
            tokens_b = tokens_b[:short_len]
        else:
            return False

    for ta, tb in zip(tokens_a, tokens_b):
        if ta.isdigit() or tb.isdigit():
            if ta != tb:
                return False
        elif len(ta) <= 3 or len(tb) <= 3:
            # Combination / salt suffixes (D, P, SP, AM, AT, CV, D3, LS, LC) must match exactly
            if ta != tb:
                return False
    return True


def find_lexicon_match(
    raw_name: str | None,
    min_similarity: float = 0.88,
) -> LexiconMatch | None:
    """
    Search the local curated prescription reference dictionary ONLY for close fuzzy/exact
    spellings (>= 0.88 similarity with identical variant/suffix modifiers) to catch safe
    single-character OCR/handwriting slips without switching combination drugs or strengths.
    """
    _, raw_stem = extract_dosage_form_prefix(raw_name)
    tokens_in = _stem_tokens(raw_stem)
    norm_input = "".join(tokens_in)
    if len(norm_input) < 4:
        return None

    data = _load_lexicon_data()
    best: LexiconMatch | None = None

    for entry in data.get("medicines", []):
        tokens_entry = _stem_tokens(entry["name"])
        if not _compatible_variant_tokens(tokens_in, tokens_entry):
            continue
        norm_entry = "".join(tokens_entry)
        if not norm_entry:
            continue
        score = SequenceMatcher(None, norm_input, norm_entry).ratio()
        if score >= min_similarity and (best is None or score > best.similarity):
            best = LexiconMatch(
                canonical_name=entry["name"],
                form=entry.get("form", ""),
                generic=entry.get("generic", ""),
                category=entry.get("category", ""),
                similarity=round(score, 3),
            )
    return best


_TRAILING_STRENGTH_NUM_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*$")
_GENERIC_STRENGTH_RE = re.compile(r"\b(\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu))\b", re.IGNORECASE)


def extract_medicine_strength(
    name: str | None,
    generic_composition: str | None = None,
) -> str | None:
    """Extract medicine strength from trailing brand number or lexicon generic without altering name/dosage."""
    if name:
        _, stem = extract_dosage_form_prefix(name)
        m_num = _TRAILING_STRENGTH_NUM_RE.search(stem.strip())
        if m_num:
            return m_num.group(1)

    lex = find_lexicon_match(name) if name else None
    gen = (lex.generic if lex else "") or (generic_composition or "")
    if gen:
        m_gen = _GENERIC_STRENGTH_RE.search(gen)
        if m_gen:
            return " ".join(m_gen.group(1).split())
    return None


def expand_abbreviations(
    frequency: str | None,
    instructions: str | None,
) -> list[str]:
    """Return human-readable explanations for standard clinical abbreviations found in text."""
    combined = f" {frequency or ''} {instructions or ''} ".lower()
    if not combined.strip():
        return []

    abbrevs = _load_lexicon_data().get("abbreviations", {})
    notes: list[str] = []
    tokens = set(re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*|[a-z]/[a-z]", combined))
    for abbr, meaning in abbrevs.items():
        if abbr in tokens:
            notes.append(f"{abbr.upper()}: {meaning}")
    return notes


async def lookup_rxnorm_reference(raw_name: str | None) -> str | None:
    """
    Query the free public NIH RxNorm API (zero API key required) as a secondary
    read-only composition/spelling reference when an unseen medication is not
    in our offline lexicon. Never alters doctor spelling and fails silently offline.
    """
    _, stem = extract_dosage_form_prefix(raw_name)
    cleaned = re.sub(r"[^A-Za-z0-9\-\s]", " ", stem).strip()
    if len(cleaned) < 4:
        return None
    cache_key = cleaned.lower()
    if cache_key in _RXNORM_CACHE:
        return _RXNORM_CACHE[cache_key]

    try:
        async with httpx.AsyncClient(timeout=2.5) as client:
            resp = await client.get(
                _RXNORM_APPROX_URL,
                params={"term": cleaned, "maxEntries": 1},
            )
        if resp.status_code != 200:
            _RXNORM_CACHE[cache_key] = None
            return None
        candidates = (
            resp.json()
            .get("approximateGroup", {})
            .get("candidate", [])
        )
        if not candidates:
            _RXNORM_CACHE[cache_key] = None
            return None
        top = candidates[0]
        score = float(top.get("score") or 0)
        name = (top.get("name") or "").strip()
        if score >= 35 and name:
            ref = f"NIH RxNorm Reference: {name[:90]}"
            _RXNORM_CACHE[cache_key] = ref
            return ref
    except Exception:
        return None

    _RXNORM_CACHE[cache_key] = None
    return None
