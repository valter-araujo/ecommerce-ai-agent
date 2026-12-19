// «Minha conta»: a side menu (a row of tabs on the phone) and one screen per section, as Valter asked on 19/12.
// «Meus pedidos» is the same screen as the header's «Devoluções e Pedidos». Only what exists in Atlas: orders,
// the preferences Mira keeps (agent_memories, deletable and audited), «Avise-me» (restock_requests) and the
// customer's card (customers). No e-mail, phone or address: there are none.
import { BrandIcon } from "../components/BrandMarks";
import { Hint } from "../components/Hint";
import { type ReactNode, useEffect, useState } from "react";
import { api, type Favorite, type FavoriteList, type MyAccount, type Session, storeFeedback } from "../api";
import { LOCALE_NAME, type Locale } from "../i18n";
import { countryName } from "../screens/Welcome";
import { PRODUCT_COLOR, ProductArt } from "./art";
import { Icon } from "./Icon";
import { OrdersPage } from "./OrdersPage";
import { ACCOUNT_SECTIONS, type AccountSection, initials } from "./ShopperSwitch";
import { sizeLabel } from "./storeLogic";
import { marketName, type StoreText } from "./storeText";

const FACT_ORDER = ["contact_channel", "clothing_size", "shoe_size", "delivery_preference", "preferred_language"];

interface AccountProps {
  s: StoreText;
  session: Session;
  locale: Locale;
  section: AccountSection;
  onSection: (section: AccountSection) => void;
  onShop: () => void;
  onSoldOut: () => void;
  onOpenProduct: (productId: string) => void;
  onAskMira: (text: string) => void;
  onSwitch: () => void;
  /** «Favoritos»: kept by the store (favorites collection), removed with the same heart. */
  favorites: Favorite[];
  favoritesAtlas: FavoriteList["atlas"];
  onRemoveFavorite: (favorite: Favorite) => void;
}

export function AccountPage(props: AccountProps) {
  const { s, session, locale, section, onSection, onShop, onSoldOut, onOpenProduct, onAskMira, onSwitch } = props;
  const { favorites, favoritesAtlas, onRemoveFavorite } = props;
  const a = s.account;
  const [account, setAccount] = useState<MyAccount | null>(null);
  const [failed, setFailed] = useState(false);
  const day = (iso: string) => new Intl.DateTimeFormat(locale, { day: "numeric", month: "short" }).format(new Date(iso));

  useEffect(() => {
    let current = true;
    api
      .account(session.session_id)
      .then((mine) => current && setAccount(mine))
      .catch(() => current && setFailed(true));
    return () => {
      current = false;
    };
  }, [session.session_id]);

  const me = account?.customer;
  const preferences = account?.preferences ?? [];
  const alerts = account?.alerts ?? [];
  const counts: Partial<Record<AccountSection, string>> = account
    ? {
        favorites: a.favoritesCount(favorites.length),
        preferences: a.preferencesCount(preferences.length),
        alerts: a.alertsCount(alerts.length),
      }
    : {};

  async function forget(key: string) {
    await api.forgetPreference(session.session_id, key);
    setAccount((now) => now && { ...now, preferences: (now.preferences ?? []).filter((fact) => fact.key !== key) });
  }

  async function cancel(sku: string) {
    await storeFeedback.cancel(session.session_id, sku, locale);
    setAccount((now) => now && { ...now, alerts: (now.alerts ?? []).filter((alert) => alert.sku !== sku) });
  }

  function sectionBody(): ReactNode {
    if (section === "orders")
      return (
        <OrdersPage s={s} session={session} locale={locale} guest={false} onSignIn={onSwitch} onShop={onShop} onOpenProduct={onOpenProduct} onAskMira={onAskMira} />
      );
    if (failed) return <p className="account-empty">{a.error}</p>;
    if (!account || !me) return <div className="account-card" aria-busy="true" />;
    const strip = section === "favorites" ? favoritesAtlas : account.atlas;
    return (
      <>
        <h1 className="account-title">{a[section]}</h1>
        {section === "preferences" && <Preferences s={s} facts={preferences} day={day} onForget={(key) => void forget(key)} />}
        {section === "favorites" && (
          <Favorites s={s} favorites={favorites} day={day} onOpenProduct={onOpenProduct} onRemove={onRemoveFavorite} onShop={onShop} />
        )}
        {section === "alerts" && (
          <section className="account-card" aria-label={a.alerts}>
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
        )}
        {section === "profile" && (
          <section className="account-card" aria-label={a.profile}>
            <dl className="account-facts">
              <dt>{a.name}</dt>
              <dd>{me.name ?? me.id}</dd>
              <dt>{a.countryRegion}</dt>
              <dd>
                {countryName(me.country, locale)} · {me.region && marketName({ region: me.region }, locale)}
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
                  <dd>{new Intl.DateTimeFormat(locale, { month: "short", year: "numeric" }).format(new Date(me.since))}</dd>
                </>
              )}
            </dl>
          </section>
        )}
        <details className="atlas-strip">
          <summary>
            <span className="atlas-k">
              <Hint text={s.atlasHint} focusable={false} align="start">
              <BrandIcon brand="mongodb" size={14} />
            </Hint>
              {s.queryPath}
            </span>
            <span className="atlas-stage">{(strip?.sources ?? []).join(" · ")}</span>
            <span className="muted">{strip?.ms ?? 0} ms</span>
          </summary>
          <pre>{JSON.stringify(strip, null, 2)}</pre>
        </details>
      </>
    );
  }

  const name = me?.name ?? session.customer.name ?? session.customer.id;
  return (
    <div className="account-page">
      <nav className="account-nav" aria-label={a.menuLabel}>
        <div className="account-me">
          <span className="avatar">{initials(name)}</span>
          <b>{a.title(name.split(" ")[0])}</b>
        </div>
        <ul>
          {ACCOUNT_SECTIONS.map((item) => (
            <li key={item}>
              <button type="button" aria-current={item === section ? "page" : undefined} onClick={() => onSection(item)}>
                {a[item]}
                {counts[item] && <small>{counts[item]}</small>}
              </button>
            </li>
          ))}
        </ul>
        <button type="button" className="account-switch" onClick={onSwitch}>
          {a.switchCustomer}
        </button>
      </nav>
      <div className="account-main">{sectionBody()}</div>
    </div>
  );
}

