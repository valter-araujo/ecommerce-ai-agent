// One conversation with the agent: messages on screen, the last answer's steps, limits.
import { useState } from "react";
import { api, ApiError } from "./api";
import { toSteps } from "./atlasIO";
export function useConversation(session, locale) {
    const [messages, setMessages] = useState([]);
    const [steps, setSteps] = useState([]);
    const [messagesLeft, setMessagesLeft] = useState(session.messages_left);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState(null);
    async function send(text) {
        setBusy(true);
        setError(null);
        setMessages((current) => [...current, { from: "user", text }]);
        try {
            const turn = await api.chat(session.session_id, text, locale);
            setMessages((current) => [...current, { from: "agent", text: turn.reply, route: turn.route }]);
            setSteps(toSteps(turn.trace));
            setMessagesLeft(turn.messages_left);
        }
        catch (failure) {
            setError(failure instanceof ApiError && failure.status === 429 ? "limit" : "generic");
        }
        finally {
            setBusy(false);
        }
    }
    function reset() {
        setMessages([]);
        setSteps([]);
    }
    return { messages, steps, messagesLeft, busy, error, send, reset };
}
