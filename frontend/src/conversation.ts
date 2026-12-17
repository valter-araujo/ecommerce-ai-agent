// One conversation with the agent: messages on screen, the last answer's steps, the daily pause.
import { useState } from "react";
import { api, ApiError, type Session } from "./api";

/** The API refuses visitors with this detail once the demo's daily spend cap is reached (PUB-03). */
export const PAUSED_DETAIL = "daily_budget";

export type ConversationError = "paused" | "generic";

export function errorOf(failure: unknown): ConversationError {
  return failure instanceof ApiError && failure.status === 429 && failure.message === PAUSED_DETAIL ? "paused" : "generic";
}
import { type Step, toSteps } from "./atlasIO";
import type { Locale } from "./i18n";

export interface ChatMessage {
  from: "user" | "agent";
  text: string;
  route?: string;
}

export function useConversation(session: Session, locale: Locale) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [steps, setSteps] = useState<Step[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ConversationError | null>(null);

  async function send(text: string) {
    setBusy(true);
    setError(null);
    setMessages((current) => [...current, { from: "user", text }]);
    try {
      const turn = await api.chat(session.session_id, text, locale);
      setMessages((current) => [...current, { from: "agent", text: turn.reply, route: turn.route }]);
      setSteps(toSteps(turn.trace));
    } catch (failure) {
      setError(errorOf(failure));
    } finally {
      setBusy(false);
    }
  }

  function reset() {
    setMessages([]);
    setSteps([]);
  }

  // Voice input: only when the API can transcribe (see Session.voice).
  const transcribe = session.voice ? (audio: Blob) => api.voice(session.session_id, locale, audio) : null;

  return { messages, steps, busy, error, paused: error === "paused", send, reset, transcribe };
}
export type Conversation = ReturnType<typeof useConversation>;
