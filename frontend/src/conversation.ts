// One conversation with the agent: messages on screen, the last answer's steps and trace, limits.
import { useState } from "react";
import { api, ApiError, type Session } from "./api";
import { type Step, toSteps } from "./atlasIO";
import type { LastTurn } from "./graphTurn";
import type { Locale } from "./i18n";

export interface ChatMessage {
  from: "user" | "agent";
  text: string;
  route?: string;
}

export function useConversation(session: Session, locale: Locale) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [steps, setSteps] = useState<Step[]>([]);
  const [lastTurn, setLastTurn] = useState<LastTurn | null>(null);
  const [messagesLeft, setMessagesLeft] = useState(session.messages_left);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<"limit" | "generic" | null>(null);

  async function send(text: string) {
    setBusy(true);
    setError(null);
    setMessages((current) => [...current, { from: "user", text }]);
    try {
      const turn = await api.chat(session.session_id, text, locale);
      setMessages((current) => [...current, { from: "agent", text: turn.reply, route: turn.route }]);
      setSteps(toSteps(turn.trace));
      setLastTurn({ route: turn.route, trace: turn.trace, threadId: turn.thread_id });
      setMessagesLeft(turn.messages_left);
    } catch (failure) {
      setError(failure instanceof ApiError && failure.status === 429 ? "limit" : "generic");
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

  return { messages, steps, lastTurn, messagesLeft, busy, error, send, reset, transcribe };
}
export type Conversation = ReturnType<typeof useConversation>;
