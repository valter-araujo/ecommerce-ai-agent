import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
// Support-agent mode on the projector: conversation beside the full Atlas I/O, and the QR Code.
import { useEffect, useState } from "react";
import { api } from "../api";
import { AtlasIO } from "../components/AtlasIO";
import { Chat } from "../components/Chat";
import { LanguageButton, ThemeButton } from "../components/Pickers";
import { Logo } from "../components/Logo";
import { QrButton } from "../components/QrButton";
import { useConversation } from "../conversation";
import { storyFor } from "../demoStories";
import { countryName, CUSTOMER_LIMIT } from "./Welcome";
export function Projector({ t, prefs, session: initial }) {
    const [session, setSession] = useState(initial);
    const [customers, setCustomers] = useState([]);
    const conversation = useConversation(session, prefs.locale);
    useEffect(() => {
        api.customers().then(setCustomers).catch(() => setCustomers([]));
    }, []);
    async function serve(customerId) {
        setSession(await api.switchCustomer(session.session_id, customerId));
        conversation.reset();
    }
    return (_jsxs("main", { className: "projector", children: [_jsxs("header", { className: "bar wide", children: [_jsxs("div", { className: "brand row", children: [_jsx(Logo, { theme: prefs.theme, height: 30 }), _jsx("span", { className: "tagline", children: t.agentTagline }), _jsx("span", { className: "mode", children: t.agentMode })] }), _jsxs("label", { className: "serving", children: [_jsx("span", { children: t.servingCustomer }), _jsx("select", { "aria-label": t.changeCustomer, value: session.customer.id, onChange: (event) => void serve(event.target.value), children: customers.map((customer) => (_jsxs("option", { value: customer.id, children: [customer.name ?? customer.id, " \u00B7 ", countryName(customer.country, prefs.locale), " (", customer.region, ")"] }, customer.id))) })] }), _jsxs("div", { className: "display-inline", role: "group", "aria-label": t.display, children: [_jsx(QrButton, { t: t, sessionId: session.session_id, limit: CUSTOMER_LIMIT }), _jsx(LanguageButton, { t: t, prefs: prefs }), _jsx(ThemeButton, { t: t, prefs: prefs, wide: true })] })] }), _jsxs("div", { className: "columns", children: [_jsx("section", { className: "conversation", "aria-label": "Conversation", children: _jsx(Chat, { t: t, conversation: conversation, placeholder: t.agentPlaceholder, limit: initial.messages_left, suggestions: storyFor(session.customer.id, prefs.locale)?.agentSuggestions, labelSuggestions: true, showCounter: false }) }), _jsx("aside", { children: _jsx(AtlasIO, { t: t, steps: conversation.steps, compact: false }) })] })] }));
}
