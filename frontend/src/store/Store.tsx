// The store window (/loja): search in three modes, filters, product page, similar products and Mira.
// The cart drawer places the order in one Atlas transaction (CartDrawer).
import { useEffect, useRef, useState } from "react";
import { api, storeCart, type Facets, type ProductCard, type SearchMode, type SearchResult, type Session } from "../api";
import { useConversation } from "../conversation";
import type { Messages } from "../i18n";
import type { Preferences } from "../preferences";
import { Logo } from "../components/Logo";
import { type CartItem, checkoutLines, colorToAdd, itemCount, itemOf, savedCart, saveCart, withItem } from "./cart";
import { CartDrawer } from "./CartDrawer";
import { FilterPanel } from "./FilterPanel";
import { Icon } from "./Icon";
import { Mira } from "./Mira";
import { MiraPanel } from "./MiraPanel";
import { ProductPage } from "./ProductPage";
import { ProductTile } from "./ProductTile";
import { activeChips, clearedFilters, EMPTY_FILTERS, sizeLabel, sizeToAdd, trustLines, withoutChip } from "./storeLogic";
import { REGION_PLACE, STORE_TEXT } from "./storeText";
import "./store.css";

const MODES: SearchMode[] = ["exact", "smart", "combined"];
const MODE_STAGE: Record<SearchMode, string> = { exact: "$search", smart: "$vectorSearch", combined: "$rankFusion" };
const CATEGORIES = ["outerwear", "footwear", "tops", "bottoms", "accessories"];
const EMPTY_FACETS: Facets = { category: {}, color: {}, size: {}, material: {} };
const TOAST_MS = 3500;
const TYPE_PAUSE_MS = 350;

