"""Handwriting verification service with stem-aware two-pass agreement and lexicon enrichment."""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from app.schemas.analysis import RawExtractedMedicine, ValidatedMedicineItem
from app.schemas.common import ReliabilityLevel
from app.services.lexicon_service import (
    expand_abbreviations,
    extract_dosage_form_prefix,
    find_lexicon_match,
    normalize_med_stem,
)
from app.services.medical_validator import clamp_normalized_bbox


def _normalize_token(text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def _format_reading_summary(med: RawExtractedMedicine) -> str | None:
    parts = [p for p in [med.name, med.dosage, med.frequency, med.duration] if p]
    return " ".join(parts) if parts else med.source_text


def _names_agree(name1: str | None, name2: str | None) -> tuple[bool, float]:
    """Compare medication stems ignoring 'Tab.'/'Cap.'/'Syp.' prefixes and minor 1-char OCR slips."""
    stem1 = normalize_med_stem(name1)
    stem2 = normalize_med_stem(name2)
    if not stem1 or not stem2:
        return False, 0.0
    if stem1 == stem2:
        return True, 1.0
    ratio = SequenceMatcher(None, stem1, stem2).ratio()
    return ratio >= 0.82, ratio


def _choose_best_display_name(
    pass1_name: str,
    pass2_name: str | None,
) -> tuple[str, str | None, str | None, bool]:
    """Pick clean prefix + canonical lexicon name when closely matched."""
    prefix1, _ = extract_dosage_form_prefix(pass1_name)
    prefix2, _ = extract_dosage_form_prefix(pass2_name)
    prefix = prefix1 or prefix2

    lex1 = find_lexicon_match(pass1_name)
    lex2 = find_lexicon_match(pass2_name) if pass2_name else None
    best_lex = None
    if lex1 and lex2:
        best_lex = lex2 if lex2.similarity >= lex1.similarity else lex1
    else:
        best_lex = lex1 or lex2

    if best_lex:
        display = f"{prefix} {best_lex.canonical_name}".strip() if prefix else best_lex.canonical_name
        return display, best_lex.generic, best_lex.category, True

    display = f"{prefix} {pass1_name}".strip() if (prefix and not extract_dosage_form_prefix(pass1_name)[0]) else pass1_name
    return display, None, None, False


def select_best_pass2_match(
    pass1: RawExtractedMedicine,
    pass2_candidates: list[RawExtractedMedicine],
    used_indices: set[int],
) -> RawExtractedMedicine | None:
    """Match a Pass-1 medicine against Pass-2 candidates by stem similarity rather than index alone."""
    best_idx = -1
    best_score = 0.0
    for idx, cand in enumerate(pass2_candidates):
        if idx in used_indices:
            continue
        _, score = _names_agree(pass1.name, cand.name)
        if score > best_score:
            best_score = score
            best_idx = idx
    if best_idx >= 0 and best_score >= 0.65:
        used_indices.add(best_idx)
        return pass2_candidates[best_idx]
    return None


_TRAILING_DOSE_RE = re.compile(
    r"\s+(\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu)(?:\s*/\s*\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu))?)\s*$",
    re.IGNORECASE,
)


def _split_trailing_dose(name: str | None, dosage: str | None) -> tuple[str | None, str | None]:
    """Separate trailing dosage+unit (e.g. '500 mg') accidentally placed inside medicine name."""
    if not name:
        return name, dosage
    m = _TRAILING_DOSE_RE.search(name)
    if not m:
        return name, dosage
    extracted_dose = " ".join(m.group(1).split())
    cleaned_name = name[: m.start()].strip()
    return cleaned_name or name, dosage or extracted_dose


def reconcile_medicine_passes(
    pass1: RawExtractedMedicine,
    pass2: RawExtractedMedicine | None,
    reliability_fn,
) -> ValidatedMedicineItem:
    """
    Compare primary and independent second-pass readings.
    Preserves medicine names when stems match closely across dosage-form prefixes,
    and returns null for genuinely disagreed or unreadable fields while keeping raw pass text visible.
    """
    p1_str = _format_reading_summary(pass1)
    p2_str = _format_reading_summary(pass2) if pass2 else None

    if pass1.readability == "unreadable" or not pass1.name:
        return ValidatedMedicineItem(
            name=None,
            dosage=None,
            frequency=pass1.frequency,
            duration=pass1.duration,
            instructions=pass1.instructions,
            timings=pass1.timings,
            food_instruction=pass1.food_instruction,
            start_date=pass1.start_date,
            end_date=pass1.end_date,
            visual_confidence=pass1.visual_confidence,
            uncertain=True,
            uncertainty_reason=pass1.uncertainty_reason or "Handwriting could not be read reliably.",
            pass1_reading=p1_str,
            pass2_reading=p2_str,
            agreement="unreadable",
            readability="unreadable",
            reliability="unreadable_flagged",
            requires_professional_verification=True,
            source_text=pass1.source_text,
            page_number=max(1, pass1.page_number),
            bbox=clamp_normalized_bbox(pass1.bbox),
            explanation=(
                "Handwriting could not be read reliably. Do not guess this medication—"
                "verify directly with the prescribing doctor or pharmacist."
            ),
        )

    merged_freq = pass1.frequency or (pass2.frequency if pass2 else None)
    merged_dur = pass1.duration or (pass2.duration if pass2 else None)
    merged_instr = pass1.instructions or (pass2.instructions if pass2 else None)
    abbrev_notes = expand_abbreviations(merged_freq, f"{merged_instr or ''} {pass1.source_text or ''}")

    if pass2 is None:
        agreement = "single_pass"
        display_name, generic_comp, category, lex_hit = _choose_best_display_name(pass1.name, None)
        confirmed_name = display_name
        confirmed_dosage = pass1.dosage
    else:
        name_match, _ = _names_agree(pass1.name, pass2.name)
        lex1 = find_lexicon_match(pass1.name)
        lex2 = find_lexicon_match(pass2.name)
        if not name_match and lex1 and lex2 and lex1.canonical_name == lex2.canonical_name:
            name_match = True

        d1_norm = _normalize_token(pass1.dosage)
        d2_norm = _normalize_token(pass2.dosage)
        dose_match = (not d1_norm) or (not d2_norm) or (d1_norm == d2_norm)

        if name_match and dose_match:
            agreement = "matched"
            confirmed_name, generic_comp, category, lex_hit = _choose_best_display_name(
                pass1.name, pass2.name
            )
            confirmed_dosage = pass1.dosage or pass2.dosage
        elif name_match:
            # Passes agreed on drug name, only strength/count conflicted -> keep name, nullify uncertain dose
            agreement = "matched"
            confirmed_name, generic_comp, category, lex_hit = _choose_best_display_name(
                pass1.name, pass2.name
            )
            confirmed_dosage = None
        else:
            agreement = "mismatch"
            confirmed_name = None
            confirmed_dosage = None if not dose_match else pass1.dosage
            generic_comp = None
            category = None
            lex_hit = False

    reliability: ReliabilityLevel = reliability_fn(
        readability=pass1.readability,
        agreement=agreement,
        has_source=bool(pass1.source_text),
    )

    if agreement == "mismatch":
        explanation = (
            f"Two reading passes differed (Pass 1: '{p1_str or 'unclear'}' vs "
            f"Pass 2: '{p2_str or 'unclear'}'). Verify directly with a pharmacist or doctor."
        )
    else:
        dose_text = f" ({confirmed_dosage})" if confirmed_dosage else ""
        comp_text = f" [{generic_comp}]" if generic_comp else ""
        explanation = (
            f"Recorded medicine entry: {confirmed_name or 'Unconfirmed'}{dose_text}{comp_text}. "
            "Always confirm handwritten prescriptions with a qualified pharmacist or doctor."
        )

    return ValidatedMedicineItem(
        name=_split_trailing_dose(confirmed_name, confirmed_dosage)[0],
        dosage=_split_trailing_dose(confirmed_name, confirmed_dosage)[1],
        frequency=merged_freq,
        duration=merged_dur,
        instructions=merged_instr,
        timings=pass1.timings,
        food_instruction=pass1.food_instruction,
        start_date=pass1.start_date,
        end_date=pass1.end_date,
        visual_confidence=pass1.visual_confidence,
        uncertain=(
            pass1.uncertain
            or agreement == "mismatch"
            or pass1.readability != "clear"
            or pass1.visual_confidence in ("medium", "low", "unknown")
        ),
        uncertainty_reason=(
            pass1.uncertainty_reason
            or ("Two visual readings disagreed." if agreement == "mismatch" else None)
            or ("Visual reading needs confirmation." if pass1.readability != "clear" else None)
        ),
        pass1_reading=p1_str,
        pass2_reading=p2_str,
        agreement=agreement,
        readability=pass1.readability,
        reliability=reliability,
        requires_professional_verification=True,
        generic_composition=generic_comp,
        category=category,
        lexicon_match=lex_hit,
        abbreviation_notes=abbrev_notes,
        source_text=pass1.source_text,
        page_number=max(1, pass1.page_number),
        bbox=clamp_normalized_bbox(pass1.bbox),
        explanation=explanation,
    )
