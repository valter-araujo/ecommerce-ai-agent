import { jsx as _jsx } from "react/jsx-runtime";
// Entry: the address says the mode. ?code=...&mode=agent opens the projector; ?code=... the phone.
import { useEffect, useState } from "react";
import { api, ApiError } from "./api";
import { MESSAGES } from "./i18n";
import { usePreferences } from "./preferences";
import { PhoneChat } from "./screens/PhoneChat";
import { Projector } from "./screens/Projector";
import { Welcome } from "./screens/Welcome";
const STAGE_CUSTOMER = "CUS-0020"; // the projector opens serving Ana Souza (Brazil), the first card
const params = new URLSearchParams(location.search);
const agentMode = params.get("mode") === "agent";
const accessCode = takeAccessCode(params);
/**
 * Read the access code once and take it out of the address bar, so it does not show on the
 * projector or in screenshots. It stays in this tab (sessionStorage) for a reload.
 */
function takeAccessCode(query) {
    const key = agentMode ? "copilot.code.agent" : "copilot.code.customer";
    const fromAddress = query.get("code");
    if (fromAddress) {
        sessionStorage.setItem(key, fromAddress);
        query.delete("code");
        const rest = query.toString();
        history.replaceState(null, "", location.pathname + (rest ? `?${rest}` : ""));
    }
    return fromAddress ?? sessionStorage.getItem(key) ?? "";
}
export function App() {
    const prefs = usePreferences();
    const t = MESSAGES[prefs.locale];
    const [session, setSession] = useState(null);
    const [error, setError] = useState(accessCode ? null : "errorCode");
    async function start(customerId) {
        try {
            setSession(await api.startSession(accessCode, customerId));
            setError(null);
        }
        catch (failure) {
            setError(failure instanceof ApiError && failure.status === 403 ? "errorCode" : "errorGeneric");
        }
    }
    useEffect(() => {
        if (agentMode && accessCode)
            void start(STAGE_CUSTOMER);
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);
    if (agentMode) {
        return session ? _jsx(Projector, { t: t, prefs: prefs, session: session }) : _jsx("p", { className: "error-box", children: error ? t[error] : t.thinking });
    }
    if (!session) {
        // A missing or wrong code is not a failure the visitor caused: Welcome shows a neutral hint instead.
        const needsCode = error === "errorCode";
        return _jsx(Welcome, { t: t, prefs: prefs, onStart: (id) => void start(id), needsCode: needsCode, error: error && !needsCode ? t[error] : null });
    }
    return _jsx(PhoneChat, { t: t, prefs: prefs, session: session, onChangeCustomer: () => setSession(null) });
}
