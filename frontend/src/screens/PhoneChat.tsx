// Customer mode on the phone: the conversation, the collapsed Atlas I/O and the display sheet.
import { useState } from "react";
import type { Session } from "../api";
import { AtlasIO } from "../components/AtlasIO";
import { BuyCard } from "../components/BuyCard";
import { Chat } from "../components/Chat";
import { DisplaySheet } from "../components/DisplaySheet";
import { Logo } from "../components/Logo";
import { useConversation } from "../conversation";
import { storyFor } from "../demoStories";
import { regionName } from "../store/storeText";
import type { Messages } from "../i18n";
import type { Preferences } from "../preferences";

export function PhoneChat({ t, prefs, session, onChangeCustomer }: {
  t: Messages;
  prefs: Preferences;
  session: Session;
  onChangeCustomer: () => void;
}) {
  const conversation = useConversation(session, prefs.locale);
  const [sheetOpen, setSheetOpen] = useState(false);
  const name = session.customer.name ?? session.customer.id;

  return (
    <main className="phone chat-screen">
      <header className="bar">
        <div className="brand">
          <Logo theme={prefs.theme} height={24} />
          <span className="tagline">{t.customerTagline}</span>
        </div>
        <button type="button" className="pill" aria-label={t.youAre(name)} onClick={onChangeCustomer}>
          <strong>{name.split(" ")[0]}</strong>
          <span className="region">{regionName(session.customer.region, prefs.locale)}</span>
        </button>
        <button type="button" className="round" aria-label={t.display} aria-expanded={sheetOpen} onClick={() => setSheetOpen(!sheetOpen)}>
          <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
            <path d="M4 7h10M18 7h2M4 17h4M12 17h8" />
            <circle cx="16" cy="7" r="2" />
            <circle cx="10" cy="17" r="2" />
          </svg>
        </button>
      </header>
      <BuyCard t={t} session={session} locale={prefs.locale} />
      <Chat
        t={t}
        conversation={conversation}
        placeholder={t.customerPlaceholder}
        suggestions={storyFor(session.customer.id, prefs.locale)?.customerSuggestions}
      />
      {conversation.steps.length > 0 && <AtlasIO t={t} steps={conversation.steps} />}
      {sheetOpen && <DisplaySheet t={t} prefs={prefs} onClose={() => setSheetOpen(false)} />}
    </main>
  );
}
