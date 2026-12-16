// Support-agent mode on the projector: conversation beside the full Atlas I/O, and the QR Code.
import { useEffect, useState } from "react";
import { api, type CustomerCard, type Session } from "../api";
import { AtlasIO } from "../components/AtlasIO";
import { Chat } from "../components/Chat";
import { LanguageButton, ThemeButton } from "../components/Pickers";
import { Logo } from "../components/Logo";
import { QrCard } from "../components/QrCard";
import { useConversation } from "../conversation";
import { storyFor } from "../demoStories";
import type { Messages } from "../i18n";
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
          <LanguageButton t={t} prefs={prefs} named />
          <ThemeButton t={t} prefs={prefs} named />
        </div>
      </header>
      <div className="columns">
        <section className="conversation" aria-label="Conversation">
          <Chat
            t={t}
            conversation={conversation}
            placeholder={t.agentPlaceholder}
            limit={initial.messages_left}
            suggestions={storyFor(session.customer.id, prefs.locale)?.agentSuggestions.map((text) => ({ label: text, text }))}
            fullSuggestions
            showCounter={false}
          />
          <QrCard t={t} sessionId={session.session_id} limit={CUSTOMER_LIMIT} />
        </section>
        <aside>
          <AtlasIO t={t} steps={conversation.steps} compact={false} />
        </aside>
      </div>
    </main>
  );
}
