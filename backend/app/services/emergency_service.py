"""Deterministic emergency-symptom detection (English + Hindi + Hinglish).

CLINICIAN-REVIEW FLAG: The phrase lists and escalation wording in this module
are an engineering safety net, NOT clinically validated triage. They must be
reviewed and signed off by a qualified clinician (and ideally tested against
real patient phrasing in English, Hindi/Devanagari and Hinglish) before this
product is used by real patients. Detection is intentionally biased toward
false positives over false negatives: a missed emergency is far more harmful
than an unnecessary "seek care now" banner. This module never diagnoses; it
only escalates to emergency care / the local emergency number (112 in India).

Negation handling: simple, local negation ("no chest pain", "denies chest
pain", "seene me dard nahi hai", "सीने में दर्द नहीं है") suppresses a match.
Complex negation, sarcasm, third-person reports and historical mentions
("last year I had chest pain") are NOT reliably handled and may still alert;
that is the safe direction.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from app.schemas.emergency import EmergencyAlert, EmergencyCategory

# Priority when several categories match: suicidal intent first (immediate
# crisis support), then the classic time-critical physical emergencies.
_PRIORITY: list[EmergencyCategory] = [
    "suicidal_intent",
    "chest_pain",
    "breathing_difficulty",
    "stroke_signs",
    "severe_bleeding",
    "unconsciousness",
]

_PATTERNS: dict[EmergencyCategory, list[str]] = {
    "chest_pain": [
        r"chest\s+(pain|tightness|pressure|discomfort|heaviness|constriction)",
        r"pain\s+in\s+(my|the|his|her)?\s*chest",
        r"crushing\s+(chest|pain)",
        r"सीने\s+में\s+(दर्द|जकड़न|भारीपन|दबाव|तकलीफ)",
        r"छाती\s+में\s+(दर्द|जकड़न|भारीपन|दबाव)",
        r"(सीने|छाती)\s+का\s+दर्द",
        r"(seene|chhati|chest)\s+(me|mein|main)\s+(dard|jakdan|bharipan|dabav|pressure)",
        r"seene\s+me\s+jalan\s+aur\s+dard",
    ],
    "breathing_difficulty": [
        r"(can'?t|cannot|couldn'?t|unable\s+to|not\s+able\s+to)\s+breathe",
        r"difficulty\s+(in\s+)?breathing",
        r"trouble\s+breathing",
        r"shortness\s+of\s+breath",
        r"\bbreathless(ness)?\b",
        r"gasping\s+for\s+(air|breath)",
        r"सांस\s+लेने\s+में\s+(तकलीफ|दिक्कत|परेशानी|मुश्किल)",
        r"सांस\s+(फूल|नहीं\s+आ)\s+रही",
        r"दम\s+घुट\s+रहा",
        r"saans\s+(lene\s+)?(me|mein|main)\s+(takleef|taklif|dikkat|pareshani|mushkil|problem)",
        r"saans\s+(phool|nahi\s+aa|nhi\s+aa)\s+rahi",
        r"dam\s+ghut\s+raha",
        r"breathing\s+(me|mein)\s+(problem|takleef|dikkat)",
    ],
    "stroke_signs": [
        r"face\s+(is\s+)?drooping",
        r"facial\s+droop",
        r"mouth\s+(is\s+)?drooping",
        r"slurred\s+speech",
        r"sudden\s+(arm|leg|face|one[-\s]side)\s+weakness",
        r"weakness\s+on\s+one\s+side",
        r"can'?t\s+(lift|move)\s+(my|his|her)?\s*(arm|hand)",
        r"(चेहरा|मुंह|मुँह)\s+टेढ़ा",
        r"एक\s+तरफ\s+(कमजोरी|लकवा)",
        r"बोलने\s+में\s+(लड़खड़ाहट|तकलीफ)",
        r"जुबान\s+लड़खड़ा",
        r"(chehra|muh|munh)\s+tedha",
        r"ek\s+(side|taraf)\s+(kamzori|lakwa|paralysis)",
        r"bolne\s+(me|mein)\s+(ladkhadahat|takleef|dikkat)",
        r"haath\s+utha\s+nahi\s+pa\s+raha",
    ],
    "severe_bleeding": [
        r"(severe|heavy|uncontrolled)\s+bleeding",
        r"bleeding\s+(heavily|a\s+lot|won'?t\s+stop|not\s+stopping|doesn'?t\s+stop)",
        r"(vomiting|coughing)\s+(up\s+)?blood",
        r"blood\s+loss",
        r"बहुत\s+खून\s+बह\s+रहा",
        r"खून\s+(नहीं\s+रुक|बह)\s+रहा",
        r"भारी\s+रक्तस्राव",
        r"खून\s+की\s+उल्टी",
        r"(bahut|bohot)\s+khoon\s+beh\s+raha",
        r"khoon\s+(ruk\s+nahi|nahi\s+ruk|beh)\s+raha",
        r"khoon\s+ki\s+ulti",
    ],
    "unconsciousness": [
        r"\bunconscious(ness)?\b",
        r"\bunresponsive\b",
        r"not\s+(responding|waking\s+up)",
        r"fainted\s+and\s+(not|isn'?t|won'?t)\s+waking",
        r"passed\s+out\s+and\s+(not|isn'?t|won'?t)\s+waking",
        r"बेहोश",
        r"होश\s+नहीं\s+आ\s+रहा",
        r"जाग\s+नहीं\s+रहा",
        r"बेसुध",
        r"\bbehosh\b",
        r"hosh\s+nahi\s+aa\s+raha",
        r"jaag\s+nahi\s+raha",
    ],
    "suicidal_intent": [
        r"kill\s+myself",
        r"end\s+my\s+life",
        r"want\s+to\s+die",
        r"don'?t\s+want\s+to\s+live",
        r"suicid(e|al)",
        r"harm\s+myself",
        r"self[-\s]harm",
        r"आत्महत्या",
        r"खुद\s+को\s+मार",
        r"मरना\s+(चाहता|चाहती)",
        r"जीने\s+का\s+मन\s+नहीं",
        r"अपनी\s+जान\s+ले",
        r"khud\s+ko\s+maar",
        r"marna\s+(chahta|chahti)",
        r"suicide\s+(karna|kar\s+lunga|kar\s+lungi|karne)",
        r"jeene\s+ka\s+man\s+nahi",
        r"apni\s+jaan\s+le",
    ],
}

_COMPILED: dict[EmergencyCategory, list[re.Pattern[str]]] = {
    category: [re.compile(p, re.IGNORECASE) for p in patterns]
    for category, patterns in _PATTERNS.items()
}

# Negation markers. Pre-match window is word-based (see _is_negated) so that
# "no fever, but chest pain" still alerts while "no chest pain" does not.
_PRE_NEGATIONS = {
    "no", "not", "never", "without", "denies", "denied", "deny", "absent",
    "nahi", "nahin", "nhi", "नहीं", "नही", "कोई",
}
_POST_NEGATIONS_EN = {"denied", "denies", "absent", "negative"}
_POST_NEGATIONS_HI = {"नहीं", "नही", "nahi", "nahin", "nhi"}
_CONTRAST = {"but", "however", "lekin", "magar", "par", "लेकिन", "पर"}

_ALERT_TEXT: dict[EmergencyCategory, tuple[str, str]] = {
    "chest_pain": (
        "Chest pain or tightness was mentioned. This is not a diagnosis, but "
        "chest pain can be a sign of a medical emergency.",
        "Seek emergency care now or call 112 (India) / your local emergency "
        "number immediately. Do not drive yourself and do not wait to see if "
        "it goes away.",
    ),
    "breathing_difficulty": (
        "Difficulty breathing was mentioned. This is not a diagnosis, but "
        "breathing difficulty can be a medical emergency.",
        "Seek emergency care now or call 112 (India) / your local emergency "
        "number immediately. Sit upright and do not wait for it to improve "
        "on its own.",
    ),
    "stroke_signs": (
        "Possible stroke signs (face, arm or speech changes) were mentioned. "
        "This is not a diagnosis, but stroke treatment is time-critical.",
        "Call 112 (India) / your local emergency number now and note the "
        "time symptoms started. Do not wait and do not drive yourself.",
    ),
    "severe_bleeding": (
        "Severe or uncontrolled bleeding was mentioned. This is not a "
        "diagnosis, but heavy bleeding can be a medical emergency.",
        "Call 112 (India) / your local emergency number now, apply firm "
        "pressure to the bleeding area with a clean cloth, and seek "
        "emergency care immediately.",
    ),
    "unconsciousness": (
        "Unconsciousness or not waking/responding was mentioned. This is "
        "not a diagnosis, but it can be a medical emergency.",
        "Call 112 (India) / your local emergency number now. If the person "
        "is not breathing normally, start CPR if you are trained and follow "
        "the emergency operator's instructions.",
    ),
    "suicidal_intent": (
        "You mentioned thoughts of harming yourself. You deserve support "
        "right now, and you do not have to face this alone. This app cannot "
        "diagnose or treat you, but help is available.",
        "If you might act on these thoughts, call 112 (India) / your local "
        "emergency number now or go to the nearest emergency department, "
        "and tell a trusted person near you. In India you can also call "
        "Tele-MANAS on 14416 for free, confidential crisis support.",
    ),
}


def _words(text: str) -> list[str]:
    return [w.strip(".,;:!?()[]{}\"'।") for w in text.lower().split()]


def _is_negated(text: str, start: int, end: int) -> bool:
    """Local negation check around a match (see module docstring)."""
    before = _words(text[max(0, start - 60):start])[-5:]
    # A contrast word after the negation cancels it: "no fever, but chest pain".
    for idx, word in enumerate(before):
        if word in _PRE_NEGATIONS or word.endswith("n't"):
            if not any(w in _CONTRAST for w in before[idx + 1:]):
                return True
    after = _words(text[end:end + 40])[:4]
    if any(w in _POST_NEGATIONS_EN for w in after):
        return True
    # Hindi/Hinglish negation follows the phrase: "dard nahi hai" /
    # "dard nahi ho raha". But "dard nahi ruk raha" (pain is NOT stopping)
    # is a positive, so require a copula after the negation marker.
    for idx, word in enumerate(after[:3]):
        if word in _POST_NEGATIONS_HI:
            following = after[idx + 1] if idx + 1 < len(after) else None
            if following is None or following in {
                "hai", "ho", "hota", "hoti", "tha", "thi", "है", "हो", "होता", "होती",
            }:
                return True
    return False


def detect_emergency(
    texts: str | Iterable[str | None] | None,
) -> EmergencyAlert | None:
    """Return the highest-priority emergency alert found in ``texts``.

    Accepts a single string or an iterable of strings (extracted document
    text, chief complaints, the user's own words, chat question, ...).
    Returns None when nothing matches.
    """
    if texts is None:
        return None
    if isinstance(texts, str):
        texts = [texts]
    haystacks = [t for t in texts if t and t.strip()]
    if not haystacks:
        return None

    for category in _PRIORITY:
        for text in haystacks:
            for pattern in _COMPILED[category]:
                for match in pattern.finditer(text):
                    if _is_negated(text, match.start(), match.end()):
                        continue
                    message, action = _ALERT_TEXT[category]
                    return EmergencyAlert(
                        detected=True,
                        category=category,
                        message=message,
                        action=action,
                    )
    return None


def merge_emergency_alerts(
    alerts: Iterable[EmergencyAlert | None],
) -> EmergencyAlert | None:
    """Pick the highest-priority alert from several sources (batch, chat)."""
    present = [a for a in alerts if a is not None]
    if not present:
        return None
    return min(present, key=lambda a: _PRIORITY.index(a.category))
