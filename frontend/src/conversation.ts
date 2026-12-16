// One conversation with the agent: messages on screen, the last answer's steps, limits.
import { useState } from "react";
import { api, ApiError, type Session } from "./api";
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
  }

  return { messages, steps, messagesLeft, busy, error, send, reset };
}
export type Conversation = ReturnType<typeof useConversation>;
