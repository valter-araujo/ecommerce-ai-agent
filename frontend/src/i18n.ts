// Screen text in the three languages. The agent answers in the same language (API locale).
export type Locale = "en" | "pt-BR" | "es";
export const LOCALES: Locale[] = ["pt-BR", "en", "es"];
export const LOCALE_LABEL: Record<Locale, string> = { "pt-BR": "PT-BR", en: "EN", es: "ES" };

const en = {
  customerTagline: "Customer assistant · synthetic data",
  agentTagline: "Operations Copilot · synthetic data",
  agentMode: "Support agent mode",
  servingCustomer: "Serving customer",
  changeCustomer: "Change customer",
  youAre: (name: string) => `You are ${name}. Change who you are`,
  welcomeTitle: "Try it as a customer",
  welcomeText:
    "Pick who you are. On the projector, a support agent uses the same agent and the same Atlas memory. Each visitor gets a private session: your chat and saved preferences are not shared with anyone else.",
  customers: "Customer profiles",
  startAs: "Start as",
  footer: (limit: number) => `All customers, orders and policies are synthetic. Limit: ${limit} messages per session.`,
  display: "Display",
  done: "Done",
  language: "Language",
  theme: "Theme",
  dark: "Dark",
  light: "Light",
  system: "System",
  send: "Send",
  customerPlaceholder: "Ask about an order or a policy",
  agentPlaceholder: "Ask about this customer's orders, policies or preferences",
  counter: (used: number, limit: number) => `${used} of ${limit} messages`,
  lastMessages: (left: number) => `${left} messages left`,
  lastAnswer: (steps: number, ms: number) => `last answer · ${steps} steps · ${ms} ms`,
  allSteps: (steps: number) => `See all ${steps} steps`,
  fewerSteps: "Show fewer steps",
  ioFooter: "READ and WRITE are real Atlas calls. DECIDE is code. LLM is the only model call.",
  tryOnPhone: "Try it on your phone",
  qrHint: (limit: number) => `Point your camera · pick a customer · ${limit} messages`,
  thinking: "Reading Atlas…",
  errorCode: "This link has no valid access code. Scan the QR Code on the projector again.",
  errorLimit: "Message limit reached for this session.",
  errorGeneric: "Something went wrong. Try again.",
  sources: "Sources",
};
export type Messages = typeof en;

const ptBR: Messages = {
  ...en,
  customerTagline: "Assistente do cliente · dados sintéticos",
  agentTagline: "Copiloto de Operações · dados sintéticos",
  agentMode: "Modo atendente",
  servingCustomer: "Atendendo",
  changeCustomer: "Trocar cliente",
  youAre: (name) => `Você é ${name}. Trocar quem você é`,
  welcomeTitle: "Experimente como cliente",
  welcomeText:
    "Escolha quem você é. No projetor, um atendente usa o mesmo agente e a mesma memória no Atlas. Cada visitante tem uma sessão própria: sua conversa e suas preferências não são compartilhadas com ninguém.",
  customers: "Perfis de cliente",
  startAs: "Começar como",
  footer: (limit) => `Clientes, pedidos e políticas são sintéticos. Limite: ${limit} mensagens por sessão.`,
  display: "Exibição",
  done: "Pronto",
  language: "Idioma",
  theme: "Tema",
  dark: "Escuro",
  light: "Claro",
  system: "Sistema",
  send: "Enviar",
  customerPlaceholder: "Pergunte sobre um pedido ou política",
  agentPlaceholder: "Pergunte sobre pedidos, políticas ou preferências deste cliente",
  counter: (used, limit) => `${used} de ${limit} mensagens`,
  lastMessages: (left) => `Restam ${left} mensagens`,
  lastAnswer: (steps, ms) => `última resposta · ${steps} passos · ${ms} ms`,
  allSteps: (steps) => `Ver os ${steps} passos`,
  fewerSteps: "Ver menos passos",
  ioFooter: "READ e WRITE são chamadas reais ao Atlas. DECIDE é código. LLM é a única chamada ao modelo.",
  tryOnPhone: "Teste no seu celular",
  qrHint: (limit) => `Aponte a câmera · escolha um cliente · ${limit} mensagens`,
  thinking: "Lendo o Atlas…",
  errorCode: "Este link não tem um código de acesso válido. Leia de novo o QR Code do projetor.",
  errorLimit: "Limite de mensagens desta sessão atingido.",
  errorGeneric: "Algo deu errado. Tente de novo.",
  sources: "Fontes",
};

const es: Messages = {
  ...en,
  customerTagline: "Asistente del cliente · datos sintéticos",
  agentTagline: "Copiloto de Operaciones · datos sintéticos",
  agentMode: "Modo agente de soporte",
  servingCustomer: "Atendiendo",
  changeCustomer: "Cambiar cliente",
  youAre: (name) => `Eres ${name}. Cambiar quién eres`,
  welcomeTitle: "Pruébalo como cliente",
  welcomeText:
    "Elige quién eres. En el proyector, un agente de soporte usa el mismo agente y la misma memoria en Atlas. Cada visitante tiene su propia sesión: tu chat y tus preferencias no se comparten con nadie.",
  customers: "Perfiles de cliente",
  startAs: "Empezar como",
  footer: (limit) => `Clientes, pedidos y políticas son sintéticos. Límite: ${limit} mensajes por sesión.`,
  display: "Pantalla",
  done: "Listo",
  language: "Idioma",
  theme: "Tema",
  dark: "Oscuro",
  light: "Claro",
  system: "Sistema",
  send: "Enviar",
  customerPlaceholder: "Pregunta por un pedido o una política",
  agentPlaceholder: "Pregunta por pedidos, políticas o preferencias de este cliente",
  counter: (used, limit) => `${used} de ${limit} mensajes`,
  lastMessages: (left) => `Quedan ${left} mensajes`,
  lastAnswer: (steps, ms) => `última respuesta · ${steps} pasos · ${ms} ms`,
  allSteps: (steps) => `Ver los ${steps} pasos`,
  fewerSteps: "Ver menos pasos",
  ioFooter: "READ y WRITE son llamadas reales a Atlas. DECIDE es código. LLM es la única llamada al modelo.",
  tryOnPhone: "Pruébalo en tu móvil",
  qrHint: (limit) => `Apunta la cámara · elige un cliente · ${limit} mensajes`,
  thinking: "Leyendo Atlas…",
  errorCode: "Este enlace no tiene un código de acceso válido. Escanea de nuevo el código QR del proyector.",
  errorLimit: "Se alcanzó el límite de mensajes de esta sesión.",
  errorGeneric: "Algo salió mal. Inténtalo de nuevo.",
  sources: "Fuentes",
};

export const MESSAGES: Record<Locale, Messages> = { en, "pt-BR": ptBR, es };

/** The browser's language when the screen offers it, else English. */
export function initialLocale(languages: readonly string[]): Locale {
  for (const language of languages) {
    if (language.toLowerCase().startsWith("pt")) return "pt-BR";
    if (language.toLowerCase().startsWith("es")) return "es";
    if (language.toLowerCase().startsWith("en")) return "en";
  }
  return "en";
}
