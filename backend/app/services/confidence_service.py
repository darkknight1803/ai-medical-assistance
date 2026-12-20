"""Deterministic extraction reliability engine (never calibrated probabilities)."""

from app.schemas.common import ReadabilityLevel, ReliabilityLevel
from app.schemas.document import QualityMetrics


def compute_field_reliability(
    quality: QualityMetrics,
    readability: ReadabilityLevel,
    agreement: str = "single_pass",
    has_source: bool = True,
) -> ReliabilityLevel:
    """
    Combine objective image quality, model readability, independent pass agreement,
    and source-evidence presence into transparent reliability tiers.
    """
    if readability == "unreadable" or agreement in ("unreadable", "mismatch"):
        return "unreadable_flagged"

    if quality.status == "blurry" or not has_source:
        return "needs_verification"

    if readability == "clear" and quality.status == "clear" and agreement in ("matched", "single_pass"):
        return "high_reliability"

    return "needs_verification"
