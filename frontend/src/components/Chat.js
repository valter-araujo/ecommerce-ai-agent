import { jsx as _jsx, jsxs as _jsxs, Fragment as _Fragment } from "react/jsx-runtime";
// The conversation and the message box. Same component on the phone and the projector.
import { useRef, useState } from "react";
import { useStickToBottom } from "../stickToBottom";
const MESSAGE_MAX = 500; // same limit as the API
const WARN_WHEN_LEFT = 2;
export function Chat({ t, conversation, placeholder, limit, suggestions = [], labelSuggestions = false, showCounter = true }) {
    const [draft, setDraft] = useState("");
    const input = useRef(null);
    const { messages, busy, error, messagesLeft } = conversation;
    const used = limit - messagesLeft;
    const list = useRef(null);
    const lastIsQuestion = messages.at(-1)?.from === "user";
    // Thinking and error bubbles count as items too, so the list follows them as well.
    useStickToBottom(list, messages.length + (busy ? 1 : 0) + (error ? 1 : 0), lastIsQuestion);
    function submit(event) {
        event.preventDefault();
        const text = draft.trim();
        if (!text || busy || messagesLeft <= 0)
            return;
        setDraft("");
        void conversation.send(text);
    }
    /** A suggestion fills the box, it never sends: the visitor reads or edits it first. */
    function fillWith(text) {
        setDraft(text);
        requestAnimationFrame(() => {
            input.current?.focus();
            input.current?.setSelectionRange(text.length, text.length);
        });
    }
    return (_jsxs(_Fragment, { children: [_jsxs("div", { className: "messages", "aria-live": "polite", ref: list, children: [messages.length === 0 && !busy && _jsx("p", { className: "chat-empty", children: t.emptyChat }), messages.map((message, index) => (_jsxs("div", { className: `bubble ${message.from}`, children: [message.text, message.route && _jsx("span", { className: "chip", children: t.route(message.route) })] }, index))), busy && _jsx("div", { className: "bubble agent thinking", children: t.thinking }), error && _jsx("div", { className: "bubble agent error", children: error === "limit" ? t.errorLimit : t.errorGeneric })] }), showCounter && (_jsx("p", { className: messagesLeft <= WARN_WHEN_LEFT ? "counter warn" : "counter", children: messagesLeft <= WARN_WHEN_LEFT ? t.lastMessages(messagesLeft) : t.counter(used, limit) })), suggestions.length > 0 && (_jsxs("div", { className: "suggestions", role: "group", "aria-label": t.examples, children: [labelSuggestions && _jsx("span", { className: "try", children: t.tryAsking }), suggestions.map((suggestion) => (_jsx("button", { type: "button", "aria-label": suggestion.text, onClick: () => fillWith(suggestion.text), children: suggestion.label }, suggestion.text)))] })), _jsxs("form", { className: "composer", onSubmit: submit, children: [_jsx("label", { htmlFor: "message", className: "visually-hidden", children: placeholder }), _jsx("input", { id: "message", ref: input, value: draft, maxLength: MESSAGE_MAX, placeholder: placeholder, autoComplete: "off", onChange: (event) => setDraft(event.target.value) }), _jsx("button", { type: "submit", "aria-label": t.send, disabled: busy || messagesLeft <= 0, children: _jsxs("svg", { "aria-hidden": "true", width: "22", height: "22", viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: "2.2", strokeLinecap: "round", strokeLinejoin: "round", children: [_jsx("path", { d: "M5 12h14" }), _jsx("path", { d: "M13 6l6 6-6 6" })] }) })] })] }));
}
