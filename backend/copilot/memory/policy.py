"""Deterministic rules that decide whether a candidate fact becomes memory.

The LLM only proposes candidates. This code decides, so the rules can be read,
tested and shown to Security/Compliance.
"""

import re
from dataclasses import dataclass

# Allowed fact types and their allowed values. Anything else is rejected,
# so temporary text ("I'm in a hurry today") has no type to land in.
ALLOWED = {
    "contact_channel": {"chat", "email", "whatsapp", "phone"},
    "preferred_language": {"english", "spanish", "portuguese", "german", "french", "italian"},
    "clothing_size": {"xs", "s", "m", "l", "xl"},
    "shoe_size": {str(n) for n in range(36, 47)},
    "delivery_preference": {"standard", "express", "drop-off point"},
}
MIN_CONFIDENCE = 0.7
# Words that suggest a durable preference. Without one, the extractor is not called.
PREFERENCE_CUES = re.compile(r"\b(prefer|preferred|always|usually|my size|i wear|contact me|reach me|language)\b", re.I)
TEMPORARY_CUES = re.compile(r"\b(today|right now|this time|tonight|for now)\b", re.I)
# Personal data that must never be stored: e-mail addresses, phone numbers, long digit runs (documents, cards).
PII = [
    ("email", re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")),
    ("phone", re.compile(r"\+?\d[\d\s().-]{7,}\d")),
]
FORGET = re.compile(r"\b(forget|delete) (everything|what you know|my (preferences|data))\b|\bforget me\b", re.I)


@dataclass
class Decision:
    accepted: bool
    type: str
    value: str
    reason: str


def should_extract(user_text: str) -> bool:
    return bool(PREFERENCE_CUES.search(user_text))


def find_pii(text: str) -> str | None:
    for name, pattern in PII:
        if pattern.search(text):
            return name
    return None


def decide(candidate_type: str, value: str, confidence: float, user_text: str) -> Decision:
    value = value.strip().lower()
    if (pii := find_pii(value)) is not None:
        return Decision(False, candidate_type, "[redacted]", f"pii:{pii}")
    if candidate_type not in ALLOWED:
        return Decision(False, candidate_type, value, "type_not_allowed")
    if value not in ALLOWED[candidate_type]:
        return Decision(False, candidate_type, value, "value_not_allowed")
    if confidence < MIN_CONFIDENCE:
        return Decision(False, candidate_type, value, "low_confidence")
    said = user_text.lower().replace("-", " ").replace("whats app", "whatsapp")
    if not re.search(rf"\b{re.escape(value.replace('-', ' '))}\b", said):
        return Decision(False, candidate_type, value, "not_stated_by_user")
    if TEMPORARY_CUES.search(user_text):
        return Decision(False, candidate_type, value, "temporary_statement")
    return Decision(True, candidate_type, value, "allowed")


def is_forget_request(user_text: str) -> bool:
    return bool(FORGET.search(user_text))
