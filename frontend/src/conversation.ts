// One conversation with the agent: messages on screen, the last answer's steps and trace, the daily pause.
import { useState } from "react";
import { api, ApiError, type Channel, type Session } from "./api";

/** The API refuses visitors with this detail once the demo's daily spend cap is reached (PUB-03). */
export const PAUSED_DETAIL = "daily_budget";

export type ConversationError = "paused" | "generic";

export function errorOf(failure: unknown): ConversationError {
  return failure instanceof ApiError && failure.status === 429 && failure.message === PAUSED_DETAIL ? "paused" : "generic";
}
import { type Step, toSteps } from "./atlasIO";
import type { LastTurn } from "./graphTurn";
import type { Locale } from "./i18n";

export interface ChatMessage {
  from: "user" | "agent";
  text: string;
  route?: string;
  turn?: LastTurn; // the path this answer took, for "See the path" beside it
  at?: number; // when it was sent (ms), for the simulated WhatsApp's time under each bubble
}

export function useConversation(session: Session, locale: Locale, channel: Channel = "web") {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [steps, setSteps] = useState<Step[]>([]);
  const [lastTurn, setLastTurn] = useState<LastTurn | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ConversationError | null>(null);

  async function send(text: string) {
    setBusy(true);
    setError(null);
    setMessages((current) => [...current, { from: "user", text, at: Date.now() }]);
    try {
      const turn = await api.chat(session.session_id, text, locale, channel);
      const path: LastTurn = { route: turn.route, trace: turn.trace, threadId: turn.thread_id };
      setMessages((current) => [...current, { from: "agent", text: turn.reply, route: turn.route, turn: path, at: Date.now() }]);
      setSteps(toSteps(turn.trace));
      setLastTurn(path);
    } catch (failure) {
      setError(errorOf(failure));
    } finally {
      setBusy(false);
    }
  }

  function reset() {
    setMessages([]);
    setSteps([]);
    setLastTurn(null);
  }

  // Voice input: only when the API can transcribe (see Session.voice).
  const transcribe = session.voice ? (audio: Blob) => api.voice(session.session_id, locale, audio) : null;

  return { messages, steps, lastTurn, busy, error, paused: error === "paused", send, reset, transcribe };
}
export type Conversation = ReturnType<typeof useConversation>;
