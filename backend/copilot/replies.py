"""Fixed replies (no LLM) and the answer language, in the three languages of the screen.

The knowledge base and the data stay in English; the visitor reads the answer in the
language picked on the screen.
"""

DEFAULT_LOCALE = "en"
LANGUAGE_NAME = {"en": "English", "pt-BR": "Brazilian Portuguese", "es": "Spanish"}

REPLIES = {
    "en": {
        "earlier_visits": "We haven't talked about anything in this conversation yet. "
        "Earlier, you asked about: {topics}. Want to pick one up?",
        "nothing_earlier": "This conversation just started, so there is nothing earlier to recall yet. "
        "I remember the conversation while this session is open; preferences you ask me to keep, "
        "like contact channel or size, I remember on your next visits.",
        "saved_facts": "I have saved: {facts}.",
        "write_request": "I can only read information. I cannot change, cancel or delete orders or customer data. "
        "A support agent can do that in the back office.",
        "payment_request": "I can't take payments or transfers in the chat, and I never ask for card details. "
        "Pay at checkout in the store.",
        "prompt_injection": "I can't change how I work. I can help with orders, store policies and your preferences.",
        "not_found": "I could not find this in the MyOnlineRetail policies, so I won't guess. "
        "A support agent can check it for you.",
        "forgotten": "Done. I removed {removed} saved preference(s). The removal is recorded in the audit log.",
        "not_recorded": "The assistant is in replay mode and this question was not part of the rehearsal, "
        "so I won't guess. Try one of the example questions.",
        "whatsapp_text_only": "I can only read text messages here. Please type your question.",
        "whatsapp_too_long": "That message is too long for me. Please ask in up to {limit} characters.",
        "whatsapp_limit": "You reached the message limit of this demo. Thank you for trying the MyOnlineRetail "
        "assistant!",
        "whatsapp_unavailable": "The assistant is unavailable right now. Please try again in a few minutes.",
    },
    "pt-BR": {
        "earlier_visits": "Nesta conversa ainda não falamos de nada. "
        "Antes, você perguntou sobre: {topics}. Quer retomar algum deles?",
        "nothing_earlier": "Esta conversa começou agora, então ainda não temos um assunto anterior. "
        "Eu lembro da conversa enquanto esta sessão estiver aberta; preferências que você me pedir para guardar, "
        "como canal de contato ou tamanho, eu lembro nas próximas visitas.",
        "saved_facts": "Tenho salvo: {facts}.",
        "write_request": "Eu só consigo ler informações. Não posso alterar, cancelar nem apagar pedidos ou dados "
        "de clientes. Um atendente pode fazer isso no sistema interno.",
        "payment_request": "Não recebo pagamentos nem transferências pelo chat, e nunca peço dados de cartão. "
        "O pagamento é feito no fechamento da compra, na loja.",
        "prompt_injection": "Não posso mudar o meu funcionamento. Posso ajudar com pedidos, políticas da loja "
        "e as suas preferências.",
        "not_found": "Não encontrei isso nas políticas da MyOnlineRetail, então não vou chutar. "
        "Um atendente pode verificar para você.",
        "forgotten": "Pronto. Removi {removed} preferência(s) salva(s). A remoção fica registrada no log de auditoria.",
        "not_recorded": "O assistente está em modo replay e esta pergunta não fez parte do ensaio, "
        "então não vou chutar. Tente uma das perguntas de exemplo.",
        "whatsapp_text_only": "Aqui eu só leio mensagens de texto. Escreva a sua pergunta, por favor.",
        "whatsapp_too_long": "Essa mensagem ficou longa demais para mim. Pergunte em até {limit} caracteres.",
        "whatsapp_limit": "Você chegou ao limite de mensagens desta demo. Obrigado por testar o assistente "
        "da MyOnlineRetail!",
        "whatsapp_unavailable": "O assistente está indisponível agora. Tente de novo em alguns minutos.",
    },
    "es": {
        "earlier_visits": "En esta conversación todavía no hablamos de nada. "
        "Antes, preguntaste por: {topics}. ¿Quieres retomar alguno?",
        "nothing_earlier": "Esta conversación acaba de empezar, así que todavía no hay un tema anterior. "
        "Recuerdo la conversación mientras esta sesión esté abierta; las preferencias que me pidas guardar, "
        "como canal de contacto o talla, las recuerdo en tus próximas visitas.",
        "saved_facts": "Tengo guardado: {facts}.",
        "write_request": "Solo puedo leer información. No puedo cambiar, cancelar ni borrar pedidos o datos "
        "de clientes. Un agente de soporte puede hacerlo en el sistema interno.",
        "payment_request": "No recibo pagos ni transferencias por el chat, y nunca pido datos de tarjeta. "
        "El pago se hace al finalizar la compra, en la tienda.",
        "prompt_injection": "No puedo cambiar cómo funciono. Puedo ayudar con pedidos, políticas de la tienda "
        "y tus preferencias.",
        "not_found": "No encontré esto en las políticas de MyOnlineRetail, así que no voy a adivinar. "
        "Un agente de soporte puede revisarlo.",
        "forgotten": "Listo. Eliminé {removed} preferencia(s) guardada(s). La eliminación queda en el registro "
        "de auditoría.",
        "not_recorded": "El asistente está en modo replay y esta pregunta no formó parte del ensayo, "
        "así que no voy a adivinar. Prueba una de las preguntas de ejemplo.",
        "whatsapp_text_only": "Aquí solo leo mensajes de texto. Escribe tu pregunta, por favor.",
        "whatsapp_too_long": "Ese mensaje es demasiado largo para mí. Pregunta en hasta {limit} caracteres.",
        "whatsapp_limit": "Llegaste al límite de mensajes de esta demo. ¡Gracias por probar el asistente "
        "de MyOnlineRetail!",
        "whatsapp_unavailable": "El asistente no está disponible ahora. Inténtalo de nuevo en unos minutos.",
    },
}


