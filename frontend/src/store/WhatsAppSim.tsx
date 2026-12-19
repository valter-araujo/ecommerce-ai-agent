// Plan B for WhatsApp: the store opens a simulated WhatsApp chat beside the projector's Atlas I/O.
// Same agent, same visitor memory, nothing leaves the screen. Never the real app's look: only the
// button outside carries WhatsApp's logo, the chat itself is MyOnlineRetail's and says it is a simulation.
import { type ReactNode, type RefObject, useEffect, useRef, useState } from "react";
import type { Session } from "../api";
import { AtlasIO } from "../components/AtlasIO";
import { Chat } from "../components/Chat";
import { GraphButton } from "../components/GraphModal";
import { iconUrl, Logo } from "../components/Logo";
import { TurnPanel } from "../components/TurnPanel";
import { type ChatMessage, useConversation } from "../conversation";
import type { Suggestion } from "../demoStories";
import type { Locale, Messages } from "../i18n";
import type { ThemeName } from "../theme";
import { whatsAppPieces } from "../whatsappText";
import { Icon } from "./Icon";
import type { StoreText } from "./storeText";

interface SimProps {
  t: Messages;
  s: StoreText;
  session: Session;
  locale: Locale;
  theme: ThemeName;
  suggestions: Suggestion[];
  onClose: () => void;
}

export function WhatsAppSim({ t, s, session, locale, theme, suggestions, onClose }: SimProps) {
  const w = s.whatsapp;
  const conversation = useConversation(session, locale, "whatsapp_sim");
  const [journeyOpen, setJourneyOpen] = useState(false); // phone only: the journey is a drawer
  const dialog = useRef<HTMLDivElement>(null);
  const journeyOpener = useRef<HTMLButtonElement>(null);
  const journeyCloser = useRef<HTMLButtonElement>(null);
  const name = session.customer.name ?? session.customer.id;
  const [openedAt] = useState(() => Date.now());
  const question = conversation.lastTurn && !conversation.busy ? lastQuestion(conversation.messages) : null;
  useEscapeClosesTopLayer(journeyOpen ? closeJourney : onClose);
  useFocusStaysInside(dialog);
  useEffect(() => focusMessageBox(), []);

  function openJourney() {
    setJourneyOpen(true);
    requestAnimationFrame(() => journeyCloser.current?.focus());
  }

  function closeJourney() {
    setJourneyOpen(false);
    requestAnimationFrame(() => journeyOpener.current?.focus());
  }

  return (
    <>
      <div className="wa-scrim" aria-hidden="true" onClick={onClose} />
      <div ref={dialog} className="wa-sim" role="dialog" aria-modal="true" aria-labelledby="wa-title">
        <header className="wa-top">
          <Logo theme={theme} height={24} />
          <div className="wa-title">
            <h2 id="wa-title">{w.title}</h2>
            <p>{w.subtitle}</p>
          </div>
          <span className="wa-badge">{w.badge}</span>
          <button type="button" className="wa-back" onClick={onClose}>
            <Icon name="chevron-left" size={18} />
            {w.backToStore}
          </button>
        </header>
        <div className="wa-body">
          <section className="wa-stage" aria-label={w.title}>
            {/* Option C (19/12): a realistic phone, metal rim and side buttons, phone-shaped (about 9:19.5). */}
            <div className="wa-frame">
            <span className="wa-key wa-key-action" aria-hidden="true" />
            <span className="wa-key wa-key-up" aria-hidden="true" />
            <span className="wa-key wa-key-down" aria-hidden="true" />
            <span className="wa-key wa-key-side" aria-hidden="true" />
            <div className="wa-device">
              <span className="wa-glass" aria-hidden="true" />
              <StatusBar locale={locale} />
              <div className="wa-head">
                <button type="button" className="wa-head-back" aria-label={w.backToStore} onClick={onClose}>
                  <Icon name="chevron-left" />
                </button>
                <img className="wa-avatar" src={iconUrl} alt="" />
                <div className="wa-who">
                  <b>MyOnlineRetail</b>
                  <span>{w.online}</span>
                </div>
                <button ref={journeyOpener} type="button" className="wa-journey-open" aria-expanded={journeyOpen} aria-label={w.journey} onClick={openJourney}>
                  {w.journeyShort}
                </button>
              </div>
              <Chat
                t={t}
                conversation={conversation}
                placeholder={w.message}
                suggestions={suggestions}
                head={
                  <>
                    <p className="wa-system">
                      <b>{w.strip}</b> · {w.stripNote}
                    </p>
                    <div className="bubble agent">
                      {w.hello(name.split(" ")[0])}
                      <Stamp locale={locale} at={openedAt} />
                    </div>
                  </>
                }
                stamp={(message) => <Stamp locale={locale} at={message.at} sent={message.from === "user"} />}
                formatText={asWhatsApp}
                showRoutes={false}
              />
            </div>
            </div>
            <p className="wa-note">{w.sameCustomer(name, session.customer.id)}</p>
          </section>
          {journeyOpen && <div className="wa-drawer-scrim" aria-hidden="true" onClick={closeJourney} />}
          <aside className={journeyOpen ? "wa-journey open" : "wa-journey"} aria-label={w.journey}>
            <div className="wa-journey-top">
              <h3>{w.journey}</h3>
              <GraphButton t={t} turn={conversation.lastTurn} channel="whatsapp" />
              <button ref={journeyCloser} type="button" className="wa-journey-close" onClick={closeJourney}>
                {s.close}
              </button>
            </div>
            <span className="wa-channel">{w.channelChip}</span>
            {question && <p className="wa-answer-to">{w.answerTo(question)}</p>}
            <div className="wa-turn-wide">
              <TurnPanel t={t} turn={conversation.lastTurn} />
            </div>
            <div className="wa-turn-compact">
              <AtlasIO t={t} steps={conversation.steps} />
            </div>
          </aside>
        </div>
      </div>
    </>
  );
}

