import { jsx as _jsx, jsxs as _jsxs, Fragment as _Fragment } from "react/jsx-runtime";
// Customer mode, first screen: the visitor picks which synthetic customer they are.
import { useEffect, useState } from "react";
import { api } from "../api";
import { Logo } from "../components/Logo";
import { LanguageButton, ThemeButton } from "../components/Pickers";
import { storyFor } from "../demoStories";
export const CUSTOMER_LIMIT = 20; // same as roles.MESSAGES_PER_SESSION in the API
// Short names where the full one would not fit on a phone card.
const SHORT_COUNTRY = { US: { "pt-BR": "EUA", en: "USA", es: "EE. UU." } };
/** "ES" -> "Spain" / "Espanha" / "España", in the screen's language. */
export function countryName(code, locale) {
    if (!code)
        return null;
    return SHORT_COUNTRY[code]?.[locale] ?? new Intl.DisplayNames([locale], { type: "region" }).of(code) ?? code;
}
export function Welcome({ t, prefs, onStart, needsCode, error }) {
    const [customers, setCustomers] = useState([]);
    const [picked, setPicked] = useState(null);
    useEffect(() => {
        api
            .customers()
            .then((cards) => {
            setCustomers(cards);
            setPicked((current) => current ?? cards[0]?.id ?? null); // the first card (Brazil) starts selected
        })
            .catch(() => setCustomers([]));
    }, []);
    const pickedName = customers.find((customer) => customer.id === picked)?.name ?? picked ?? "";
    return (_jsxs("main", { className: "phone welcome", children: [_jsxs("div", { className: "welcome-top", children: [_jsx(Logo, { theme: prefs.theme, height: 24 }), _jsxs("div", { className: "settings", role: "group", "aria-label": t.display, children: [_jsx(LanguageButton, { t: t, prefs: prefs }), _jsx(ThemeButton, { t: t, prefs: prefs })] })] }), _jsxs("div", { className: "welcome-intro", children: [_jsx("h1", { children: t.welcomeTitle }), _jsx("p", { children: t.welcomeText })] }), error && _jsx("p", { className: "error-box", children: error }), _jsx("ul", { "aria-label": t.customers, className: "customers", children: customers.map((customer) => {
                    const story = storyFor(customer.id, prefs.locale);
                    const country = countryName(customer.country, prefs.locale);
                    return (_jsx("li", { children: _jsxs("button", { type: "button", "aria-pressed": customer.id === picked, onClick: () => setPicked(customer.id), children: [_jsx("span", { className: "region", children: customer.region }), _jsxs("span", { className: "who", children: [_jsx("strong", { children: customer.name ?? customer.id }), story && _jsxs("span", { className: "ask", children: ["\u201C", story.ask, "\u201D"] }), _jsxs("span", { className: "meta", children: [country, story && (_jsxs(_Fragment, { children: [" · ", _jsx("span", { className: "order", children: story.order }), " ", story.status] }))] })] })] }) }, customer.id));
                }) }), _jsx("div", { className: "spacer" }), _jsx("p", { className: "fine-print", children: t.footer(CUSTOMER_LIMIT) }), needsCode ? (_jsxs("p", { role: "status", className: "code-hint", children: [_jsx(QrHintIcon, {}), _jsx("span", { children: t.errorCode })] })) : (_jsxs("button", { type: "button", className: "primary", disabled: !picked, onClick: () => picked && onStart(picked), children: [t.startAs, " ", pickedName] }))] }));
}
function QrHintIcon() {
    return (_jsxs("svg", { "aria-hidden": "true", width: "22", height: "22", viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: "2", strokeLinecap: "round", strokeLinejoin: "round", children: [_jsx("rect", { x: "3", y: "3", width: "7", height: "7", rx: "1" }), _jsx("rect", { x: "14", y: "3", width: "7", height: "7", rx: "1" }), _jsx("rect", { x: "3", y: "14", width: "7", height: "7", rx: "1" }), _jsx("path", { d: "M14 14h3v3M21 14v7h-4M14 21h.01" })] }));
}
