import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
// QR Code for the panel's phones, behind an icon in the projector header so it does not take
// room from the conversation. The address carries the customer access code; logo icon in the middle.
import QRCode from "qrcode";
import { useEffect, useState } from "react";
import { api } from "../api";
import { iconUrl } from "./Logo";
const QR_SIZE = 280;
function useQrImage(sessionId) {
    const [image, setImage] = useState(null);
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
export function QrButton({ t, sessionId, limit }) {
    const image = useQrImage(sessionId);
    const [open, setOpen] = useState(false);
    useEffect(() => {
        if (!open)
            return;
        const closeOnEscape = (event) => event.key === "Escape" && setOpen(false);
        window.addEventListener("keydown", closeOnEscape);
        return () => window.removeEventListener("keydown", closeOnEscape);
    }, [open]);
    if (!image)
        return null;
    return (_jsxs("div", { className: "qr-anchor", children: [_jsx("button", { type: "button", className: "setting", "aria-label": t.showQr, title: t.showQr, "aria-expanded": open, onClick: () => setOpen(!open), children: _jsx("span", { className: "setting-face icon-only", children: _jsx(QrIcon, {}) }) }), open && (_jsxs("div", { role: "dialog", "aria-label": t.tryOnPhone, className: "qr-popover", children: [_jsxs("div", { className: "qr", style: { width: QR_SIZE, height: QR_SIZE }, children: [_jsx("img", { src: image, alt: "QR Code", width: QR_SIZE, height: QR_SIZE }), _jsx("img", { className: "qr-icon", src: iconUrl, alt: "" })] }), _jsx("strong", { children: t.tryOnPhone }), _jsx("span", { children: t.qrHint(limit) }), _jsx("button", { type: "button", className: "link-button", onClick: () => setOpen(false), children: t.close })] }))] }));
}
function QrIcon() {
    return (_jsxs("svg", { "aria-hidden": "true", width: "22", height: "22", viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: "2", strokeLinecap: "round", strokeLinejoin: "round", children: [_jsx("rect", { x: "3", y: "3", width: "7", height: "7", rx: "1" }), _jsx("rect", { x: "14", y: "3", width: "7", height: "7", rx: "1" }), _jsx("rect", { x: "3", y: "14", width: "7", height: "7", rx: "1" }), _jsx("path", { d: "M14 14h3v3M21 14v7h-4M14 21h.01" })] }));
}
