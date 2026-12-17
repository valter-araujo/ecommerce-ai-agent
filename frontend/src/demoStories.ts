// What each demo customer brings to support, and example questions for the chat.
// Orders, dates and statuses come from backend/data/seed; the rules behind each question are in
// backend/data/knowledge. A customer the screen does not know gets no story and no suggestions.
import type { Locale } from "./i18n";

/** A tap fills the message box with `text`; `label` is the short chip shown when space is tight. */
export interface Suggestion {
  label: string;
  text: string;
}

export interface Story {
  /** Why the customer contacts support, in their own words. */
  ask: string;
  order: string;
  status: string;
  /** Phone (customer mode): short chips, the first one is the customer's own question. */
  customerSuggestions: Suggestion[];
  /** Projector (support-agent mode): what the agent could ask about this customer. */
  agentSuggestions: Suggestion[];
}

type StoryText = Omit<Story, "order">;

const ORDERS: Record<string, string> = {
  "CUS-0020": "ORD-100006",
  "CUS-0004": "ORD-100248",
  "CUS-0001": "ORD-100001",
  "CUS-0003": "ORD-100023",
  "CUS-0002": "ORD-100260",
};

const WHATSAPP: Record<Locale, Suggestion> = {
  "pt-BR": { label: "WhatsApp", text: "Me avise pelo WhatsApp" },
  en: { label: "WhatsApp", text: "Please notify me on WhatsApp" },
  es: { label: "WhatsApp", text: "Avísame por WhatsApp" },
};
const PAYMENT: Record<Locale, Suggestion> = {
  "pt-BR": { label: "Pagamento", text: "Quais formas de pagamento posso usar?" },
  en: { label: "Payment", text: "Which payment methods can I use?" },
  es: { label: "Pago", text: "¿Qué formas de pago puedo usar?" },
};

