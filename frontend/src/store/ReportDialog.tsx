// «Relatar um problema com este produto»: seven reasons; an order problem goes to Mira, the others are written down.
import { useEffect, useRef, useState } from "react";
import { storeFeedback, type ReportReason, type Session } from "../api";
import type { Locale } from "../i18n";
import { Icon } from "./Icon";
import type { StoreText } from "./storeText";

const ORDER = "order";
const REASONS = [ORDER, "missing_info", "photos_mismatch", "price", "offensive", "unsafe", "other"] as const;
const MAX_TEXT = 500; // backend/copilot/store_feedback.py MAX_REPORT_CHARS

interface DialogProps {
  s: StoreText;
  session: Session;
  locale: Locale;
  productId: string;
  onAskMira: () => void;
  onClose: () => void;
}

export function ReportDialog({ s, session, locale, productId, onAskMira, onClose }: DialogProps) {
  const [reason, setReason] = useState("");
  const [text, setText] = useState("");
  const [state, setState] = useState<"editing" | "sending" | "sent" | "failed">("editing");
  const close = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    close.current?.focus();
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  function send() {
    setState("sending");
    storeFeedback
      .report(session.session_id, locale, productId, reason as ReportReason, text.trim())
      .then(() => setState("sent"))
      .catch(() => setState("failed"));
  }

  return (
    <>
      <div className="mira-scrim dim" aria-hidden="true" onClick={onClose} />
      <div className="report-dialog" role="dialog" aria-modal="true" aria-labelledby="report-title">
        <header>
          <h2 id="report-title">{s.reportTitle}</h2>
          <button ref={close} type="button" className="square ghost-x" aria-label={s.close} onClick={onClose}>
            <Icon name="x" />
          </button>
        </header>
        {state === "sent" ? (
          <p className="report-thanks" role="status">
            <Icon name="check" />
            {s.reportThanks}
          </p>
        ) : (
          <div className="report-body">
            <p className="muted">{s.reportIntro}</p>
            <label htmlFor="report-reason" className="label">
              {s.reportWhat} <em>*</em>
            </label>
            <select id="report-reason" value={reason} onChange={(e) => setReason(e.target.value)}>
              <option value="" disabled>
                {s.reportChoose}
              </option>
              {REASONS.map((value) => (
                <option key={value} value={value}>
                  {s.reportReasons[value]}
                </option>
              ))}
            </select>
            {reason === ORDER && (
              <div className="report-info">
                <Icon name="info" />
                <div>
                  <p>{s.reportOrderInfo}</p>
                  <button type="button" className="primary" onClick={onAskMira}>
                    <Icon name="message-circle" />
                    {s.talkToMira}
                  </button>
                </div>
              </div>
            )}
            {reason && reason !== ORDER && (
              <>
                <label htmlFor="report-text" className="label">
                  {s.reportProblem} <em>*</em>
                </label>
                <textarea id="report-text" rows={4} maxLength={MAX_TEXT} value={text} onChange={(e) => setText(e.target.value)} aria-describedby="report-hint" />
                <p id="report-hint" className="report-privacy">
                  <Icon name="info" size={16} />
                  {s.reportNoPersonal}
                </p>
                <div className="report-send">
                  <span className="muted small">{s.required}</span>
                  <button type="button" className="primary" disabled={!text.trim() || state === "sending"} onClick={send}>
                    {s.send}
                  </button>
                </div>
                {state === "failed" && <p className="store-note">{s.tryAgain}</p>}
              </>
            )}
          </div>
        )}
      </div>
    </>
  );
}
