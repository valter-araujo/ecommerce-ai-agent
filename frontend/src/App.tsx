// Entry: the address says the mode. ?code=...&mode=agent opens the projector; ?code=... the phone.
import { useEffect, useState } from "react";
import { api, ApiError, type Session } from "./api";
import { MESSAGES, type Messages } from "./i18n";
import { usePreferences } from "./preferences";
import { PhoneChat } from "./screens/PhoneChat";
import { Projector } from "./screens/Projector";
import { Welcome } from "./screens/Welcome";

const STAGE_CUSTOMER = "CUS-0001";
const params = new URLSearchParams(location.search);
const accessCode = params.get("code") ?? "";
const agentMode = params.get("mode") === "agent";

// Errors are kept as keys, so they follow the language when the visitor switches it.
type ErrorKey = keyof Pick<Messages, "errorCode" | "errorGeneric">;

export function App() {
  const prefs = usePreferences();
  const t = MESSAGES[prefs.locale];
  const [session, setSession] = useState<Session | null>(null);
  const [error, setError] = useState<ErrorKey | null>(accessCode ? null : "errorCode");

  async function start(customerId: string) {
    try {
      setSession(await api.startSession(accessCode, customerId));
      setError(null);
    } catch (failure) {
      setError(failure instanceof ApiError && failure.status === 403 ? "errorCode" : "errorGeneric");
    }
  }

  useEffect(() => {
    if (agentMode && accessCode) void start(STAGE_CUSTOMER);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (agentMode) {
    return session ? <Projector t={t} prefs={prefs} session={session} /> : <p className="error-box">{error ? t[error] : t.thinking}</p>;
  }
  if (!session) return <Welcome t={t} prefs={prefs} onStart={(id) => void start(id)} error={error && t[error]} />;
  return <PhoneChat t={t} prefs={prefs} session={session} onChangeCustomer={() => setSession(null)} />;
}
