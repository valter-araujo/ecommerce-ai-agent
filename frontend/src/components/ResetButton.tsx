// Projector only (support agent): puts the store back as the demo script expects.
// Asks first, with the number of live purchases that will be deleted; Cancel has the focus.
import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { resetNotice } from "../demoReset";
import type { Messages } from "../i18n";

const NOTICE_MS = 8_000;

export function ResetButton({ t, sessionId, onReset }: { t: Messages; sessionId: string; onReset: () => void }) {
  const [livePurchases, setLivePurchases] = useState<number | null>(null); // null: dialog closed
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const cancel = useRef<HTMLButtonElement>(null);
  const opener = useRef<HTMLButtonElement>(null);
  const open = livePurchases !== null;

  useEffect(() => {
    if (!open) return;
    cancel.current?.focus();
    const closeOnEscape = (event: KeyboardEvent) => event.key === "Escape" && close();
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [open]);

  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => setNotice(null), NOTICE_MS);
    return () => clearTimeout(timer);
  }, [notice]);

  function close() {
    setLivePurchases(null);
    opener.current?.focus();
  }

  async function ask() {
    try {
      setLivePurchases(await api.resetPreview(sessionId));
    } catch (failure) {
      setNotice(resetNotice(t, failure));
    }
  }

  async function confirm() {
    setBusy(true);
    try {
      const result = await api.resetDemo(sessionId);
      onReset();
      setNotice(resetNotice(t, result));
    } catch (failure) {
      setNotice(resetNotice(t, failure));
    } finally {
      setBusy(false);
      close();
    }
  }

  return (
    <>
      <button ref={opener} type="button" className="setting" aria-label={t.resetDemo} title={t.resetDemo} onClick={() => void ask()}>
        <span className="setting-face">
          <ResetIcon />
          <span className="setting-label">{t.resetDemo}</span>
        </span>
      </button>
      {open && (
        <div className="scrim" onClick={close}>
          <div role="dialog" aria-modal="true" aria-labelledby="reset-title" className="reset-dialog" onClick={(event) => event.stopPropagation()}>
            <h2 id="reset-title">{t.resetTitle}</h2>
            <p className="muted">{t.resetWhen}</p>
            <ul>
              <li>
                <strong>{t.resetPurchases(livePurchases)}</strong>
              </li>
              <li>{t.resetStock}</li>
              <li>{t.resetDemoOrder}</li>
              <li className="muted">{t.resetKeeps}</li>
            </ul>
            <div className="dialog-actions">
              <button ref={cancel} type="button" className="dialog-button" onClick={close}>
                {t.cancel}
              </button>
              <button type="button" className="dialog-button write" disabled={busy} onClick={() => void confirm()}>
                {t.resetDemo}
              </button>
            </div>
          </div>
        </div>
      )}
      {notice && (
        <div role="status" className="reset-notice">
          {notice}
        </div>
      )}
    </>
  );
}

function ResetIcon() {
  return (
    <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M3 12a9 9 0 1 0 3-6.7" />
      <path d="M3 4v5h5" />
    </svg>
  );
}
