// Entry: the address says the mode. ?code=...&mode=agent opens the projector; ?code=... the phone.
import { useEffect, useState } from "react";
import { api, ApiError, type Session } from "./api";
import { MESSAGES, type Messages } from "./i18n";
import { usePreferences } from "./preferences";
import { PhoneChat } from "./screens/PhoneChat";
import { Insights } from "./screens/Insights";
import { Projector } from "./screens/Projector";
import { Welcome } from "./screens/Welcome";
import { Store } from "./store/Store";

const STAGE_CUSTOMER = "CUS-0020"; // the projector opens serving Ana Souza (Brazil), the first card
const params = new URLSearchParams(location.search);
// /insights: the Atlas Charts dashboards in the brand frame, for the support agent only (same access code).
const insightsPage = location.pathname.replace(/\/$/, "") === "/insights";
// /loja: the store window, in customer mode (same code as the phone's QR Code).
const storePage = location.pathname.replace(/\/$/, "") === "/loja";
const agentMode = params.get("mode") === "agent" || insightsPage;
const accessCode = takeAccessCode(params);
// The store opens straight away as the last shopper picked here (Ana Souza the first time);
// the visitor changes who they are in the header (ShopperSwitch), not on a welcome screen.
const SHOPPER_KEY = "copilot.store.shopper";
const storeShopper = () => localStorage.getItem(SHOPPER_KEY) ?? STAGE_CUSTOMER;

/**
 * Read the access code once and take it out of the address bar, so it does not show on the
 * projector or in screenshots. It stays in this tab (sessionStorage) for a reload.
 */
function takeAccessCode(query: URLSearchParams): string {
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
      if (storePage) localStorage.setItem(SHOPPER_KEY, customerId);
    } catch (failure) {
      if (storePage && customerId !== STAGE_CUSTOMER && failure instanceof ApiError && failure.status === 404) {
        localStorage.removeItem(SHOPPER_KEY); // a shopper no longer in the demo: back to Ana
        return start(STAGE_CUSTOMER);
      }
      setError(failure instanceof ApiError && failure.status === 403 ? "errorCode" : "errorGeneric");
    }
  }

  useEffect(() => {
    if (agentMode && accessCode) void start(STAGE_CUSTOMER);
    else if (storePage && accessCode) void start(storeShopper());
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (agentMode) {
    if (session && insightsPage) return <Insights t={t} prefs={prefs} />;
    return session ? <Projector t={t} prefs={prefs} session={session} /> : <p className="error-box">{error ? t[error] : t.thinking}</p>;
  }
  if (!session && storePage && accessCode && !error) return <p className="error-box">{t.thinking}</p>;
  if (!session) {
    // A missing or wrong code is not a failure the visitor caused: Welcome shows a neutral hint instead.
    const needsCode = error === "errorCode";
    return <Welcome t={t} prefs={prefs} onStart={(id) => void start(id)} needsCode={needsCode} error={error && !needsCode ? t[error] : null} store={storePage} />;
  }
  if (storePage) return <Store key={session.session_id} t={t} prefs={prefs} session={session} onSwitch={(id) => void start(id)} />;
  return <PhoneChat t={t} prefs={prefs} session={session} onChangeCustomer={() => setSession(null)} />;
}
