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
  agentSuggestions: string[];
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
      agentSuggestions: ["Onde está o ORD-100006?", "Devolução no Brasil: prazo?", "Canal preferido da Ana?"],
    },
    "CUS-0004": {
      ask: "Ainda posso devolver a calça jeans?",
      status: "entregue 12/11",
      customerSuggestions: [{ label: "Devolução", text: "Ainda posso devolver a calça jeans?" }],
      agentSuggestions: ["Ivo pode devolver a calça?", "Pagamento no México?", "Último pedido do Ivo"],
    },
    "CUS-0001": {
      ask: "Posso devolver o casaco de lã?",
      status: "há 40 dias",
      customerSuggestions: [{ label: "Devolução", text: "Posso devolver o casaco de lã?" }],
      agentSuggestions: ["Ari pode devolver o casaco?", "Prazo de devolução na UE?", "Último pedido do Ari"],
    },
    "CUS-0003": {
      ask: "Ainda dá para trocar o tamanho?",
      status: "em separação",
      customerSuggestions: [{ label: "Tamanho", text: "Ainda dá para trocar o tamanho?" }],
      agentSuggestions: ["Trocar tamanho do ORD-100023?", "O que o plano Plus inclui?", "Último pedido do Eno"],
    },
    "CUS-0002": {
      ask: "O zíper da jaqueta veio quebrado.",
      status: "entregue 03/12",
      customerSuggestions: [{ label: "Defeito", text: "O zíper da jaqueta veio quebrado. O que eu faço?" }],
      agentSuggestions: ["Zíper quebrado: o que fazer?", "Coleta de devolução em Singapura?", "Último pedido do Kai"],
    },
  },
  en: {
    "CUS-0020": {
      ask: "Will my jacket arrive before Christmas?",
      status: "in transit",
      customerSuggestions: [{ label: "Delivery", text: "Will my jacket arrive before Christmas?" }],
      agentSuggestions: ["Where is ORD-100006?", "Return window in Brazil?", "Ana's preferred channel?"],
    },
    "CUS-0004": {
      ask: "Can I still return the jeans?",
      status: "delivered 12/11",
      customerSuggestions: [{ label: "Return", text: "Can I still return the jeans?" }],
      agentSuggestions: ["Can Ivo return the jeans?", "Payment in Mexico?", "Ivo's last order"],
    },
    "CUS-0001": {
      ask: "Can I return the wool coat?",
      status: "40 days ago",
      customerSuggestions: [{ label: "Return", text: "Can I return the wool coat?" }],
      agentSuggestions: ["Can Ari return the coat?", "Return window in the EU?", "Ari's last order"],
    },
    "CUS-0003": {
      ask: "Can I still change the size?",
      status: "processing",
      customerSuggestions: [{ label: "Size", text: "Can I still change the size?" }],
      agentSuggestions: ["Change size on ORD-100023?", "What does Plus include?", "Eno's last order"],
    },
    "CUS-0002": {
      ask: "The jacket zip arrived broken.",
      status: "delivered 03/12",
      customerSuggestions: [{ label: "Defect", text: "The jacket zip arrived broken. What do I do?" }],
      agentSuggestions: ["Broken zip: what now?", "Return pickup in Singapore?", "Kai's last order"],
    },
  },
  es: {
    "CUS-0020": {
      ask: "¿Mi chaqueta llega antes de Navidad?",
      status: "en camino",
      customerSuggestions: [{ label: "Entrega", text: "¿Mi chaqueta llega antes de Navidad?" }],
      agentSuggestions: ["¿Dónde está el ORD-100006?", "¿Plazo de devolución en Brasil?", "¿Canal preferido de Ana?"],
    },
    "CUS-0004": {
      ask: "¿Todavía puedo devolver los jeans?",
      status: "entregado 12/11",
      customerSuggestions: [{ label: "Devolución", text: "¿Todavía puedo devolver los jeans?" }],
      agentSuggestions: ["¿Ivo puede devolver los jeans?", "¿Pago en México?", "Último pedido de Ivo"],
    },
    "CUS-0001": {
      ask: "¿Puedo devolver el abrigo de lana?",
      status: "hace 40 días",
      customerSuggestions: [{ label: "Devolución", text: "¿Puedo devolver el abrigo de lana?" }],
      agentSuggestions: ["¿Ari puede devolver el abrigo?", "¿Plazo de devolución en la UE?", "Último pedido de Ari"],
    },
    "CUS-0003": {
      ask: "¿Todavía puedo cambiar la talla?",
      status: "en preparación",
      customerSuggestions: [{ label: "Talla", text: "¿Todavía puedo cambiar la talla?" }],
      agentSuggestions: ["¿Cambiar talla del ORD-100023?", "¿Qué incluye Plus?", "Último pedido de Eno"],
    },
    "CUS-0002": {
      ask: "La cremallera de la chaqueta llegó rota.",
      status: "entregado 03/12",
      customerSuggestions: [{ label: "Defecto", text: "La cremallera de la chaqueta llegó rota. ¿Qué hago?" }],
      agentSuggestions: ["Cremallera rota: ¿qué hacer?", "¿Recogida de devoluciones en Singapur?", "Último pedido de Kai"],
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