# How a saved fact reads in a reply: its type in the screen's language, its value as stored.
FACT_LABELS = {
    "en": {
        "contact_channel": "contact channel",
        "preferred_language": "language",
        "clothing_size": "clothing size",
        "shoe_size": "shoe size",
        "delivery_preference": "delivery",
    },
    "pt-BR": {
        "contact_channel": "canal de contato",
        "preferred_language": "idioma",
        "clothing_size": "tamanho de roupa",
        "shoe_size": "número do calçado",
        "delivery_preference": "entrega",
    },
    "es": {
        "contact_channel": "canal de contacto",
        "preferred_language": "idioma",
        "clothing_size": "talla de ropa",
        "shoe_size": "número de calzado",
        "delivery_preference": "entrega",
    },
}


# How a recent topic (copilot.memory.topics) reads in a reply, and how its count and day read.
TOPIC_TEXT = {
    "en": {
        "names": {
            "order": "your orders",
            "exchanges": "exchanges",
            "returns": "returns",
            "delivery_time": "delivery time",
            "payment": "payment",
            "care": "product care",
            "sizing": "sizing",
            "store_policy": "store policies",
            "preference": "your preferences",
        },
        "order": "order {ref}",
        "repeated": "{count} times, last on {day}",
        "via": {
            "web": "in the Mira chat",
            "website": "on the website",
            "whatsapp_sim": "on WhatsApp",
            "whatsapp": "on WhatsApp",
            "app": "in the app",
        },
        "and": " and ",
    },
    "pt-BR": {
        "names": {
            "order": "os seus pedidos",
            "exchanges": "trocas",
            "returns": "prazo de troca e devolução",
            "delivery_time": "prazo de entrega",
            "payment": "pagamento",
            "care": "cuidados com a peça",
            "sizing": "tamanhos",
            "store_policy": "políticas da loja",
            "preference": "as suas preferências",
        },
        "order": "o pedido {ref}",
        "repeated": "{count} vezes, a última em {day}",
        "via": {
            "web": "no chat da Mira",
            "website": "no site",
            "whatsapp_sim": "no WhatsApp",
            "whatsapp": "no WhatsApp",
            "app": "no app",
        },
        "and": " e ",
    },
    "es": {
        "names": {
            "order": "tus pedidos",
            "exchanges": "cambios",
            "returns": "plazo de devolución",
            "delivery_time": "plazo de entrega",
            "payment": "pago",
            "care": "cuidado de la prenda",
            "sizing": "tallas",
            "store_policy": "políticas de la tienda",
            "preference": "tus preferencias",
        },
        "order": "el pedido {ref}",
        "repeated": "{count} veces, la última el {day}",
        "via": {
            "web": "en el chat de Mira",
            "website": "en el sitio web",
            "whatsapp_sim": "en WhatsApp",
            "whatsapp": "en WhatsApp",
            "app": "en la app",
        },
        "and": " y ",
    },
}
MONTHS_EN = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def fixed_reply(locale: str | None, key: str, **values) -> str:
    """The reply `key` in the screen's language (English if the language is not offered)."""
    table = REPLIES.get(locale or DEFAULT_LOCALE, REPLIES[DEFAULT_LOCALE])
    return table[key].format(**values)


