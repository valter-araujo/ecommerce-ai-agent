// Support-agent mode on the projector: conversation beside the full Atlas I/O, the QR Code and Reset demo.
import { useEffect, useState } from "react";
import { api, type CustomerCard, type Session } from "../api";
import { Chat } from "../components/Chat";
import { GraphButton } from "../components/GraphModal";
import { LivePanel } from "../components/LivePanel";
import { LanguageButton, ThemeButton } from "../components/Pickers";
import { Logo } from "../components/Logo";
import { QrButton, QrStage } from "../components/QrButton";
import { ResetButton } from "../components/ResetButton";
import { TurnPanel } from "../components/TurnPanel";
import type { LastTurn } from "../graphTurn";
import { useConversation } from "../conversation";
import { storyFor } from "../demoStories";
import type { Messages } from "../i18n";
import { useLiveFeed } from "../liveFeed";
import type { Preferences } from "../preferences";
import { countryName, CUSTOMER_LIMIT } from "./Welcome";

export function Projector({ t, prefs, session: initial }: { t: Messages; prefs: Preferences; session: Session }) {
  const [session, setSession] = useState(initial);
  const [customers, setCustomers] = useState<CustomerCard[]>([]);
  const conversation = useConversation(session, prefs.locale);
  useEffect(() => {
    api.customers().then(setCustomers).catch(() => setCustomers([]));
  }, []);

  async function serve(customerId: string) {
    setSession(await api.switchCustomer(session.session_id, customerId));
    conversation.reset();
  }

  return (
    <main className="projector">
      <header className="bar wide">
        <div className="brand row">
          <Logo theme={prefs.theme} height={30} />
          <span className="tagline">{t.agentTagline}</span>
          <span className="mode">{t.agentMode}</span>
        </div>
        <label className="serving">
          <span>{t.servingCustomer}</span>
          <select aria-label={t.changeCustomer} value={session.customer.id} onChange={(event) => void serve(event.target.value)}>
            {customers.map((customer) => (
              <option key={customer.id} value={customer.id}>
                {customer.name ?? customer.id} · {countryName(customer.country, prefs.locale)} ({customer.region})
              </option>
            ))}
          </select>
        </label>
        <div className="display-inline" role="group" aria-label={t.display}>
          <QrButton t={t} sessionId={session.session_id} limit={CUSTOMER_LIMIT} />
          <ResetButton t={t} sessionId={session.session_id} onReset={conversation.reset} />
          <LanguageButton t={t} prefs={prefs} />
          <ThemeButton t={t} prefs={prefs} wide />
        </div>
      </header>
      <div className="columns">
        <section className="conversation" aria-label="Conversation">
          <Chat
            t={t}
            conversation={conversation}
            placeholder={t.agentPlaceholder}
            limit={initial.messages_left}
            suggestions={storyFor(session.customer.id, prefs.locale)?.agentSuggestions}
            labelSuggestions
            showCounter={false}
            emptyState={<QrStage t={t} sessionId={session.session_id} limit={CUSTOMER_LIMIT} />}
          />
        </section>
        <AsideTabs t={t} sessionId={session.session_id} locale={prefs.locale} turn={conversation.lastTurn} />
      </div>
    </main>
  );
}

const CLOCK_TICK_MS = 30_000; // "2 min ago" labels move on without a new event

// Atlas I/O (the last answer) and Live (change streams). A badge counts changes that arrived while Live was closed.
function AsideTabs({ t, sessionId, locale, turn }: { t: Messages; sessionId: string; locale: string; turn: LastTurn | null }) {
  const [tab, setTab] = useState<"io" | "live">("io");
  const [seen, setSeen] = useState(0);
  const [now, setNow] = useState(Date.now());
  const feed = useLiveFeed(sessionId);
  const unseen = tab === "live" ? 0 : feed.received - seen;
  useEffect(() => {
    if (tab === "live") setSeen(feed.received);
  }, [tab, feed.received]);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), CLOCK_TICK_MS);
    return () => clearInterval(timer);
  }, []);

  return (
    <aside>
      <div className="aside-top">
        <div className="tabs" role="tablist">
          <button type="button" role="tab" aria-selected={tab === "io"} onClick={() => setTab("io")}>
            Atlas I/O
          </button>
          <button type="button" role="tab" aria-selected={tab === "live"} onClick={() => setTab("live")}>
            <span className={feed.connected ? "dot on" : "dot"} aria-hidden="true" />
            {t.liveTab}
            {unseen > 0 && <span className="badge">{unseen}</span>}
          </button>
        </div>
        {tab === "io" && <GraphButton t={t} turn={turn} />}
      </div>
      {tab === "io" ? <TurnPanel t={t} turn={turn} /> : <LivePanel t={t} feed={feed} locale={locale} now={now} />}
    </aside>
  );
}
