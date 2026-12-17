// Customer mode, first screen: the visitor picks which synthetic customer they are.
import { useEffect, useState } from "react";
import { api, type CustomerCard } from "../api";
import { Logo } from "../components/Logo";
import { LanguageButton, ThemeButton } from "../components/Pickers";
import { storyFor } from "../demoStories";
import type { Messages } from "../i18n";
import type { Preferences } from "../preferences";

export const CUSTOMER_LIMIT = 20; // same as roles.MESSAGES_PER_SESSION in the API

interface WelcomeProps {
  t: Messages;
  prefs: Preferences;
  onStart: (customerId: string) => void;
  /** No valid access code: show how to get one instead of the start button. */
  needsCode: boolean;
  store?: boolean; // /loja: the same pick of customer, worded as entering the store
  error: string | null;
}

// Short names where the full one would not fit on a phone card.
const SHORT_COUNTRY: Record<string, Record<string, string>> = { US: { "pt-BR": "EUA", en: "USA", es: "EE. UU." } };

/** "ES" -> "Spain" / "Espanha" / "España", in the screen's language. */
export function countryName(code: string | null, locale: string): string | null {
  if (!code) return null;
  return SHORT_COUNTRY[code]?.[locale] ?? new Intl.DisplayNames([locale], { type: "region" }).of(code) ?? code;
}

export function Welcome({ t, prefs, onStart, needsCode, error, store = false }: WelcomeProps) {
  const [customers, setCustomers] = useState<CustomerCard[]>([]);
  const [picked, setPicked] = useState<string | null>(null);
  useEffect(() => {
    if (needsCode) return;
    api
      .customers()
      .then((cards) => {
        setCustomers(cards);
        setPicked((current) => current ?? cards[0]?.id ?? null); // the first card (Brazil) starts selected
      })
      .catch(() => setCustomers([]));
  }, [needsCode]);
  const pickedName = customers.find((customer) => customer.id === picked)?.name ?? picked ?? "";

  // Without the access code nothing of the demo shows: no customers, no store, one neutral line.
  if (needsCode) {
    return (
      <main className="phone welcome no-access">
        <Logo theme={prefs.theme} height={28} />
        <p className="muted">{t.accessOnly}</p>
      </main>
    );
  }

  return (
    <main className="phone welcome">
      <div className="welcome-top">
        <Logo theme={prefs.theme} height={24} />
        <div className="settings" role="group" aria-label={t.display}>
          <LanguageButton t={t} prefs={prefs} />
          <ThemeButton t={t} prefs={prefs} />
        </div>
      </div>
      <div className="welcome-intro">
        <h1>{store ? t.storeWelcomeTitle : t.welcomeTitle}</h1>
        <p>{store ? t.storeWelcomeText : t.welcomeText}</p>
      </div>
      {error && <p className="error-box">{error}</p>}
      <ul aria-label={t.customers} className="customers">
        {customers.map((customer) => {
          const story = storyFor(customer.id, prefs.locale);
          const country = countryName(customer.country, prefs.locale);
          return (
            <li key={customer.id}>
              <button type="button" aria-pressed={customer.id === picked} onClick={() => setPicked(customer.id)}>
                <span className="region">{customer.region}</span>
                <span className="who">
                  <strong>{customer.name ?? customer.id}</strong>
                  {story && <span className="ask">“{story.ask}”</span>}
                  <span className="meta">
                    {country}
                    {story && (
                      <>
                        {" · "}
                        <span className="order">{story.order}</span> {story.status}
                      </>
                    )}
                  </span>
                </span>
              </button>
            </li>
          );
        })}
      </ul>
      <div className="spacer" />
      <p className="fine-print">{t.footer(CUSTOMER_LIMIT)}</p>
      {needsCode ? (
        <p role="status" className="code-hint">
          <QrHintIcon />
          <span>{t.errorCode}</span>
        </p>
      ) : (
        <button type="button" className="primary" disabled={!picked} onClick={() => picked && onStart(picked)}>
          {store ? t.enterStoreAs : t.startAs} {pickedName}
        </button>
      )}
    </main>
  );
}

function QrHintIcon() {
  return (
    <svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <rect x="3" y="3" width="7" height="7" rx="1" />
      <rect x="14" y="3" width="7" height="7" rx="1" />
      <rect x="3" y="14" width="7" height="7" rx="1" />
      <path d="M14 14h3v3M21 14v7h-4M14 21h.01" />
    </svg>
  );
}
