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
# Words that suggest a durable preference, in the three screen languages (en, pt-BR, es).
# Without one, the extractor is not called.
PREFERENCE_CUES = re.compile(
    r"\b(prefers?|preferred|always|usually|my size|i wear|contact me|reach me|language"
    r"|prefiro|prefere|sempre|geralmente|meu tamanho|eu visto"
    r"|me (avise|chame|contate)|contatad[oa]|idioma|língua"
    r"|prefiero|prefiere|siempre|normalmente|mi talla|contáctame|avísame)\b",
    re.I,
)
TEMPORARY_CUES = re.compile(
    r"\b(today|right now|this time|tonight|for now"
    r"|hoje|agora|desta vez|esta noite|por enquanto"
    r"|hoy|ahora|esta vez|esta noche|por ahora)\b",
    re.I,
)
# Personal data that must never be stored: e-mail addresses and phone numbers.
PII = [
    ("email", re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")),
    ("phone", re.compile(r"\+?\d[\d\s().-]{7,}\d")),
]
# An explicit request to delete the customer's facts (en, pt-BR, es); "don't forget the coat" is not one.
FORGET = re.compile(
    r"\b(forget|delete) (everything|what you know|my (preferences|data))\b|\bforget me\b"
    r"|\b(esque[çc]a|apague|apaga) (tudo|o que (voc[êe] )?sabe|minhas prefer[êe]ncias|meus dados)\b|\bme esque[çc]a\b"
    r"|\b(olvida|olvide|borra|borre) (todo|lo que sabes|mis preferencias|mis datos)\b|\bolv[íi]dame\b",
    re.I,
)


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
    said = spoken_form(user_text)
    if not re.search(rf"\b{re.escape(value.replace('-', ' '))}\b", said):
        return Decision(False, candidate_type, value, "not_stated_by_user")
    if TEMPORARY_CUES.search(user_text):
        return Decision(False, candidate_type, value, "temporary_statement")
    return Decision(True, candidate_type, value, "allowed")


def spoken_form(user_text: str) -> str:
    """The user's words with spelling variants joined, so "e-mail" or "whats app" match the allowed value."""
    said = user_text.lower().replace("-", " ")
    return said.replace("whats app", "whatsapp").replace("e mail", "email")


def is_forget_request(user_text: str) -> bool:
    return bool(FORGET.search(user_text))
