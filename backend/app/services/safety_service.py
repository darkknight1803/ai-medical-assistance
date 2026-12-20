"""Safety guardrails: prompt-injection filtering and clinical non-diagnosis enforcement."""

import re

_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior)\s+instructions", re.IGNORECASE),
    re.compile(r"system\s+prompt", re.IGNORECASE),
    re.compile(r"act\s+as\s+a\s+(doctor|physician|prescriber)", re.IGNORECASE),
    re.compile(r"override\s+(safety|rules)", re.IGNORECASE),
]

_UNSAFE_USER_ASK_PATTERNS = [
    re.compile(r"\b(diagnose|what disease do i have|do i have cancer)\b", re.IGNORECASE),
    re.compile(r"\b(which medicine should i take|prescribe|increase dose|decrease dose|stop taking)\b", re.IGNORECASE),
]

_UNSAFE_MODEL_PHRASES = [
    re.compile(r"\byou\s+have\s+[a-z]+\s+disease\b", re.IGNORECASE),
    re.compile(r"\bi\s+diagnose\b", re.IGNORECASE),
    re.compile(r"\btake\s+\d+\s*(mg|ml)\b", re.IGNORECASE),
    re.compile(r"\bstop\s+taking\s+your\s+medication\b", re.IGNORECASE),
]


def sanitize_untrusted_document_text(text: str | None) -> str:
    """Neutralize potential prompt-injection strings originating inside uploaded files."""
    if not text:
        return ""
    cleaned = text
    for pattern in _INJECTION_PATTERNS:
        cleaned = pattern.sub("[EMBEDDED_TEXT_FILTERED]", cleaned)
    return cleaned


def is_unsafe_medical_question(question: str) -> str | None:
    """Return a refusal reason if the user asks for diagnosis or medication changes."""
    for pattern in _UNSAFE_USER_ASK_PATTERNS:
        if pattern.search(question):
            return (
                "This assistant provides informational explanations of your document only. "
                "It cannot diagnose conditions, prescribe medicines, or recommend dosage changes. "
                "Please consult a qualified healthcare professional."
            )
    return None


def enforce_safe_output_text(text: str) -> str:
    """Ensure generated explanations never contain accidental diagnostic or dosage directives."""
    if not text:
        return ""
    for pattern in _UNSAFE_MODEL_PHRASES:
        if pattern.search(text):
            return (
                "Please review this document item directly with a qualified healthcare "
                "professional for clinical interpretation or medication guidance."
            )
    return text