const STORIES: Record<Locale, Record<string, StoryText>> = {
  "pt-BR": {
    "CUS-0020": {
      ask: "Minha jaqueta chega antes do Natal?",
      status: "a caminho",
      customerSuggestions: [{ label: "Entrega", text: "Minha jaqueta chega antes do Natal?" }],
      agentSuggestions: [
        { label: "Onde está o pedido", text: "Onde está o pedido ORD-100006?" },
        { label: "Prazo de devolução", text: "Qual o prazo de devolução no Brasil?" },
        { label: "Salvar preferência", text: "A Ana prefere ser contatada pelo WhatsApp" },
        { label: "Canal preferido", text: "Qual o canal preferido da Ana?" },
      ],
    },
    "CUS-0004": {
      ask: "Ainda posso devolver a calça jeans?",
      status: "entregue 12/11",
      customerSuggestions: [{ label: "Devolução", text: "Ainda posso devolver a calça jeans?" }],
      agentSuggestions: [
        { label: "Devolver a calça", text: "O Diego ainda pode devolver a calça jeans?" },
        { label: "Pagamento", text: "Quais formas de pagamento no México?" },
        { label: "Último pedido", text: "Resuma o último pedido do Diego" },
      ],
    },
    "CUS-0001": {
      ask: "Posso devolver o casaco de lã?",
      status: "há 40 dias",
      customerSuggestions: [{ label: "Devolução", text: "Posso devolver o casaco de lã?" }],
      agentSuggestions: [
        { label: "Devolver o casaco", text: "O Javier pode devolver o casaco de lã?" },
        { label: "Prazo na UE", text: "Qual o prazo de devolução na UE?" },
        { label: "Último pedido", text: "Resuma o último pedido do Javier" },
      ],
    },
    "CUS-0003": {
      ask: "Ainda dá para trocar o tamanho?",
      status: "em separação",
      customerSuggestions: [{ label: "Tamanho", text: "Ainda dá para trocar o tamanho?" }],
      agentSuggestions: [
        { label: "Trocar tamanho", text: "Dá para trocar o tamanho do ORD-100023?" },
        { label: "Plano Plus", text: "O que o plano Plus inclui?" },
        { label: "Último pedido", text: "Resuma o último pedido do Ethan" },
      ],
    },
    "CUS-0002": {
      ask: "O zíper da jaqueta veio quebrado.",
      status: "entregue 03/12",
      customerSuggestions: [{ label: "Defeito", text: "O zíper da jaqueta veio quebrado. O que eu faço?" }],
      agentSuggestions: [
        { label: "Zíper quebrado", text: "O zíper da jaqueta do Marcus quebrou: o que fazer?" },
        { label: "Coleta em Singapura", text: "Como é a coleta de devolução em Singapura?" },
        { label: "Último pedido", text: "Resuma o último pedido do Marcus" },
      ],
    },
  },
  en: {
    "CUS-0020": {
      ask: "Will my jacket arrive before Christmas?",
      status: "in transit",
      customerSuggestions: [{ label: "Delivery", text: "Will my jacket arrive before Christmas?" }],
      agentSuggestions: [
        { label: "Where is the order", text: "Where is order ORD-100006?" },
        { label: "Return window", text: "What is the return window in Brazil?" },
        { label: "Save preference", text: "Ana prefers to be contacted on WhatsApp" },
        { label: "Preferred channel", text: "What is Ana's preferred channel?" },
      ],
    },
    "CUS-0004": {
      ask: "Can I still return the jeans?",
      status: "delivered 12/11",
      customerSuggestions: [{ label: "Return", text: "Can I still return the jeans?" }],
      agentSuggestions: [
        { label: "Return the jeans", text: "Can Diego still return the jeans?" },
        { label: "Payment", text: "Which payment methods work in Mexico?" },
        { label: "Last order", text: "Summarize Diego's last order" },
      ],
    },
    "CUS-0001": {
      ask: "Can I return the wool coat?",
      status: "40 days ago",
      customerSuggestions: [{ label: "Return", text: "Can I return the wool coat?" }],
      agentSuggestions: [
        { label: "Return the coat", text: "Can Javier return the wool coat?" },
        { label: "EU window", text: "What is the return window in the EU?" },
        { label: "Last order", text: "Summarize Javier's last order" },
      ],
    },
    "CUS-0003": {
      ask: "Can I still change the size?",
      status: "processing",
      customerSuggestions: [{ label: "Size", text: "Can I still change the size?" }],
      agentSuggestions: [
        { label: "Change size", text: "Can we change the size on ORD-100023?" },
        { label: "Plus plan", text: "What does the Plus plan include?" },
        { label: "Last order", text: "Summarize Ethan's last order" },
      ],
    },
    "CUS-0002": {
      ask: "The jacket zip arrived broken.",
      status: "delivered 03/12",
      customerSuggestions: [{ label: "Defect", text: "The jacket zip arrived broken. What do I do?" }],
      agentSuggestions: [
        { label: "Broken zip", text: "Marcus's jacket zip broke: what now?" },
        { label: "Pickup in Singapore", text: "How do return pickups work in Singapore?" },
        { label: "Last order", text: "Summarize Marcus's last order" },
      ],
    },
  },
  es: {
    "CUS-0020": {
      ask: "¿Mi chaqueta llega antes de Navidad?",
      status: "en camino",
      customerSuggestions: [{ label: "Entrega", text: "¿Mi chaqueta llega antes de Navidad?" }],
      agentSuggestions: [
        { label: "Dónde está el pedido", text: "¿Dónde está el pedido ORD-100006?" },
        { label: "Plazo de devolución", text: "¿Cuál es el plazo de devolución en Brasil?" },
        { label: "Guardar preferencia", text: "Ana prefiere que la contacten por WhatsApp" },
        { label: "Canal preferido", text: "¿Cuál es el canal preferido de Ana?" },
      ],
    },
    "CUS-0004": {
      ask: "¿Todavía puedo devolver los jeans?",
      status: "entregado 12/11",
      customerSuggestions: [{ label: "Devolución", text: "¿Todavía puedo devolver los jeans?" }],
      agentSuggestions: [
        { label: "Devolver los jeans", text: "¿Diego todavía puede devolver los jeans?" },
        { label: "Pago", text: "¿Qué formas de pago hay en México?" },
        { label: "Último pedido", text: "Resume el último pedido de Diego" },
      ],
    },
    "CUS-0001": {
      ask: "¿Puedo devolver el abrigo de lana?",
      status: "hace 40 días",
      customerSuggestions: [{ label: "Devolución", text: "¿Puedo devolver el abrigo de lana?" }],
      agentSuggestions: [
        { label: "Devolver el abrigo", text: "¿Javier puede devolver el abrigo de lana?" },
        { label: "Plazo en la UE", text: "¿Cuál es el plazo de devolución en la UE?" },
        { label: "Último pedido", text: "Resume el último pedido de Javier" },
      ],
    },
    "CUS-0003": {
      ask: "¿Todavía puedo cambiar la talla?",
      status: "en preparación",
      customerSuggestions: [{ label: "Talla", text: "¿Todavía puedo cambiar la talla?" }],
      agentSuggestions: [
        { label: "Cambiar talla", text: "¿Se puede cambiar la talla del ORD-100023?" },
        { label: "Plan Plus", text: "¿Qué incluye el plan Plus?" },
        { label: "Último pedido", text: "Resume el último pedido de Ethan" },
      ],
    },
    "CUS-0002": {
      ask: "La cremallera de la chaqueta llegó rota.",
      status: "entregado 03/12",
      customerSuggestions: [{ label: "Defecto", text: "La cremallera de la chaqueta llegó rota. ¿Qué hago?" }],
      agentSuggestions: [
        { label: "Cremallera rota", text: "La cremallera de la chaqueta de Marcus se rompió: ¿qué hacer?" },
        { label: "Recogida en Singapur", text: "¿Cómo funciona la recogida de devoluciones en Singapur?" },
        { label: "Último pedido", text: "Resume el último pedido de Marcus" },
      ],
    },
  },
};

export function storyFor(customerId: string, locale: Locale): Story | null {
  const text = STORIES[locale][customerId];
  if (!text) return null;
  return {
    ...text,
    order: ORDERS[customerId],
    customerSuggestions: [...text.customerSuggestions, WHATSAPP[locale], PAYMENT[locale]],
  };
}

/** Every customer with a story, so a test can check that all languages tell the same stories. */
export const STORY_CUSTOMERS = Object.keys(ORDERS);
export const STORY_LOCALES = Object.keys(STORIES) as Locale[];
export function rawStory(customerId: string, locale: Locale): StoryText | undefined {
  return STORIES[locale][customerId];
}