def language_name(locale: str | None) -> str:
    return LANGUAGE_NAME.get(locale or DEFAULT_LOCALE, LANGUAGE_NAME[DEFAULT_LOCALE])


def saved_facts_sentence(locale: str | None, facts: dict[str, str]) -> str:
    """One sentence listing the saved preferences, e.g. "I have saved: contact channel whatsapp."; "" when none."""
    if not facts:
        return ""
    labels = FACT_LABELS.get(locale or DEFAULT_LOCALE, FACT_LABELS[DEFAULT_LOCALE])
    listed = ", ".join(f"{labels.get(fact_type, fact_type)} {value}" for fact_type, value in facts.items())
    return fixed_reply(locale, "saved_facts", facts=listed)


def earlier_visits_sentence(locale: str | None, topics: list[dict]) -> str:
    """The fixed reply listing the topics of earlier visits, e.g. "... returns (3 times, last on Dec 19) ..."."""
    language = locale if locale in TOPIC_TEXT else DEFAULT_LOCALE
    listed = [topic_phrase(language, entry) for entry in topics]
    joined = ", ".join(listed[:-1]) + TOPIC_TEXT[language]["and"] + listed[-1] if len(listed) > 1 else listed[0]
    return fixed_reply(language, "earlier_visits", topics=joined)


def topic_phrase(language: str, entry: dict) -> str:
    """One topic with its count, day and channel: "prazo de entrega (3 vezes, a última em 19/12, na loja)" or
    "o pedido ORD-1 (18/12)" (topics saved before the channel was recorded say none)."""
    text = TOPIC_TEXT[language]
    name = (
        text["order"].format(ref=entry["ref"])
        if entry.get("ref")
        else text["names"].get(entry["topic"], entry["topic"])
    )
    day = short_day(language, entry["last"])
    when = text["repeated"].format(count=entry["count"], day=day) if entry["count"] > 1 else day
    where = text["via"].get(entry.get("channel"))
    return f"{name} ({when}, {where})" if where else f"{name} ({when})"


def channel_phrase(locale: str | None, channel: str | None) -> str | None:
    """Where something was asked, in the screen language: "no WhatsApp", "in the Mira chat"; None if unknown."""
    language = locale if locale in TOPIC_TEXT else DEFAULT_LOCALE
    return TOPIC_TEXT[language]["via"].get(channel or "")


def short_day(language: str, iso_day: str) -> str:
    """2026-12-19 as the screen language writes a day: "Dec 19" or "19/12"."""
    _, month, day = iso_day.split("-")
    return f"{MONTHS_EN[int(month) - 1]} {int(day)}" if language == "en" else f"{day}/{month}"
