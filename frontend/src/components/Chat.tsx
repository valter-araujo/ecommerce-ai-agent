// The conversation and the message box. Same component on the phone and the projector.
import { type FormEvent, type ReactNode, useRef, useState } from "react";
import type { Conversation } from "../conversation";
import type { Suggestion } from "../demoStories";
import type { Messages } from "../i18n";
import { useStickToBottom } from "../stickToBottom";

const MESSAGE_MAX = 500; // same limit as the API

interface ChatProps {
  t: Messages;
  conversation: Conversation;
  placeholder: string;
  suggestions?: Suggestion[];
  /** Puts "Try:" before the chips (projector). */
  labelSuggestions?: boolean;
  /** Shown before the first message instead of the default hint (the projector shows the QR Code). */
  emptyState?: ReactNode;
}

export function Chat({ t, conversation, placeholder, suggestions = [], labelSuggestions = false, emptyState }: ChatProps) {
  const [draft, setDraft] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const { messages, busy, error, paused } = conversation;
  const list = useRef<HTMLDivElement>(null);
  const lastIsQuestion = messages.at(-1)?.from === "user";
  // Thinking and error bubbles count as items too, so the list follows them as well.
  useStickToBottom(list, messages.length + (busy ? 1 : 0) + (error ? 1 : 0), lastIsQuestion);

  function submit(event: FormEvent) {
    event.preventDefault();
    const text = draft.trim();
    if (!text || busy || paused) return;
    setDraft("");
    void conversation.send(text);
  }

  /** A suggestion fills the box, it never sends: the visitor reads or edits it first. */
  function fillWith(text: string) {
    setDraft(text);
    requestAnimationFrame(() => {
      input.current?.focus();
      input.current?.setSelectionRange(text.length, text.length);
    });
  }

  return (
    <>
      <div className="messages" aria-live="polite" ref={list}>
        {messages.length === 0 && !busy && (emptyState ?? <p className="chat-empty">{t.emptyChat}</p>)}
        {messages.map((message, index) => (
          <div key={index} className={`bubble ${message.from}`}>
            {message.text}
            {message.route && <span className="chip">{t.route(message.route)}</span>}
          </div>
        ))}
        {busy && <div className="bubble agent thinking">{t.thinking}</div>}
        {error === "generic" && <div className="bubble agent error">{t.errorGeneric}</div>}
      </div>
      {paused && <PausedNotice t={t} />}
      {!paused && suggestions.length > 0 && (
        <div className="suggestions" role="group" aria-label={t.examples}>
          {labelSuggestions && <span className="try">{t.tryAsking}</span>}
          {suggestions.map((suggestion) => (
            <button
              key={suggestion.text}
              type="button"
              aria-label={suggestion.text}
              onClick={() => fillWith(suggestion.text)}
            >
              {suggestion.label}
            </button>
          ))}
        </div>
      )}
      {!paused && (
        <form className="composer" onSubmit={submit}>
          <label htmlFor="message" className="visually-hidden">
            {placeholder}
          </label>
          <input
            id="message"
            ref={input}
            value={draft}
            maxLength={MESSAGE_MAX}
            placeholder={placeholder}
            autoComplete="off"
            onChange={(event) => setDraft(event.target.value)}
          />
          <button type="submit" aria-label={t.send} disabled={busy}>
            <svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M5 12h14" />
              <path d="M13 6l6 6-6 6" />
            </svg>
          </button>
        </form>
      )}
    </>
  );
}

/** Daily spend cap reached (PUB-03): the box gives way to a neutral notice; the projector keeps going. */
function PausedNotice({ t }: { t: Messages }) {
  return (
    <div role="status" className="notice">
      <strong>{t.pausedTitle}</strong>
      <p>{t.pausedBody}</p>
    </div>
  );
}
