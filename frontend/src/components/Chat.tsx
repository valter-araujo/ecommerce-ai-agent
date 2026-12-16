// The conversation and the message box. Same component on the phone and the projector.
import { type FormEvent, useState } from "react";
import type { Conversation } from "../conversation";
import type { Messages } from "../i18n";

const MESSAGE_MAX = 500; // same limit as the API
const WARN_WHEN_LEFT = 2;

interface ChatProps {
  t: Messages;
  conversation: Conversation;
  placeholder: string;
  limit: number;
}

export function Chat({ t, conversation, placeholder, limit }: ChatProps) {
  const [draft, setDraft] = useState("");
  const { messages, busy, error, messagesLeft } = conversation;
  const used = limit - messagesLeft;

  function submit(event: FormEvent) {
    event.preventDefault();
    const text = draft.trim();
    if (!text || busy || messagesLeft <= 0) return;
    setDraft("");
    void conversation.send(text);
  }

  return (
    <>
      <div className="messages" aria-live="polite">
        {messages.map((message, index) => (
          <div key={index} className={`bubble ${message.from}`}>
            {message.text}
            {message.route && <span className="chip">route: {message.route}</span>}
          </div>
        ))}
        {busy && <div className="bubble agent thinking">{t.thinking}</div>}
        {error && <div className="bubble agent error">{error === "limit" ? t.errorLimit : t.errorGeneric}</div>}
      </div>
      <p className={messagesLeft <= WARN_WHEN_LEFT ? "counter warn" : "counter"}>
        {messagesLeft <= WARN_WHEN_LEFT ? t.lastMessages(messagesLeft) : t.counter(used, limit)}
      </p>
      <form className="composer" onSubmit={submit}>
        <label htmlFor="message" className="visually-hidden">
          {placeholder}
        </label>
        <input
          id="message"
          value={draft}
          maxLength={MESSAGE_MAX}
          placeholder={placeholder}
          autoComplete="off"
          onChange={(event) => setDraft(event.target.value)}
        />
        <button type="submit" aria-label={t.send} disabled={busy || messagesLeft <= 0}>
          <svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M5 12h14" />
            <path d="M13 6l6 6-6 6" />
          </svg>
        </button>
      </form>
    </>
  );
}
