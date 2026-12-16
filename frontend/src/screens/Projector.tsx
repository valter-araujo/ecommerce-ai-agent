// Support-agent mode on the projector: conversation beside the full Atlas I/O, and the QR Code.
import { useEffect, useState } from "react";
import { api, type CustomerCard, type Session } from "../api";
import { AtlasIO } from "../components/AtlasIO";
import { Chat } from "../components/Chat";
import { DisplaySheet } from "../components/DisplaySheet";
import { Logo } from "../components/Logo";
import { QrCard } from "../components/QrCard";
import { useConversation } from "../conversation";
import type { Messages } from "../i18n";
import type { Preferences } from "../preferences";
import { CUSTOMER_LIMIT } from "./Welcome";

export function Projector({ t, prefs, session: initial }: { t: Messages; prefs: Preferences; session: Session }) {
  const [session, setSession] = useState(initial);
  const [customers, setCustomers] = useState<CustomerCard[]>([]);
  const [sheetOpen, setSheetOpen] = useState(false);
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
                {customer.name ?? customer.id} · {customer.region}
              </option>
            ))}
          </select>
        </label>
        <button type="button" className="round" aria-label={t.display} onClick={() => setSheetOpen(!sheetOpen)}>
          <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
            <path d="M4 7h10M18 7h2M4 17h4M12 17h8" />
            <circle cx="16" cy="7" r="2" />
            <circle cx="10" cy="17" r="2" />
          </svg>
        </button>
      </header>
      <div className="columns">
        <section className="conversation" aria-label="Conversation">
          <Chat t={t} conversation={conversation} placeholder={t.agentPlaceholder} limit={initial.messages_left} />
          <QrCard t={t} sessionId={session.session_id} limit={CUSTOMER_LIMIT} />
        </section>
        <aside>
          <AtlasIO t={t} steps={conversation.steps} compact={false} />
        </aside>
      </div>
      {sheetOpen && <DisplaySheet t={t} prefs={prefs} onClose={() => setSheetOpen(false)} />}
    </main>
  );
}
