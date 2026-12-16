// Customer mode, first screen: the visitor picks which synthetic customer they are.
import { useEffect, useState } from "react";
import { api, type CustomerCard } from "../api";
import { Logo } from "../components/Logo";
import { Segmented } from "../components/Segmented";
import { LOCALE_LABEL, LOCALES, type Messages } from "../i18n";
import type { Preferences } from "../preferences";

const STAGE_CUSTOMER = "CUS-0001";
export const CUSTOMER_LIMIT = 20; // same as roles.MESSAGES_PER_SESSION in the API

interface WelcomeProps {
  t: Messages;
  prefs: Preferences;
  onStart: (customerId: string) => void;
  error: string | null;
}

/** "ES" -> "Spain" / "Espanha" / "España", in the screen's language. */
function countryName(code: string | null, locale: string): string | null {
  return code ? (new Intl.DisplayNames([locale], { type: "region" }).of(code) ?? code) : null;
}

export function Welcome({ t, prefs, onStart, error }: WelcomeProps) {
  const [customers, setCustomers] = useState<CustomerCard[]>([]);
  const [picked, setPicked] = useState(STAGE_CUSTOMER);
  useEffect(() => {
    api.customers().then(setCustomers).catch(() => setCustomers([]));
  }, []);
  const pickedName = customers.find((customer) => customer.id === picked)?.name ?? picked;

  return (
    <main className="phone welcome">
      <div className="welcome-top">
        <Logo theme={prefs.theme} height={28} />
        <Segmented
          options={LOCALES.map((value) => ({ value, label: LOCALE_LABEL[value] }))}
          value={prefs.locale}
          onChange={prefs.setLocale}
        />
      </div>
      <div className="welcome-intro">
        <h1>{t.welcomeTitle}</h1>
        <p>{t.welcomeText}</p>
      </div>
      {error && <p className="error-box">{error}</p>}
      <ul aria-label={t.customers} className="customers">
        {customers.map((customer) => (
          <li key={customer.id}>
            <button type="button" aria-pressed={customer.id === picked} onClick={() => setPicked(customer.id)}>
              <span className="region">{customer.region}</span>
              <span className="who">
                <strong>{customer.name ?? customer.id}</strong>
                <span>{[countryName(customer.country, prefs.locale), customer.tier].filter(Boolean).join(" · ")}</span>
              </span>
            </button>
          </li>
        ))}
      </ul>
      <div className="spacer" />
      <p className="fine-print">{t.footer(CUSTOMER_LIMIT)}</p>
      <button type="button" className="primary" onClick={() => onStart(picked)}>
        {t.startAs} {pickedName}
      </button>
    </main>
  );
}
