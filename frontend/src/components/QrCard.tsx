// QR Code for the panel's phones: address with the customer access code, logo icon in the middle.
import QRCode from "qrcode";
import { useEffect, useState } from "react";
import { api } from "../api";
import type { Messages } from "../i18n";
import { iconUrl } from "./Logo";

const QR_SIZE = 200;

export function QrCard({ t, sessionId, limit }: { t: Messages; sessionId: string; limit: number }) {
  const [image, setImage] = useState<string | null>(null);
  useEffect(() => {
    api
      .qrUrl(sessionId)
      // High error correction keeps the code readable with the icon covering its center.
      .then((url) => QRCode.toDataURL(url, { errorCorrectionLevel: "H", margin: 2, width: QR_SIZE * 2 }))
      .then(setImage)
      .catch(() => setImage(null));
  }, [sessionId]);
  if (!image) return null;
  return (
    <div className="qr-card">
      <div className="qr" style={{ width: QR_SIZE, height: QR_SIZE }}>
        <img src={image} alt="QR Code" width={QR_SIZE} height={QR_SIZE} />
        <img className="qr-icon" src={iconUrl} alt="" />
      </div>
      <div>
        <strong>{t.tryOnPhone}</strong>
        <span>{t.qrHint(limit)}</span>
      </div>
    </div>
  );
}
