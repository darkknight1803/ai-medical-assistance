"""Grounded plain-language explanations derived strictly from validated fields."""

from app.schemas.analysis import ValidatedTestItem
from app.services.safety_service import enforce_safe_output_text

# Concise, approved educational glossary (never diagnostic)
_TEST_GLOSSARY = {
    "hemoglobin": "Hemoglobin is a protein in red blood cells that helps carry oxygen through the body.",
    "hb": "Hemoglobin (Hb) is a protein in red blood cells that helps carry oxygen through the body.",
    "wbc": "White blood cells (WBC) are part of the body's immune defense system.",
    "platelets": "Platelets are blood cell fragments that help with normal blood clotting.",
    "tsh": "Thyroid-stimulating hormone (TSH) helps regulate thyroid gland activity.",
    "glucose": "Blood glucose measures the level of sugar present in the blood sample.",
    "creatinine": "Creatinine is a waste marker filtered by the kidneys and listed on kidney panels.",
}


def build_test_explanation(item: ValidatedTestItem) -> str:
    """Create a safe, non-diagnostic explanation for a validated test value."""
    key = item.name.lower().strip()
    glossary_note = ""
    for term, definition in _TEST_GLOSSARY.items():
        if term in key:
            glossary_note = f"{definition} "
            break

    val_str = f"{item.value}" if item.value is not None else "unreadable"
    unit_str = f" {item.unit}" if item.unit else ""

    if item.range_status == "below_report_range" and item.reference_range:
        status_note = (
            f"The recorded value ({val_str}{unit_str}) is below the reference range "
            f"printed on the report ({item.reference_range.lower}–{item.reference_range.upper}). "
            "Discuss this finding with a qualified healthcare professional."
        )
    elif item.range_status == "above_report_range" and item.reference_range:
        status_note = (
            f"The recorded value ({val_str}{unit_str}) is above the reference range "
            f"printed on the report ({item.reference_range.lower}–{item.reference_range.upper}). "
            "Discuss this finding with a qualified healthcare professional."
        )
    elif item.range_status == "within_report_range" and item.reference_range:
        status_note = (
            f"The recorded value ({val_str}{unit_str}) falls within the reference range "
            f"printed on the report ({item.reference_range.lower}–{item.reference_range.upper})."
        )
    elif item.range_status == "range_not_provided":
        status_note = (
            f"The recorded value is {val_str}{unit_str}. No reference range was printed on "
            "this report, so no automated range comparison was assumed."
        )
    else:
        status_note = (
            "The value or printed range could not be validated reliably. "
            "Verify directly against the original document with a clinician."
        )

    return enforce_safe_output_text(f"{glossary_note}{status_note}".strip())
