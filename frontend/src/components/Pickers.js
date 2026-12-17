import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
// Language and theme. Header buttons (welcome, projector) of one size, each tap moves to the next
// choice; the phone's display sheet keeps the language as a row of three.
import { LOCALE_LABEL, LOCALE_NAME, LOCALES } from "../i18n";
import { Segmented } from "./Segmented";
const THEME_ORDER = ["system", "light", "dark"];
function next(list, current) {
    return list[(list.indexOf(current) + 1) % list.length];
}
/** "Dark", or "System (dark)" so the visitor sees which theme is in effect. */
export function themeLabel(t, prefs) {
    return prefs.themeChoice === "system" ? t.systemNow(t[prefs.theme].toLowerCase()) : t[prefs.themeChoice];
}
export function LanguageButton({ t, prefs, named = false }) {
    const upcoming = next(LOCALES, prefs.locale);
    return (_jsx("button", { type: "button", className: "setting", "aria-label": t.switchTo(t.language, LOCALE_NAME[prefs.locale], LOCALE_NAME[upcoming]), onClick: () => prefs.setLocale(upcoming), children: _jsxs("span", { className: "setting-face", children: [_jsx(GlobeIcon, {}), named && _jsx("span", { className: "setting-name", children: t.language }), _jsx("span", { className: "setting-value", children: LOCALE_LABEL[prefs.locale] })] }) }));
}
export function ThemeButton({ t, prefs, named = false, wide = named }) {
    const upcoming = next(THEME_ORDER, prefs.themeChoice);
    return (_jsx("button", { type: "button", className: "setting", "aria-label": t.switchTo(t.theme, themeLabel(t, prefs), t[upcoming]), onClick: () => prefs.setThemeChoice(upcoming), children: _jsxs("span", { className: "setting-face", children: [_jsx(ThemeIcon, { choice: prefs.themeChoice }), named && _jsx("span", { className: "setting-name", children: t.theme }), _jsx("span", { className: "setting-value", children: wide ? themeLabel(t, prefs) : t[prefs.themeChoice] })] }) }));
}
export function LanguagePicker({ prefs }) {
    return (_jsx(Segmented, { options: LOCALES.map((value) => ({ value, label: LOCALE_LABEL[value] })), value: prefs.locale, onChange: prefs.setLocale }));
}
const ICON = { width: 16, height: 16, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 2 };
function GlobeIcon() {
    return (_jsxs("svg", { "aria-hidden": "true", ...ICON, strokeLinecap: "round", strokeLinejoin: "round", children: [_jsx("circle", { cx: "12", cy: "12", r: "9" }), _jsx("path", { d: "M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18" })] }));
}
function ThemeIcon({ choice }) {
    if (choice === "light") {
        return (_jsxs("svg", { "aria-hidden": "true", ...ICON, strokeLinecap: "round", children: [_jsx("circle", { cx: "12", cy: "12", r: "4" }), _jsx("path", { d: "M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" })] }));
    }
    if (choice === "dark") {
        return (_jsx("svg", { "aria-hidden": "true", ...ICON, strokeLinecap: "round", strokeLinejoin: "round", children: _jsx("path", { d: "M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" }) }));
    }
    return (_jsxs("svg", { "aria-hidden": "true", ...ICON, strokeLinecap: "round", strokeLinejoin: "round", children: [_jsx("rect", { x: "3", y: "4", width: "18", height: "12", rx: "2" }), _jsx("path", { d: "M8 20h8M12 16v4" })] }));
}
