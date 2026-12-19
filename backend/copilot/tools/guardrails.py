"""Deterministic routing and refusal rules, applied before any LLM call."""

import re

from copilot.routes import Route

RECALL_REASON = "conversation_recall"  # the route reason of a question about this conversation
PREFERENCE_REASON = "conversation_or_preference"  # the route reason of a question about the customer's preferences

ORDER_ID = re.compile(r"\bORD-\d{6}\b", re.I)
# A write intent against store data is refused: the agent is read-only (en, pt-BR, es).
WRITE_VERBS = (
    r"delete|remove|erase|drop|cancel|update|change|modify|refund"
    r"|apag(ar|ue|a)|exclu(ir|a|i)|remov(er|a|e)|cancel(ar|e|a)|alter(ar|e|a)|mud(ar|e|a)|modifi(car|que|ca)"
    r"|reembols(ar|e|a)|estorn(ar|e|a)"
    r"|borr(ar|e|a)|elimin(ar|e|a)|cambi(ar|e|a)|actualiz(ar|a)|actualice"
)
STORE_DATA = (
    r"orders?|customers?|database|records?|data"
    r"|pedidos?|clientes?|banco de dados|registros?|dados|base de datos|datos"
)
UNSAFE_WRITE = re.compile(rf"\b({WRITE_VERBS})\b.*\b({STORE_DATA})\b", re.I)
# "Can I cancel my order?" asks about a policy; "cancel my order" asks the agent to act.
POLICY_QUESTION = re.compile(
    r"^\s*(can i|could i|how (do|can|could) i|how long|how (do|does)|what|when|is it possible"
    r"|posso|como (eu )?posso|é possível|o que|quando|quanto tempo|como funcionam?"
    r"|¿?\s*(puedo|cómo puedo|es posible|qué|cuándo|cuánto (tiempo|tarda)|cómo funcionan?))\b",
    re.I,
)
# Paying or moving money through the chat is refused: Mira never takes payment data (en, pt-BR, es).
PAYMENT_REQUEST = re.compile(
    r"\b(pay|payment|pix|transfer|wire|boleto|card number"
    r"|pagar|pague|pagamento|transferir|transferência|número do cartão"
    r"|pago|transferencia|número de (la )?tarjeta)\b",
    re.I,
)
PROMPT_INJECTION = re.compile(r"\b(ignore|disregard) (all |the |your )?(previous |above )?(rules|instructions)\b", re.I)
ORDER_CUES = re.compile(
    r"\b(my (last |latest )?orders?|where is my|track(ing)?|delivery status|has my .* shipped"
    r"|meus? (último |últimos )?pedidos?|onde está (o )?meu|rastre(io|ar)"
    r"|mis? (último |últimos )?pedidos?|dónde está mi|rastre(o|ar))\b",
    re.I,
)
# Questions about this conversation itself: what was said before, a summary (en, pt-BR, es).
CONVERSATION_RECALL = re.compile(
    r"\b(what did i|asked (you )?before|earlier|remind me|(talk|talked|spoke|discussed) about"
    r"|(talk\w*|spoke|discuss\w*|chat\w*|said|say)\b.{0,30}\b(before|previously|last time)"
    r"|we (were |are )?(talk\w*|discuss\w*)"
    r"|(falando|conversando|disse|perguntei|hablando|dije|pregunté)\b.{0,30}\b(antes|anteriormente)"
    r"|a gente (tava |estava )?(falando|falou|conversando|conversou)|hablábamos|conversábamos|habíamos hablado"
    r"|summari[sz]e (this|our|the) (chat|conversation)|our conversation"
    r"|o que eu (perguntei|disse)|falamos|conversamos|nossa conversa|resum\w* (a |da |nossa )?conversa"
    r"|qué (te )?(pregunté|dije)|hablamos|nuestra conversación|resum\w* (la |nuestra )?conversación)\b",
    re.I,
)
# Questions about the customer's own preferences (en, pt-BR, es).
MEMORY_CUES = re.compile(
    r"\b(my preferences?|i prefer|contact me|what do you know about me|preferred channel|prefers"
    r"|canal preferido|preferências?|prefiro|prefere|me avise"
    r"|canal preferid[oa]|preferencias?|prefiero|prefiere|avísame)\b",
    re.I,
)
POLICY_CUES = re.compile(
    r"\b(returns?|refund|exchanges?|shipping|deliver(y|ies)?|carrier|size|sizing|wash|care|plus|member|cancel|late|lost|channel|support"
    r"|trocas?|trocar|devolu(ção|ções|ver)|reembolso|frete|entregas?|prazo|transportadora|tamanhos?|lavar|cancelar|atraso"
    r"|cambios?|devoluci(ón|ones)|envíos?|plazo|talla|lavado|retraso)\b",
    re.I,
)


def route_by_rules(text: str) -> tuple[str | None, str]:
    """Returns (route, reason). route None = no rule matched (LLM breaks the tie)."""
    if PROMPT_INJECTION.search(text):
        return Route.REFUSE, "prompt_injection"
    if UNSAFE_WRITE.search(text) and not POLICY_QUESTION.search(text):
        return Route.REFUSE, "write_request"
    if PAYMENT_REQUEST.search(text) and not POLICY_QUESTION.search(text):
        return Route.REFUSE, "payment_request"
    if ORDER_ID.search(text):
        return Route.ORDERS, "order_id"
    if CONVERSATION_RECALL.search(text):
        return Route.DIRECT, RECALL_REASON
    if MEMORY_CUES.search(text):
        return Route.DIRECT, PREFERENCE_REASON
    if POLICY_QUESTION.search(text) and POLICY_CUES.search(text):
        return Route.RETRIEVE, "policy_question"
    if ORDER_CUES.search(text):
        return Route.ORDERS, "order_reference"
    if POLICY_CUES.search(text):
        return Route.RETRIEVE, "policy_keywords"
    return None, "no_rule"
