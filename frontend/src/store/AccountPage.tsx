// «Minha conta» (approved 18/12): what the store knows of the customer, in four cards. Only what exists in
// Atlas: the customer's card (customers), the preferences Mira keeps (agent_memories, deletable and audited),
// the «Avise-me» list (restock_requests) and the latest orders. No e-mail, phone or address: there are none.
import { BrandIcon } from "../components/BrandMarks";
import { useEffect, useState } from "react";
import { api, type MyAccount, type MyOrder, type Session, storeFeedback } from "../api";
import { LOCALE_NAME, type Locale } from "../i18n";
import { countryName } from "../screens/Welcome";
import { Icon } from "./Icon";
import { headline } from "./OrdersPage";
import { initials } from "./ShopperSwitch";
import { sizeLabel } from "./storeLogic";
import type { StoreText } from "./storeText";

const FACT_ORDER = ["contact_channel", "clothing_size", "shoe_size", "delivery_preference", "preferred_language"];
const RECENT_ORDERS = 2;

interface AccountProps {
  s: StoreText;
  session: Session;
  locale: Locale;
  onOrders: () => void;
  onSoldOut: () => void;
  onOpenProduct: (productId: string) => void;
  onSwitch: () => void;
}

export function AccountPage({ s, session, locale, onOrders, onSoldOut, onOpenProduct, onSwitch }: AccountProps) {
  const a = s.account;
  const [account, setAccount] = useState<MyAccount | null>(null);
  const [orders, setOrders] = useState<MyOrder[]>([]);
  const [failed, setFailed] = useState(false);
  const day = (iso: string) => new Intl.DateTimeFormat(locale, { day: "numeric", month: "short" }).format(new Date(iso));
  const month = (iso: string) => new Intl.DateTimeFormat(locale, { month: "short", year: "numeric" }).format(new Date(iso));

  useEffect(() => {
    let current = true;
    Promise.all([api.account(session.session_id), api.myOrders(session.session_id, locale)])
      .then(([mine, placed]) => {
        if (!current) return;
        setAccount(mine);
        setOrders(placed.orders);
      })
      .catch(() => current && setFailed(true));
    return () => {
      current = false;
    };
  }, [session.session_id, locale]);

  if (failed) return <p className="account-page account-error">{a.error}</p>;
  if (!account?.customer) return <section className="account-page" aria-busy="true" />;

  const me = account.customer;
  const firstName = (me.name ?? me.id).split(" ")[0];
  const preferences = account.preferences ?? [];
  const alerts = account.alerts ?? [];
  const unsaid = FACT_ORDER.filter((key) => !preferences.some((fact) => fact.key === key));

  async function forget(key: string) {
    await api.forgetPreference(session.session_id, key);
    setAccount((now) => now && { ...now, preferences: (now.preferences ?? []).filter((fact) => fact.key !== key) });
  }

  async function cancel(sku: string) {
    await storeFeedback.cancel(session.session_id, sku, locale);
    setAccount((now) => now && { ...now, alerts: (now.alerts ?? []).filter((alert) => alert.sku !== sku) });
  }

  return (
    <section className="account-page" aria-labelledby="account-title">
      <nav className="account-nav" aria-label={a.menuLabel}>
        <a href="#account-orders">
          {a.orders}
          <small>{a.ordersCount(orders.length)}</small>
        </a>
        <a href="#account-preferences">
          {a.preferences}
          <small>{a.preferencesCount(preferences.length)}</small>
        </a>
        <a href="#account-alerts">
          {a.alerts}
          <small>{a.alertsCount(alerts.length)}</small>
        </a>
        <a href="#account-profile">{a.profile}</a>
        <button type="button" className="account-switch" onClick={onSwitch}>
          {a.switchCustomer}
        </button>
      </nav>
      <div className="account-main">
        <header className="account-hello">
          <span className="avatar">{initials(me.name ?? me.id)}</span>
          <div>
            <h1 id="account-title">{a.title(firstName)}</h1>
            <p>{a.intro}</p>
          </div>
        </header>
        <div className="account-grid">
          <section id="account-orders" className="account-card">
            <h2>
              {a.orders}
              <button type="button" className="link-button" onClick={onOrders}>
                {a.seeAll}
              </button>
            </h2>
            {orders.slice(0, RECENT_ORDERS).map((order) => (
              <div key={order.id} className="account-row">
                <span>
                  <b>{headline(s, order, day)}</b>
                  <small className="mono">
                    {order.id} · {order.items[0]?.name}
                  </small>
                </span>
                <button type="button" className="account-action" onClick={onOrders}>
                  {order.status === "delivered" ? s.orders.returnItems : s.orders.track}
                </button>
              </div>
            ))}
            {orders.length === 0 && <p className="account-empty">{s.orders.noneTitle}</p>}
          </section>

          <section id="account-preferences" className="account-card">
            <h2>{a.preferences}</h2>
            {preferences.map((fact) => (
              <div key={fact.key} className="account-row">
                <span>
                  <span className="muted">{a.fact[fact.key] ?? fact.key}</span>
                  <b>{a.value[fact.value] ?? fact.value.toUpperCase()}</b>
                  {fact.at && <small>{a.toldMira(day(fact.at))}</small>}
                </span>
                <button type="button" className="account-forget" onClick={() => void forget(fact.key)}>
                  {a.forget}
                </button>
              </div>
            ))}
            {unsaid.length > 0 && (
              <div className="account-row">
                <span className="muted">{unsaid.map((key) => a.fact[key]).join(" · ")}</span>
                <small className="muted">{a.notSaid}</small>
              </div>
            )}
            <p className="account-note">{a.keepsOnly}</p>
          </section>

          <section id="account-alerts" className="account-card">
            <h2>{a.alerts}</h2>
            {alerts.map((alert) => (
              <div key={alert.sku} className="account-row">
                <span>
                  <button type="button" className="order-name" onClick={() => onOpenProduct(alert.product_id)}>
                    {alert.name}
                  </button>
                  <small>
                    {s.colors[alert.color] ?? alert.color} · {sizeLabel(alert.size, s)} · {a.by[alert.channel] ?? alert.channel}
                  </small>
                </span>
                <button type="button" className="account-forget" onClick={() => void cancel(alert.sku)}>
                  {a.cancel}
                </button>
              </div>
            ))}
            {alerts.length === 0 && <p className="account-empty">{a.noAlerts}</p>}
            <button type="button" className="link-button" onClick={onSoldOut}>
              <Icon name="bell" size={15} />
              {a.seeSoldOut}
            </button>
          </section>

          <section id="account-profile" className="account-card">
            <h2>{a.profile}</h2>
            <dl className="account-facts">
              <dt>{a.name}</dt>
              <dd>{me.name ?? me.id}</dd>
              <dt>{a.countryRegion}</dt>
              <dd>
                {countryName(me.country, locale)} · {me.region}
              </dd>
              {me.locale && (
                <>
                  <dt>{a.language}</dt>
                  <dd>{LOCALE_NAME[me.locale as Locale] ?? me.locale}</dd>
                </>
              )}
              {me.since && (
                <>
                  <dt>{a.customerSince}</dt>
                  <dd>{month(me.since)}</dd>
                </>
              )}
            </dl>
          </section>
        </div>
        <details className="atlas-strip">
          <summary>
            <span className="atlas-k">
            <BrandIcon brand="mongodb" size={14} />
            {s.queryPath}
          </span>
            <span className="atlas-stage">{(account.atlas?.sources ?? []).join(" · ")}</span>
            <span className="muted">{account.atlas?.ms ?? 0} ms</span>
          </summary>
          <pre>{JSON.stringify(account.atlas, null, 2)}</pre>
        </details>
      </div>
    </section>
  );
}