function Preferences({ s, facts, day, onForget }: {
  s: StoreText;
  facts: NonNullable<MyAccount["preferences"]>;
  day: (iso: string) => string;
  onForget: (key: string) => void;
}) {
  const a = s.account;
  const unsaid = FACT_ORDER.filter((key) => !facts.some((fact) => fact.key === key));
  return (
    <section className="account-card" aria-label={a.preferences}>
      {facts.map((fact) => (
        <div key={fact.key} className="account-row">
          <span>
            <span className="muted">{a.fact[fact.key] ?? fact.key}</span>
            <b>{a.value[fact.value] ?? fact.value.toUpperCase()}</b>
            {fact.at && <small>{a.toldMira(day(fact.at))}</small>}
          </span>
          <button type="button" className="account-forget" onClick={() => onForget(fact.key)}>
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
  );
}

function Favorites({ s, favorites, day, onOpenProduct, onRemove, onShop }: {
  s: StoreText;
  favorites: Favorite[];
  day: (iso: string) => string;
  onOpenProduct: (productId: string) => void;
  onRemove: (favorite: Favorite) => void;
  onShop: () => void;
}) {
  const a = s.account;
  return (
    <section className="account-card" aria-label={a.favorites}>
      {favorites.map((favorite) => (
        <div key={favorite.product_id} className="account-row favorite-row">
          <button type="button" className="favorite-art" tabIndex={-1} aria-hidden="true" onClick={() => onOpenProduct(favorite.product_id)}>
            <ProductArt image={favorite.image} color={favorite.color && favorite.color in PRODUCT_COLOR ? favorite.color : "black"} />
          </button>
          <span>
            <button type="button" className="order-name" onClick={() => onOpenProduct(favorite.product_id)}>
              {favorite.name}
            </button>
            <small>{a.savedOn(day(favorite.saved_at))}</small>
          </span>
          <button type="button" className="account-forget" onClick={() => onRemove(favorite)}>
            {a.removeFavorite}
          </button>
        </div>
      ))}
      {favorites.length === 0 && <p className="account-empty">{a.noFavorites}</p>}
      <button type="button" className="link-button" onClick={onShop}>
        <Icon name="heart" size={15} />
        {a.seeStore}
      </button>
    </section>
  );
}
