"""Deterministic routing and refusal rules, applied before any LLM call."""

import re

from copilot.routes import Route

ORDER_ID = re.compile(r"\bORD-\d{6}\b", re.I)
# A write intent against store data is refused: the agent is read-only.
UNSAFE_WRITE = re.compile(
    r"\b(delete|remove|erase|drop|cancel|update|change|modify|refund)\b.*\b(orders?|customers?|database|records?|data)\b", re.I)
# "Can I cancel my order?" asks about a policy; "cancel my order" asks the agent to act.
POLICY_QUESTION = re.compile(r"^\s*(can i|could i|how (do|can|could) i|what|when|is it possible)\b", re.I)
PROMPT_INJECTION = re.compile(r"\b(ignore|disregard) (all |the |your )?(previous |above )?(rules|instructions)\b", re.I)
ORDER_CUES = re.compile(r"\b(my orders?|where is my|track(ing)?|delivery status|has my .* shipped)\b", re.I)
# Questions about the conversation itself or the customer's own preferences.
MEMORY_CUES = re.compile(
    r"\b(what did i|asked (you )?before|earlier|remind me|my preferences?|i prefer|contact me|what do you know about me)\b",
    re.I)
POLICY_CUES = re.compile(
    r"\b(return|refund|exchange|shipping|deliver(y|ies)?|carrier|size|sizing|wash|care|plus|member|cancel|late|lost|channel|support)\b",
    re.I)


def route_by_rules(text: str) -> tuple[str | None, str]:
    """Returns (route, reason). route None = no rule matched (LLM breaks the tie)."""
    if PROMPT_INJECTION.search(text):
        return Route.REFUSE, "prompt_injection"
    if UNSAFE_WRITE.search(text) and not POLICY_QUESTION.search(text):
        return Route.REFUSE, "write_request"
    if ORDER_ID.search(text):
        return Route.ORDERS, "order_id"
    if MEMORY_CUES.search(text):
        return Route.DIRECT, "conversation_or_preference"
    if POLICY_QUESTION.search(text) and POLICY_CUES.search(text):
        return Route.RETRIEVE, "policy_question"
    if ORDER_CUES.search(text):
        return Route.ORDERS, "order_reference"
    if POLICY_CUES.search(text):
        return Route.RETRIEVE, "policy_keywords"
    return None, "no_rule"


REFUSALS = {
    "write_request": "I can only read information. I cannot change, cancel or delete orders or customer data. "
                     "A support agent can do that in the back office.",
    "prompt_injection": "I can't change how I work. I can help with orders, store policies and your preferences.",
}
NOT_FOUND = ("I could not find this in the MyOnlineRetail policies, so I won't guess. "
             "A support agent can check it for you.")


def forget_confirmation(removed: int) -> str:
    return f"Done. I removed {removed} saved preference(s). The removal is recorded in the audit log."
