// Entry: the address says the mode. ?code=...&mode=agent opens the projector; ?code=... the phone.
import { useEffect, useState } from "react";
import { api, ApiError, GUEST_ID, type Session } from "./api";
import { customerLocale, MESSAGES, type Messages, VISITOR_LOCALE } from "./i18n";
import { usePreferences } from "./preferences";
import { PhoneChat } from "./screens/PhoneChat";
import { Insights } from "./screens/Insights";
import { Projector } from "./screens/Projector";
import { Welcome } from "./screens/Welcome";
import { Store } from "./store/Store";
import { outageOf } from "./outage";
import { visitorId } from "./visitor";

const STAGE_CUSTOMER = "CUS-0020"; // the projector opens serving Ana Souza (Brazil), the first card
const params = new URLSearchParams(location.search);
// /insights: the Atlas Charts dashboards in the brand frame, for the support agent only (same access code).
const insightsPage = location.pathname.replace(/\/$/, "") === "/insights";
// /loja: the store window, in customer mode (same code as the phone's QR Code).
const storePage = location.pathname.replace(/\/$/, "") === "/loja";
const agentMode = params.get("mode") === "agent" || insightsPage;
const accessCode = takeAccessCode(params);

/**
 * Read the access code once and take it out of the address bar, so it does not show on the
 * projector or in screenshots. This browser remembers it (localStorage): the store and the projector
 * then open from a bookmark, with no link to paste, until the codes are rotated (a 403 forgets it).
 */
function takeAccessCode(query: URLSearchParams): string {
  const key = agentMode ? "copilot.code.agent" : "copilot.code.customer";
  const fromAddress = query.get("code");
  if (fromAddress) {
    localStorage.setItem(key, fromAddress);
    query.delete("code");
    const rest = query.toString();
    history.replaceState(null, "", location.pathname + (rest ? `?${rest}` : ""));
  }
  return fromAddress ?? localStorage.getItem(key) ?? "";
}

function forgetAccessCode() {
  localStorage.removeItem(agentMode ? "copilot.code.agent" : "copilot.code.customer");
}

// Errors are kept as keys, so they follow the language when the visitor switches it.
type ErrorKey = keyof Pick<Messages, "errorCode" | "errorGeneric" | "errorApiDown">;

export function App() {
  const prefs = usePreferences();
  const t = MESSAGES[prefs.locale];
  const [session, setSession] = useState<Session | null>(null);
  const [error, setError] = useState<ErrorKey | null>(accessCode ? null : "errorCode");

  /**
   * A customer's screen speaks the customer's language and an anonymous visitor's speaks English;
   * the projector keeps the operator's choice. The selector can still change it afterwards.
   */
  function enter(next: Session) {
    const visitor = next.customer.id === GUEST_ID;
    const language = agentMode ? null : visitor ? VISITOR_LOCALE : customerLocale(next.customer.country);
    if (language) prefs.setLocale(language);
    setSession(next);
  }

  async function start(customerId: string) {
    try {
      enter(await api.startSession(accessCode, customerId, visitorId()));
      setError(null);
    } catch (failure) {
      const wrongCode = failure instanceof ApiError && failure.status === 403;
      if (wrongCode) forgetAccessCode(); // rotated codes: the old one must not stick in this browser
      setError(wrongCode ? "errorCode" : outageOf(failure) === "api" ? "errorApiDown" : "errorGeneric");
    }
  }

  useEffect(() => {
    if (agentMode && accessCode) void start(STAGE_CUSTOMER);
    // The store opens straight on the window as a visitor; the shopper signs in from its header.
    if (storePage && accessCode) void start(GUEST_ID);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (agentMode) {
    if (session && insightsPage) return <Insights t={t} prefs={prefs} />;
    return session ? <Projector t={t} prefs={prefs} session={session} /> : <p className="error-box">{error ? t[error] : t.thinking}</p>;
  }
  if (!session && storePage && !error) return <p className="store-note">{t.thinking}</p>;
  if (!session) {
    // A missing or wrong code is not a failure the visitor caused: Welcome shows a neutral hint instead.
    const needsCode = error === "errorCode";
    return <Welcome t={t} prefs={prefs} onStart={(id) => void start(id)} needsCode={needsCode} error={error && !needsCode ? t[error] : null} store={storePage} />;
  }
  if (storePage) {
    return (
      <Store
        key={`${session.session_id}-${session.customer.id}`}
        t={t}
        prefs={prefs}
        session={session}
        onSwitch={(id) => void start(id)}
        onSignIn={(id) => void api.signIn(session.session_id, id).then(enter)}
      />
    );
  }
  return <PhoneChat t={t} prefs={prefs} session={session} onChangeCustomer={() => setSession(null)} />;
}
