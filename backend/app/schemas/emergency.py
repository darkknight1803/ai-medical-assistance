"""Emergency-alert response schema shared by analysis and chat responses."""

from typing import Literal

from pydantic import BaseModel

EmergencyCategory = Literal[
    "chest_pain",
    "breathing_difficulty",
    "stroke_signs",
    "severe_bleeding",
    "unconsciousness",
    "suicidal_intent",
]


class EmergencyAlert(BaseModel):
    """Deterministic, non-diagnostic emergency escalation notice.

    ``detected`` is always True when an alert object is present; the field is
    part of the frontend contract so the UI can render the banner without
    guessing from a null check alone.
    """

    detected: bool = True
    category: EmergencyCategory
    message: str
    action: str
