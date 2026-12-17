import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { LanguagePicker, ThemeButton } from "./Pickers";
export function DisplaySheet({ t, prefs, onClose }) {
    return (_jsxs("div", { role: "dialog", "aria-modal": "true", "aria-label": t.display, className: "sheet", children: [_jsxs("div", { className: "sheet-head", children: [_jsx("h2", { children: t.display }), _jsx("button", { type: "button", className: "link-button", onClick: onClose, children: t.done })] }), _jsxs("fieldset", { children: [_jsx("legend", { children: t.language }), _jsx(LanguagePicker, { prefs: prefs })] }), _jsx("div", { className: "sheet-theme", children: _jsx(ThemeButton, { t: t, prefs: prefs, named: true }) })] }));
}
