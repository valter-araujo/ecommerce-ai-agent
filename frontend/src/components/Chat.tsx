// The conversation and the message box. Same component on the phone, the projector and Mira in the store.
import { type FormEvent, type KeyboardEvent, type ReactNode, useLayoutEffect, useRef, useState } from "react";
import type { Conversation } from "../conversation";
import type { Suggestion } from "../demoStories";
import type { Messages } from "../i18n";
import { useStickToBottom } from "../stickToBottom";
import { appendTranscript, useVoiceInput, voiceSupported } from "../voice";
import { MicButton, RecordingBar, VoiceNotice } from "./Voice";

const MESSAGE_MAX = 500; // same limit as the API
const WARN_WHEN_LEFT = 2;
const BOX_MAX_LINES = 3; // the box grows with a dictated question, then scrolls

interface ChatProps {
  t: Messages;
  conversation: Conversation;
  placeholder: string;
  limit: number;
  suggestions?: Suggestion[];
  /** Puts "Try:" before the chips (projector). */
  labelSuggestions?: boolean;
  /** The message counter is the visitor's limit; the support agent on the projector does not need it. */
  showCounter?: boolean;
  /** Shown before the first message instead of the default hint (the projector shows the QR Code). */
  emptyState?: ReactNode;
}

export function Chat({ t, conversation, placeholder, limit, suggestions = [], labelSuggestions = false, showCounter = true, emptyState }: ChatProps) {
  const [draft, setDraft] = useState("");
  const input = useRef<HTMLTextAreaElement>(null);
  const { messages, busy, error, messagesLeft } = conversation;
  const used = limit - messagesLeft;
  const list = useRef<HTMLDivElement>(null);
  const lastIsQuestion = messages.at(-1)?.from === "user";
  // Thinking and error bubbles count as items too, so the list follows them as well.
  useStickToBottom(list, messages.length + (busy ? 1 : 0) + (error ? 1 : 0), lastIsQuestion);
  const voice = useVoiceInput(conversation.transcribe, (spoken) => {
    setDraft((current) => appendTranscript(current, spoken).slice(0, MESSAGE_MAX));
    if (!touchScreen()) requestAnimationFrame(() => focusEnd(input.current));
  });
  const showMic = conversation.transcribe !== null && voiceSupported();
  useLayoutEffect(() => fitToText(input.current), [draft]);

  /** Enter sends, Shift+Enter breaks the line (and an IME composing a word keeps its Enter). */
  function sendOnEnter(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) submit(event);
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    const text = draft.trim();
    if (!text || busy || messagesLeft <= 0 || !voice.allowsSend()) return;
    setDraft("");
    voice.clear();
    void conversation.send(text);
  }

  /** A suggestion fills the box, it never sends: the visitor reads or edits it first. */
  function fillWith(text: string) {
    setDraft(text);
    requestAnimationFrame(() => focusEnd(input.current));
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
        {error && <div className="bubble agent error">{error === "limit" ? t.errorLimit : t.errorGeneric}</div>}
      </div>
      {showCounter && (
        <p className={messagesLeft <= WARN_WHEN_LEFT ? "counter warn" : "counter"}>
          {messagesLeft <= WARN_WHEN_LEFT ? t.lastMessages(messagesLeft) : t.counter(used, limit)}
        </p>
      )}
      {suggestions.length > 0 && (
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
      {showMic && <VoiceNotice t={t} voice={voice} />}
      <form className="composer" onSubmit={submit}>
        {voice.status === "recording" ? (
          <RecordingBar t={t} voice={voice} />
        ) : (
          <>
            <label htmlFor="message" className="visually-hidden">
              {placeholder}
            </label>
            <textarea
              id="message"
              rows={1}
              ref={input}
              value={draft}
              maxLength={MESSAGE_MAX}
              placeholder={voice.status === "transcribing" ? t.voiceTranscribing : placeholder}
              readOnly={voice.status === "transcribing"}
              autoComplete="off"
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={sendOnEnter}
            />
            {showMic && <MicButton t={t} voice={voice} disabled={messagesLeft <= 0} />}
          </>
        )}
        <button type="submit" aria-label={t.send} disabled={busy || messagesLeft <= 0 || voice.busy}>
          <svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M5 12h14" />
            <path d="M13 6l6 6-6 6" />
          </svg>
        </button>
      </form>
    </>
  );
}

/** Phones open the keyboard on focus, which would cover Send: there the text arrives without focus. */
function touchScreen(): boolean {
  return window.matchMedia("(pointer: coarse)").matches;
}

function focusEnd(field: HTMLTextAreaElement | null) {
  field?.focus();
  field?.setSelectionRange(field.value.length, field.value.length);
}

/** Height that fits the text, up to BOX_MAX_LINES lines. */
function fitToText(box: HTMLTextAreaElement | null) {
  if (!box) return;
  const lineHeight = parseFloat(getComputedStyle(box).lineHeight) || 20;
  box.style.height = "auto";
  box.style.height = `${Math.min(box.scrollHeight, lineHeight * BOX_MAX_LINES + 24)}px`;
}