export function Store({ t, prefs, session }: { t: Messages; prefs: Preferences; session: Session }) {
  const s = STORE_TEXT[prefs.locale];
  const place = REGION_PLACE[prefs.locale][session.customer.region] ?? session.customer.region;
  const [text, setText] = useState("");
  const [typed, setTyped] = useState("");
  const [mode, setMode] = useState<SearchMode>("combined");
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [result, setResult] = useState<SearchResult | null>(null);
  const [failed, setFailed] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const [cart, setCart] = useState<CartItem[]>(() => savedCart(session.session_id));
  const [cartOpen, setCartOpen] = useState(false);
  const [purchasesLeft, setPurchasesLeft] = useState(session.purchases_left);
  const [toast, setToast] = useState<CartItem | null>(null);
  const [miraOpen, setMiraOpen] = useState(false);
  const conversation = useConversation(session, prefs.locale);
  const toastTimer = useRef<number>(undefined);

  // Search as the shopper types, after a short pause.
  useEffect(() => {
    const timer = window.setTimeout(() => setTyped(text.trim()), TYPE_PAUSE_MS);
    return () => window.clearTimeout(timer);
  }, [text]);

  useEffect(() => {
    let current = true;
    setFailed(false);
    api
      .search(session.session_id, typed, mode, prefs.locale, filters)
      .then((answer) => current && setResult(answer))
      .catch(() => current && setFailed(true));
    return () => {
      current = false;
    };
  }, [session.session_id, typed, mode, prefs.locale, filters]);

  useEffect(() => saveCart(session.session_id, cart), [session.session_id, cart]);

  function add(card: ProductCard, size: string, color = colorToAdd(card, size)) {
    const item = itemOf(card, color, size);
    setCart((lines) => withItem(lines, item));
    storeCart.step(session.session_id, prefs.locale, "add_to_cart", checkoutLines([item])[0]);
    setToast(item);
    window.clearTimeout(toastTimer.current);
    toastTimer.current = window.setTimeout(() => setToast(null), TOAST_MS);
  }

  function openProduct(productId: string) {
    setOpen(productId);
    window.scrollTo({ top: 0 });
  }

  const chips = activeChips(filters);
  const trust = trustLines(s, session.customer.region, prefs.locale);
  const facets = result?.facets ?? EMPTY_FACETS;
  const answeredMode = result?.atlas.mode;
  const name = session.customer.name ?? session.customer.id;

  return (
    <div className="store">
      <svg width="0" height="0" className="visually-hidden" aria-hidden="true">
        <defs>
          <linearGradient id="half-star">
            <stop offset="50%" style={{ stopColor: "var(--text)" }} />
            <stop offset="50%" style={{ stopColor: "var(--text)", stopOpacity: 0 }} />
          </linearGradient>
        </defs>
      </svg>
      <header className="store-top">
        <button type="button" className="logo-button" aria-label={s.home} onClick={() => setOpen(null)}>
          <Logo theme={prefs.theme} height={26} />
        </button>
        <form className="store-search" role="search" onSubmit={(event) => event.preventDefault()}>
          <Icon name="search" className="muted" />
          <label htmlFor="store-q" className="visually-hidden">
            {s.searchLabel}
          </label>
          <input
            id="store-q"
            value={text}
            placeholder={s.searchPlaceholder}
            autoComplete="off"
            onChange={(event) => {
              setText(event.target.value);
              setOpen(null);
            }}
          />
          <span className="modes" role="radiogroup" aria-label={s.howToSearch}>
            {MODES.map((value) => (
              <button
                key={value}
                type="button"
                role="radio"
                aria-checked={mode === value}
                title={MODE_STAGE[value]}
                className={mode === value ? "on" : ""}
                onClick={() => setMode(value)}
              >
                {value === "smart" && <Icon name="sparkles" size={15} />}
                {s.modes[value]}
              </button>
            ))}
          </span>
        </form>
        <span className="shopper">
          <span className="avatar">{initials(name)}</span>
          <span className="shopper-text">
            {name.split(" ")[0]}
            <span className="where">
              <Icon name="map-pin" size={14} />
              <span className="region">{session.customer.region}</span>
            </span>
          </span>
        </span>
        <button type="button" className="cart-button" aria-label={s.cartCount(itemCount(cart))} onClick={() => {
            setToast(null);
            setCartOpen(true);
          }}>
          <Icon name="shopping-bag" size={20} />
          <span className="cart-word">{s.cart}</span>
          {cart.length > 0 && <span className="badge">{itemCount(cart)}</span>}
        </button>
      </header>
      <nav className="catbar" aria-label={s.category}>
        <button type="button" className={filters.category.length === 0 ? "on" : ""} onClick={() => setFilters({ ...filters, category: [] })}>
          {s.all}
        </button>
        {CATEGORIES.map((category) => (
          <button
            key={category}
            type="button"
            className={filters.category.length === 1 && filters.category[0] === category ? "on" : ""}
            onClick={() => {
              setFilters({ ...filters, category: [category] });
              setOpen(null);
            }}
          >
            {s.categories[category]}
          </button>
        ))}
      </nav>
      <div className="trust">
        {(["truck", "refresh-ccw", "credit-card", "shield-check"] as const).map((icon, i) => (
          <span key={icon}>
            <Icon name={icon} size={16} />
            {trust[i]}
          </span>
        ))}
      </div>

      {open ? (
        <ProductPage
          s={s}
          session={session}
          locale={prefs.locale}
          productId={open}
          place={place}
          preferredSize={filters.size[0] ?? null}
          onOpen={openProduct}
          onAdd={add}
        />
      ) : (
        <div className="shop">
          <FilterPanel s={s} facets={facets} filters={filters} place={place} onChange={setFilters} />
          <main className="results">
            <div className="results-head">
              <h2>{result ? s.results(result.products.length) : s.loading}</h2>
              {chips.map((chip) => {
                const label = chipLabel(chip.key, chip.value, s);
                return (
                  <button key={`${chip.key}-${chip.value}`} type="button" className="chip-x" aria-label={s.remove(label)} onClick={() => setFilters(withoutChip(filters, chip))}>
                    {label}
                    <Icon name="x" size={14} />
                  </button>
                );
              })}
              {chips.length > 0 && (
                <button type="button" className="clear" onClick={() => setFilters(clearedFilters(filters))}>
                  <Icon name="rotate-ccw" size={15} />
                  {s.clearAll}
                </button>
              )}
              <span className="sort">
                <Icon name="arrow-up-down" size={15} />
                {s.sortBy} <b>{s.relevance}</b>
              </span>
            </div>
            {result && (
              <details className="atlas-strip">
                <summary>
                  <span className="atlas-k">Atlas I/O</span>
                  <span className="atlas-stage">{answeredMode ? MODE_STAGE[answeredMode] : "$match"}</span>
                  <span className="muted">{result.atlas.ms} ms · {result.products.length} docs</span>
                </summary>
                <pre>{JSON.stringify(result.atlas.pipeline, null, 2)}</pre>
              </details>
            )}
            {typed && answeredMode && answeredMode !== mode && <p className="store-note">{s.wordsOnly}</p>}
            {failed && <p className="store-note">{s.storeError}</p>}
            {result && result.products.length === 0 && <p className="store-note">{s.noResults}</p>}
            <div className="grid">
              {result?.products.map((card) => {
                const size = sizeToAdd(card, filters);
                return (
                  <ProductTile
                    key={card.id}
                    card={card}
                    s={s}
                    locale={prefs.locale}
                    place={place}
                    onOpen={() => openProduct(card.id)}
                    add={{ size, onAdd: () => size && add(card, size) }}
                  />
                );
              })}
            </div>
          </main>
        </div>
      )}

      {toast && (
        <div className="toast" role="status">
          <Icon name="check" />
          <span>{s.added(toast.name, sizeLabel(toast.size, s))}</span>
          <button
            type="button"
            className="link-button"
            onClick={() => {
              setToast(null);
              setCartOpen(true);
            }}
          >
            {s.viewCart}
          </button>
        </div>
      )}
      {cartOpen && (
        <CartDrawer
          s={s}
          session={session}
          locale={prefs.locale}
          place={place}
          cart={cart}
          purchasesLeft={purchasesLeft}
          onCart={setCart}
          onPlaced={(left) => {
            setPurchasesLeft(left);
            setCart([]);
          }}
          onClose={() => setCartOpen(false)}
        />
      )}
      {miraOpen ? (
        <MiraPanel
          t={t}
          s={s}
          conversation={conversation}
          limit={session.messages_left}
          suggestions={s.miraSuggestions}
          shopperName={name.split(" ")[0]}
          onClose={() => setMiraOpen(false)}
        />
      ) : (
        <div className="mira-fab-wrap">
          {conversation.messages.length === 0 && <div className="mira-hint">{s.miraHint}</div>}
          <button type="button" className="mira-fab" aria-label={s.askMira} onClick={() => setMiraOpen(true)}>
            <Mira size={34} onAction />
            <span className="mira-fab-text">{s.askMira}</span>
          </button>
        </div>
      )}
    </div>
  );
}

function initials(name: string): string {
  return name
    .split(" ")
    .slice(0, 2)
    .map((part) => part[0] ?? "")
    .join("")
    .toUpperCase();
}

function chipLabel(key: string, value: string, s: (typeof STORE_TEXT)["en"]): string {
  if (key === "category") return s.categories[value] ?? value;
  if (key === "color") return s.colors[value] ?? value;
  if (key === "material") return s.materials[value] ?? value;
  if (key === "waterproof") return `${s.waterproof}: ${value === "true" ? s.yes : s.no}`;
  return sizeLabel(value, s);
}
