// QR Code for the panel's phones, behind an icon in the projector header so it does not take
// room from the conversation. The address carries the customer access code; logo icon in the middle.
import QRCode from "qrcode";
import { useEffect, useState } from "react";
import { api } from "../api";
import type { Messages } from "../i18n";
import { iconUrl } from "./Logo";

const QR_SIZE = 280;

function useQrImage(sessionId: string): string | null {
  const [image, setImage] = useState<string | null>(null);
  useEffect(() => {
    api
      .qrUrl(sessionId)
      // High error correction keeps the code readable with the icon covering its center.
      .then((url) => QRCode.toDataURL(url, { errorCorrectionLevel: "H", margin: 2, width: QR_SIZE * 2 }))
      .then(setImage)
      .catch(() => setImage(null));
  }, [sessionId]);
  return image;
}

export function QrButton({ t, sessionId, limit }: { t: Messages; sessionId: string; limit: number }) {
  const image = useQrImage(sessionId);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    if (!open) return;
    const closeOnEscape = (event: KeyboardEvent) => event.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [open]);
  if (!image) return null;

  return (
    <div className="qr-anchor">
      <button type="button" className="setting" aria-label={t.showQr} title={t.showQr} aria-expanded={open} onClick={() => setOpen(!open)}>
        <span className="setting-face icon-only">
          <QrIcon />
        </span>
      </button>
      {open && (
        <div role="dialog" aria-label={t.tryOnPhone} className="qr-popover">
          <QrImage image={image} size={QR_SIZE} />
          <strong>{t.tryOnPhone}</strong>
          <span>{t.qrHint(limit)}</span>
          <button type="button" className="link-button" onClick={() => setOpen(false)}>
            {t.close}
          </button>
        </div>
      )}
    </div>
  );
}

/**
 * The QR Code in the middle of the projector's empty conversation, so the panel can scan it
 * without anyone opening the header icon. It leaves when the first question is sent.
 */
export function QrStage({ t, sessionId, limit }: { t: Messages; sessionId: string; limit: number }) {
  const image = useQrImage(sessionId);
  return (
    <div className="qr-stage">
      {image && <QrImage image={image} />}
      <strong>{t.tryOnPhone}</strong>
      <span>{t.qrHint(limit)}</span>
    </div>
  );
}

/** Without a size the QR follows the CSS (the stage grows with the screen height). */
function QrImage({ image, size }: { image: string; size?: number }) {
  return (
    <div className="qr" style={size ? { width: size, height: size } : undefined}>
      <img src={image} alt="QR Code" width={size} height={size} />
      <img className="qr-icon" src={iconUrl} alt="" />
    </div>
  );
}

function QrIcon() {
  return (
    <svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <rect x="3" y="3" width="7" height="7" rx="1" />
      <rect x="14" y="3" width="7" height="7" rx="1" />
      <rect x="3" y="14" width="7" height="7" rx="1" />
      <path d="M14 14h3v3M21 14v7h-4M14 21h.01" />
    </svg>
  );
}
