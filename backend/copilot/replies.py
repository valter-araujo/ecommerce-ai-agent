"""Fixed replies (no LLM) and the answer language, in the three languages of the screen.

The knowledge base and the data stay in English; the visitor reads the answer in the
language picked on the screen.
"""

DEFAULT_LOCALE = "en"
LANGUAGE_NAME = {"en": "English", "pt-BR": "Brazilian Portuguese", "es": "Spanish"}

REPLIES = {
    "en": {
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