const QUESTION_SHOWN_CHARS = 60;

/** The phone's top line on the computer: the time now, signal and battery. Hidden on a real phone. */
function StatusBar({ locale }: { locale: Locale }) {
  return (
    <div className="wa-status" aria-hidden="true">
      <span>{clock(locale, Date.now())}</span>
      <span className="wa-island" />
      <span className="wa-status-icons">
        <span className="wa-bars">
          <i />
          <i />
          <i />
          <i />
        </span>
        <span className="wa-battery">
          <i />
        </span>
      </span>
    </div>
  );
}

/** Time at the end of a bubble, with two ticks on what the shopper sent. */
function Stamp({ locale, at, sent = false }: { locale: Locale; at?: number; sent?: boolean }) {
  if (!at) return null;
  return (
    <span className="wa-stamp">
      {clock(locale, at)}
      {sent && <span className="wa-ticks" aria-hidden="true">✓✓</span>}
    </span>
  );
}

function clock(locale: Locale, at: number): string {
  return new Intl.DateTimeFormat(locale, { hour: "2-digit", minute: "2-digit" }).format(at);
}

/** The question the journey answers, cut to one line. */
function lastQuestion(messages: ChatMessage[]): string | null {
  const text = [...messages].reverse().find((message) => message.from === "user")?.text;
  if (!text) return null;
  return text.length > QUESTION_SHOWN_CHARS ? `${text.slice(0, QUESTION_SHOWN_CHARS - 1)}…` : text;
}

/** Tab and Shift+Tab cycle inside the pop-up: the store behind it is out of reach while it is open. */
function useFocusStaysInside(container: RefObject<HTMLElement | null>) {
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key !== "Tab" || !container.current) return;
      const focusable = [...container.current.querySelectorAll<HTMLElement>("button, textarea, [href], input")].filter(
        (element) => !element.hasAttribute("disabled") && element.offsetParent !== null,
      );
      const first = focusable[0];
      const last = focusable.at(-1);
      if (!first || !last) return;
      const outside = !container.current.contains(document.activeElement);
      if (event.shiftKey && (document.activeElement === first || outside)) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && (document.activeElement === last || outside)) {
        event.preventDefault();
        first.focus();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [container]);
}

function asWhatsApp(text: string): ReactNode {
  return whatsAppPieces(text).map((piece, index) => (piece.bold ? <b key={index}>{piece.text}</b> : piece.text));
}

/** Esc closes only the top layer: the graph dialog handles its own Esc, then the drawer, then the pop-up. */
function useEscapeClosesTopLayer(close: () => void) {
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      const anotherDialogOnTop = document.querySelectorAll('[role="dialog"]').length > 1;
      if (event.key === "Escape" && !anotherDialogOnTop) close();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [close]);
}

function focusMessageBox() {
  requestAnimationFrame(() => document.querySelector<HTMLTextAreaElement>(".wa-device textarea")?.focus());
}
