import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
// Customer mode on the phone: the conversation, the collapsed Atlas I/O and the display sheet.
import { useState } from "react";
import { AtlasIO } from "../components/AtlasIO";
import { Chat } from "../components/Chat";
import { DisplaySheet } from "../components/DisplaySheet";
import { Logo } from "../components/Logo";
import { useConversation } from "../conversation";
import { storyFor } from "../demoStories";
export function PhoneChat({ t, prefs, session, onChangeCustomer }) {
    const conversation = useConversation(session, prefs.locale);
    const [sheetOpen, setSheetOpen] = useState(false);
    const name = session.customer.name ?? session.customer.id;
    return (_jsxs("main", { className: "phone chat-screen", children: [_jsxs("header", { className: "bar", children: [_jsxs("div", { className: "brand", children: [_jsx(Logo, { theme: prefs.theme, height: 24 }), _jsx("span", { className: "tagline", children: t.customerTagline })] }), _jsxs("button", { type: "button", className: "pill", "aria-label": t.youAre(name), onClick: onChangeCustomer, children: [_jsx("strong", { children: name.split(" ")[0] }), _jsx("span", { className: "region", children: session.customer.region })] }), _jsx("button", { type: "button", className: "round", "aria-label": t.display, "aria-expanded": sheetOpen, onClick: () => setSheetOpen(!sheetOpen), children: _jsxs("svg", { "aria-hidden": "true", width: "20", height: "20", viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: "2", strokeLinecap: "round", children: [_jsx("path", { d: "M4 7h10M18 7h2M4 17h4M12 17h8" }), _jsx("circle", { cx: "16", cy: "7", r: "2" }), _jsx("circle", { cx: "10", cy: "17", r: "2" })] }) })] }), _jsx(Chat, { t: t, conversation: conversation, placeholder: t.customerPlaceholder, limit: session.messages_left, suggestions: storyFor(session.customer.id, prefs.locale)?.customerSuggestions }), conversation.steps.length > 0 && _jsx(AtlasIO, { t: t, steps: conversation.steps, compact: true }), sheetOpen && _jsx(DisplaySheet, { t: t, prefs: prefs, onClose: () => setSheetOpen(false) })] }));
}
