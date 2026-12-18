// «Avise-me quando chegar»: in place of the buy button when the chosen variant is sold out in the region.
import { useState } from "react";
import { storeFeedback, type NoticeChannel, type RestockNotice as Notice, type Session } from "../api";
import type { Locale } from "../i18n";
import { Icon } from "./Icon";
import { sizeLabel } from "./storeLogic";
import type { StoreText } from "./storeText";

interface NoticeProps {
  s: StoreText;
  session: Session;
  locale: Locale;
  product: { id: string; name: string };
  color: string;
  size: string | null;
  place: string;
  /** The shopper's notice for this color and size, if they asked before. */
  notice: Notice | null;
  onNotice: (notice: Notice | null) => void;
  /** A visitor signs in first; a missing size is asked on the page. */
  signedInOr: (action: () => void) => void;
  askForSize: () => void;
}

export function RestockNotice({ s, session, locale, product, color, size, place, notice, onNotice, signedInOr, askForSize }: NoticeProps) {
  const [channel, setChannel] = useState<NoticeChannel>("mira");
  const [phone, setPhone] = useState("");
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const whatsappReady = channel === "mira" || (phone.replace(/\D/g, "").length >= 10 && consent);

  function ask() {
    if (!size) return askForSize();
    signedInOr(() => {
      setBusy(true);
      setFailed(false);
      storeFeedback
        .notify(session.session_id, locale, { product_id: product.id, color, size }, channel, channel === "whatsapp" ? phone : undefined)
        .then(onNotice)
        .catch(() => setFailed(true))
        .finally(() => setBusy(false));
    });
  }

  function cancel() {
    if (!notice) return;
    storeFeedback
      .cancel(session.session_id, notice.sku, locale)
      .then(() => onNotice(null))
      .catch(() => setFailed(true));
  }

  if (notice) {
    const where = notice.channel === "whatsapp" ? s.onWhatsApp : s.onMira;
    return (
      <div className="restock-saved" role="status">
        <Icon name="check" />
        <div>
          <p>
            <b>{s.noticeSaved}</b> {s.notifySaved(where, product.name, sizeLabel(notice.size, s), place)}
          </p>
          <button type="button" className="link-button" onClick={cancel}>
            {s.cancelNotice}
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="restock" id="restock">
      <span className="label">{s.howToNotify}</span>
      <div className="restock-channels" role="radiogroup" aria-label={s.howToNotify}>
        {(["mira", "whatsapp"] as const).map((value) => (
          <button key={value} type="button" role="radio" aria-checked={channel === value} className={channel === value ? "on" : ""} onClick={() => setChannel(value)}>
            <Icon name={value === "mira" ? "sparkles" : "message-circle"} size={18} />
            {value === "mira" ? s.channelMira : s.channelWhatsApp}
          </button>
        ))}
      </div>
      {channel === "whatsapp" ? (
        <div className="restock-whatsapp">
          <label>
            {s.whatsappNumber}
            <input type="tel" inputMode="tel" autoComplete="tel" value={phone} onChange={(e) => setPhone(e.target.value)} />
          </label>
          <label className="consent">
            <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
            {s.whatsappConsent}
          </label>
        </div>
      ) : (
        <p className="muted small">{s.whatsappHint}</p>
      )}
      <button type="button" className="primary notify-button" disabled={busy || !whatsappReady} onClick={ask}>
        <Icon name="bell" />
        {s.notifyWhenBack}
      </button>
      <p className="muted small">{s.demoNoMessage}</p>
      {failed && <p className="store-note">{s.tryAgain}</p>}
    </div>
  );
}
