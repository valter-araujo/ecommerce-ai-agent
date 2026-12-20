// The store window (/loja): search in three modes, filters, product page, similar products and Mira.
// The cart drawer places the order in one Atlas transaction (CartDrawer).
import { BrandIcon } from "../components/BrandMarks";
import { Hint } from "../components/Hint";
import { useEffect, useMemo, useRef, useState } from "react";
import { api, type AppVersion, type Fusion, GUEST_ID, storeCart, type ShopperProfile, type Facets, type ProductCard, type SearchMode, type SearchResult, type Session } from "../api";
import { useConversation } from "../conversation";
import { countryName } from "../screens/Welcome";
import type { Messages } from "../i18n";
import type { Preferences } from "../preferences";
import { Logo } from "../components/Logo";
import { type CartItem, checkoutLines, colorToAdd, itemCount, itemOf, repriced, sameVariant, savedCart, saveCart, withItem } from "./cart";
import { CartDrawer } from "./CartDrawer";
import { currencyOf } from "./pricing";
import { FilterPanel } from "./FilterPanel";
import { Icon } from "./Icon";
import { Mira } from "./Mira";
import { MiraPanel } from "./MiraPanel";
import { AccountPage } from "./AccountPage";
import { OrdersPage } from "./OrdersPage";
import { ProductPage } from "./ProductPage";
import { ProductTile } from "./ProductTile";
import { type FavoriteChange, type FavoriteTarget, useFavorites } from "./useFavorites";
import { flatSearch, movesBetween, whyOf } from "./whyResult";
import { FUSION_STAGE, FusionSwitch } from "./WhyResult";
import { LanguageMenu } from "./LanguageMenu";
import { MegaMenu, type MenuPick } from "./MegaMenu";
import { MODE_STAGE, ModeTip, SearchModeHelp } from "./SearchModeHelp";
import { type AccountSection, ShopperSwitch } from "./ShopperSwitch";
import { ThemeChoices, ThemeMenu } from "./ThemeMenu";
import { WhatsAppLogo } from "./WhatsAppLogo";
import { WhatsAppSim } from "./WhatsAppSim";
import {
  activeChips,
  clearedFilters,
  EMPTY_FILTERS,
  mySize,
  narrowed,
  NO_NARROWING,
  sizeLabel,
  sizeToAdd,
  soldOutLast,
  trustLines,
  withoutChip,
} from "./storeLogic";
import { rememberScroll, useBrowserHistory } from "./browserHistory";
import { inRegion, STORE_TEXT, type StoreText } from "./storeText";
import { OUTAGE_RETRY_MS, type Outage, outageOf } from "../outage";
import { OutageNotice } from "./OutageNotice";
import "./store.css";

const MODES: SearchMode[] = ["exact", "smart", "combined"];
const EMPTY_FACETS: Facets = { category: {}, color: {}, size: {}, material: {} };
const TOAST_MS = 3500;
const TYPE_PAUSE_MS = 350;
const MOVES_SHOWN_MS = 2500; // how long a card shows ↑2 / ↓1 after «Combinar por» changes
const FUSION_KEY = "store.fusion";
const DEMO_KEY = "store.demo";
const NO_PROFILE: ShopperProfile = { sizes: { clothing: null, shoe: null }, categories: [], atlas: { ms: 0, sources: [] } };

interface StoreProps {
  t: Messages;
  prefs: Preferences;
  session: Session;
  onSwitch: (customerId: string) => void; // another demo customer: a new session in their region
  onSignIn: (customerId: string) => void; // the visitor says who they are: same session, cart kept
}

type StorePage = "shop" | "account";

/** null = the search answered; an outage names the part that is out; "other" = any other failure. */
type Failure = Outage | "other" | null;

export function Store({ t, prefs, session, onSwitch, onSignIn }: StoreProps) {
  const s = STORE_TEXT[prefs.locale];
  const place = inRegion(session.customer.region, prefs.locale);
  const [text, setText] = useState("");
  const [typed, setTyped] = useState("");
  const [mode, setMode] = useState<SearchMode>("combined");
  const [fusion, setFusion] = useSavedChoice<Fusion>(FUSION_KEY, "rank", fusionFromLink);
  // Demo mode (approved 19/12): «Por que aqui?» with ranks or scores and «Combinar por» on screen.
  // Off for an ordinary shopper: the list just reorders, with no numbers, as in any store.
  const [demo, setDemo] = useSavedChoice<"on" | "off">(DEMO_KEY, "off", demoFromLink);
  const fusedBy: Fusion = demo === "on" ? fusion : "rank"; // a shopper never stays on the presenter's choice
  const [moves, setMoves] = useState<Record<string, number>>({}); // ↑/↓ on the cards for a moment after a switch
  const [announced, setAnnounced] = useState("");
  const beforeSwitch = useRef<ProductCard[] | null>(null);
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [narrowing, setNarrowing] = useState(NO_NARROWING);
  const [result, setResult] = useState<SearchResult | null>(null);
  const [failure, setFailure] = useState<Failure>(null); // why the last search came back empty
  const [attempt, setAttempt] = useState(0); // bumped to search again while a part is out
  const [open, setOpen] = useState<string | null>(null);
  const [cart, setCart] = useState<CartItem[]>(() => savedCart(session.session_id));
  const [cartOpen, setCartOpen] = useState(false);
  const [purchasesLeft, setPurchasesLeft] = useState(session.purchases_left);
  const [toast, setToast] = useState<CartItem | null>(null);
  const [miraOpen, setMiraOpen] = useState(false);
  const [page, setPage] = useState<StorePage>("shop");
  const [whyOpen, setWhyOpen] = useState<string | null>(null); // the card whose «Por que aqui?» is open
  const [section, setSection] = useState<AccountSection>("orders");
  const ordersOpen = page === "account" && section === "orders";
  const [whatsAppOpen, setWhatsAppOpen] = useState(false);
  const whatsAppButton = useRef<HTMLButtonElement>(null);
  const [shopperOpen, setShopperOpen] = useState(false);
  const [switching, setSwitching] = useState(false); // «Trocar cliente» from «Minha conta»
  const guest = session.customer.id === GUEST_ID;
  /** Buying and talking to Mira need a customer: a visitor is sent to the sign-in list first. */
  const signedInOr = (action: () => void) => (guest ? setShopperOpen(true) : action());
  const favorites = useFavorites(session, prefs.locale, guest);
  const [favoriteNote, setFavoriteNote] = useState<FavoriteChange | null>(null);
  const tucked = useTuckedOnScrollDown();
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [profile, setProfile] = useState<ShopperProfile>(NO_PROFILE);
  const conversation = useConversation(session, prefs.locale);
  const toastTimer = useRef<number>(undefined);
  const resultsTitle = useRef<HTMLHeadingElement>(null);

  // Search as the shopper types, after a short pause.
  useEffect(() => {
    const timer = window.setTimeout(() => setTyped(text.trim()), TYPE_PAUSE_MS);
    return () => window.clearTimeout(timer);
  }, [text]);

  // What Mira remembers and what the shopper bought; asked again after each answer, since she may have learned a size.
  const answers = conversation.messages.length;
  useEffect(() => {
    api
      .profile(session.session_id)
      .then(setProfile)
      .catch(() => setProfile(NO_PROFILE));
  }, [session.session_id, answers]);
  const preferKey = profile.categories.join(",");

  useEffect(() => {
    let current = true;
    let retry: number | undefined;
    // Atlas down makes a search wait the driver's 15 s: the health board knows at once, so say it now.
    api
      .health()
      .then((health) => {
        if (current && health.components?.atlas?.state === "down") setFailure((shown) => shown ?? "atlas");
      })
      .catch(() => undefined); // the search below names the API when it does not answer
    api
      .search(session.session_id, typed, mode, prefs.locale, filters, typed ? [] : preferKey.split(",").filter(Boolean), fusedBy)
      .then((answer) => {
        if (!current) return;
        setFailure(null);
        setResult(answer);
        const before = beforeSwitch.current;
        beforeSwitch.current = null;
        if (before) {
          setMoves(movesBetween(before, answer.products));
          setAnnounced(s.why.reordered(answer.atlas.fused_by === "score" ? s.why.byScore : s.why.byRank));
        }
      })
      .catch((error: unknown) => {
        if (!current) return;
        const outage = outageOf(error);
        setFailure(outage ?? "other");
        setAnnounced("");
        if (outage) retry = window.setTimeout(() => setAttempt((n) => n + 1), OUTAGE_RETRY_MS);
      });
    return () => {
      current = false;
      window.clearTimeout(retry);
    };
  }, [session.session_id, typed, mode, prefs.locale, filters, preferKey, fusedBy, attempt]);

  useEffect(() => {
    if (Object.keys(moves).length === 0) return;
    const timer = window.setTimeout(() => setMoves({}), MOVES_SHOWN_MS);
    return () => window.clearTimeout(timer);
  }, [moves]);

  function switchFusion(next: Fusion) {
    if (next === fusion) return;
    beforeSwitch.current = result?.products ?? null;
    setFusion(next);
  }

  useEffect(() => saveCart(session.session_id, cart), [session.session_id, cart]);

  // A cart filled as another shopper (the guest, or someone in another region) follows this shopper's currency.
  useEffect(() => {
    const currency = currencyOf(session.customer.region);
    const stale = cart.filter((line) => line.currency !== currency);
    if (stale.length === 0) return;
    let cancelled = false;
    void Promise.all(stale.map((line) => api.product(session.session_id, line.productId, prefs.locale).then((detail) => repriced(line, detail.product))))
      .then((fresh) => {
        if (cancelled) return;
        setCart((lines) => lines.map((line) => fresh.find((item) => sameVariant(item, line)) ?? line));
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once per shopper: Store remounts on sign-in
  }, [session.session_id, session.customer.region]);

  function add(card: ProductCard, size: string, color = colorToAdd(card, size)) {
    const item = itemOf(card, color, size);
    setCart((lines) => withItem(lines, item));
    storeCart.step(session.session_id, prefs.locale, "add_to_cart", checkoutLines([item])[0]);
    setFavoriteNote(null);
    setToast(item);
    window.clearTimeout(toastTimer.current);
    toastTimer.current = window.setTimeout(() => setToast(null), TOAST_MS);
  }

  /** The heart, from a tile, the product page or «Minha conta»: a visitor signs in first. */
  function toggleFavorite(target: FavoriteTarget) {
    signedInOr(() => {
      void favorites.toggle(target).then((change) => {
        if (!change) return;
        setToast(null);
        setFavoriteNote(change);
        window.clearTimeout(toastTimer.current);
        toastTimer.current = window.setTimeout(() => setFavoriteNote(null), TOAST_MS);
      });
    });
  }
  const favoriteOf = (card: ProductCard): FavoriteTarget => ({ id: card.id, name: card.name, image: card.image, color: card.colors[0] ?? null });

  /** A menu choice starts a fresh browse: no typed words, no other filters (the in-stock switch stays). */
  function pickFromMenu(pick: MenuPick) {
    setPage("shop");
    setText("");
    setTyped("");
    setFilters({
      ...clearedFilters(filters),
      in_stock: pick.soldOutOnly ? false : filters.in_stock,
      category: pick.category ? [pick.category] : [],
      material: pick.material ? [pick.material] : [],
      waterproof: pick.waterproof ?? null,
    });
    setNarrowing({ type: pick.type ?? null, soldOutOnly: pick.soldOutOnly ?? false });
    setOpen(null);
    requestAnimationFrame(() => resultsTitle.current?.focus({ preventScroll: true })); // keyboard users land on what they chose
  }

  /** «Minha conta» at one section, each its own screen; «Meus pedidos» is also the header's «Devoluções e Pedidos». */
  function showAccount(section: AccountSection) {
    setOpen(null);
    setSection(section);
    setPage("account");
    rememberScroll();
    window.scrollTo({ top: 0 });
  }

  const showOrders = () => showAccount("orders");

  function askMira(text: string) {
    signedInOr(() => {
      setMiraOpen(true);
      conversation.send(text);
    });
  }

  function openProduct(productId: string) {
    setPage("shop");
    setOpen(productId);
    rememberScroll();
    window.scrollTo({ top: 0 });
  }

  // Each screen is an entry of the browser history, so the phone's back and forward move inside the store.
  const view = useMemo(
    () => ({ page, open, section, cartOpen, typed, filters, narrowing }),
    [page, open, section, cartOpen, typed, filters, narrowing],
  );
  const pendingScroll = useRef<number | null>(null);
  useBrowserHistory(view, (back, scrollY) => {
    pendingScroll.current = scrollY;
    setPage(back.page);
    setOpen(back.open);
    setSection(back.section);
    setCartOpen(back.cartOpen);
    setText(back.typed);
    setTyped(back.typed);
    setFilters(back.filters);
    setNarrowing(back.narrowing);
  });
  // Back on the list: where the shopper was, once the list is there.
  useEffect(() => {
    if (pendingScroll.current === null || !result) return;
    const top = pendingScroll.current;
    pendingScroll.current = null;
    requestAnimationFrame(() => window.scrollTo({ top })); // after the list has its height
  }, [view, result]);

  const chips = activeChips(filters);
  const trust = trustLines(s, session.customer.region, prefs.locale);
  const facets = result?.facets ?? EMPTY_FACETS;
  const answeredMode = result?.atlas.mode;
  const shown = result ? narrowed(result.products, narrowing) : null;
  const shelves = shown ? soldOutLast(shown) : null;
  const tile = (card: ProductCard) => {
    const size = sizeToAdd(card, filters, mySize(card, profile.sizes));
    const position = (result?.products.findIndex((product) => product.id === card.id) ?? -1) + 1;
    const by = result?.atlas.fused_by ?? "rank";
    const found = whyOf(card, by);
    const why =
      demo === "on" && answeredMode === "combined" && found && result
        ? {
            by,
            found,
            moved: moves[card.id] ?? 0,
            flat: by === "score" ? flatSearch(result.products) : null,
            position,
            total: result.products.length,
            fusion: result.atlas.fusion ?? null,
            open: whyOpen === card.id,
            onToggle: () => setWhyOpen(whyOpen === card.id ? null : card.id),
          }
        : undefined;
    return (
      <ProductTile
        key={card.id}
        card={card}
        s={s}
        locale={prefs.locale}
        place={place}
        onOpen={() => openProduct(card.id)}
        add={{ size, onAdd: () => size && add(card, size) }}
        why={why}
        favorite={{ on: favorites.has(card.id), onToggle: () => toggleFavorite(favoriteOf(card)) }}
      />
    );
  };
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
        <span className="deliver">
          <Icon name="map-pin" size={18} />
          <span className="header-two">
            <span className="small muted">{s.deliverTo}</span>
            <b>{countryName(session.customer.country, prefs.locale) ?? place}</b>
          </span>
        </span>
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
              setPage("shop");
            }}
          />
          <span className="modes" role="radiogroup" aria-label={s.howToSearch}>
            {MODES.map((value) => (
              <button
                key={value}
                type="button"
                role="radio"
                aria-checked={mode === value}
                aria-describedby={`mode-tip-${value}`}
                className={mode === value ? "on" : ""}
                onClick={() => setMode(value)}
              >
                {value === "smart" && <Icon name="sparkles" size={13} />}
                {s.modes[value]}
                <ModeTip s={s} mode={value} />
              </button>
            ))}
            <SearchModeHelp s={s} current={mode} />
          </span>
        </form>
        <LanguageMenu s={s} prefs={prefs} />
        <ThemeMenu t={t} prefs={prefs} />
        <ShopperSwitch
          s={s}
          me={guest ? null : session.customer}
          locale={prefs.locale}
          open={shopperOpen}
          onOpen={(open) => {
            setShopperOpen(open);
            if (!open) setSwitching(false);
          }}
          onPick={guest ? onSignIn : onSwitch}
          onAccount={showAccount}
          listFirst={switching}
        />
        <button type="button" className="header-link" aria-pressed={ordersOpen} onClick={showOrders}>
          <span className="header-two">
            <span className="small muted">{s.returnsOrders[0]}</span>
            <b>{s.returnsOrders[1]}</b>
          </span>
        </button>
        <button type="button" className="cart-button" title={s.cart} aria-label={s.cartCount(itemCount(cart))} onClick={() => {
            setToast(null);
            setCartOpen(true);
          }}>
          <Icon name="handbag" size={20} />
          <span className="cart-word">{s.cart}</span>
          {cart.length > 0 && <span className="badge">{itemCount(cart)}</span>}
        </button>
      </header>
      <MegaMenu
        s={s}
        session={session}
        locale={prefs.locale}
        place={place}
        filters={filters}
        narrowing={narrowing}
        onPick={pickFromMenu}
        onOpenProduct={openProduct}
        drawerFoot={(close) => (
          <>
            <button
              type="button"
              className="drawer-row"
              onClick={() => {
                close();
                showOrders();
              }}
            >
              <span>
                <Icon name="package" size={16} />
                {s.returnsOrders.join(" ")}
              </span>
            </button>
            <ThemeChoices t={t} prefs={prefs} />
          </>
        )}
      />
      {page === "shop" && (
      <div className="trust">
        {(["truck", "refresh-ccw", "credit-card", "shield-check"] as const).map((icon, i) => (
          <span key={icon}>
            <Icon name={icon} size={16} />
            {trust[i]}
          </span>
        ))}
      </div>
      )}

      {open ? (
        <ProductPage
          s={s}
          session={session}
          locale={prefs.locale}
          productId={open}
          place={place}
          preferredSize={filters.size[0] ?? null}
          mySizes={profile.sizes}
          onOpen={openProduct}
          onAdd={add}
          signedInOr={signedInOr}
          onAskMira={askMira}
          isFavorite={favorites.has}
          onToggleFavorite={(card) => toggleFavorite(favoriteOf(card))}
          onBrowse={(category) => pickFromMenu({ category })}
        />
      ) : page === "account" && guest ? (
        <OrdersPage
          s={s}
          session={session}
          locale={prefs.locale}
          guest
          onSignIn={() => setShopperOpen(true)}
          onShop={() => setPage("shop")}
          onOpenProduct={openProduct}
          onAskMira={askMira}
        />
      ) : page === "account" ? (
        <AccountPage
          s={s}
          session={session}
          locale={prefs.locale}
          section={section}
          onSection={showAccount}
          onShop={() => setPage("shop")}
          onSoldOut={() => pickFromMenu({ category: null, soldOutOnly: true })}
          favorites={favorites.list}
          favoritesAtlas={favorites.atlas}
          onRemoveFavorite={(favorite) =>
            toggleFavorite({ id: favorite.product_id, name: favorite.name, image: favorite.image, color: favorite.color })
          }
          onOpenProduct={openProduct}
          onAskMira={askMira}
          onSwitch={() => {
            window.scrollTo({ top: 0 });
            setSwitching(true);
            setShopperOpen(true);
          }}
        />
      ) : (
        <div className="shop">
          <FilterPanel
            s={s}
            facets={facets}
            filters={filters}
            place={place}
            onChange={setFilters}
            sheet={{ open: filtersOpen, results: shown?.length ?? 0, onClose: () => setFiltersOpen(false) }}
          />
          <main className="results">
            <div className="results-head">
              <h2 ref={resultsTitle} tabIndex={-1}>{shown ? s.results(shown.length) : failure && failure !== "other" ? s.outage.title[failure] : s.loading}</h2>
              <button type="button" className="filters-button" onClick={() => setFiltersOpen(true)}>
                <Icon name="sliders-horizontal" size={16} />
                {s.filters}
                {chips.length > 0 && <span className="badge">{chips.length}</span>}
              </button>
              {chips.map((chip) => {
                const label = chipLabel(chip.key, chip.value, s);
                return (
                  <button key={`${chip.key}-${chip.value}`} type="button" className="chip-x" aria-label={s.remove(label)} onClick={() => setFilters(withoutChip(filters, chip))}>
                    {label}
                    <Icon name="x" size={14} />
                  </button>
                );
              })}
              {narrowing.type && (
                <button type="button" className="chip-x" aria-label={s.remove(s.menu.types[narrowing.type] ?? narrowing.type)} onClick={() => setNarrowing({ ...narrowing, type: null })}>
                  {s.menu.types[narrowing.type] ?? narrowing.type}
                  <Icon name="x" size={14} />
                </button>
              )}
              {narrowing.soldOutOnly && (
                <button type="button" className="chip-x" aria-label={s.remove(s.menu.soldOut)} onClick={() => setNarrowing({ ...narrowing, soldOutOnly: false })}>
                  {s.menu.soldOut}
                  <Icon name="x" size={14} />
                </button>
              )}
              {(chips.length > 0 || narrowing.type || narrowing.soldOutOnly) && (
                <button type="button" className="clear" onClick={() => {
                  setFilters(clearedFilters(filters));
                  setNarrowing(NO_NARROWING);
                }}>
                  <Icon name="rotate-ccw" size={15} />
                  {s.clearAll}
                </button>
              )}
              <span className="sort">
                <Icon name="arrow-up-down" size={15} />
                {s.sortBy} <b>{s.relevance}</b>
              </span>
            </div>
            {!typed && filters.category.length === 0 && !narrowing.type && !narrowing.soldOutOnly && <ForYou s={s} profile={profile} />}
            {result && (
              <details className="atlas-strip">
                <summary>
                  <span className="atlas-k">
            <Hint text={s.atlasHint} note={s.demoOnly} focusable={false} align="start">
              <BrandIcon brand="mongodb" size={14} />
            </Hint>
            {s.queryPath}
          </span>
                  <span className="atlas-stage">{answeredMode === "combined" ? FUSION_STAGE[result.atlas.fused_by ?? "rank"] : answeredMode ? MODE_STAGE[answeredMode] : "$match"}</span>
                  <span className="muted">{result.atlas.ms} ms · {result.products.length} docs</span>
                  {answeredMode === "combined" && result.atlas.fusion && (
                    <span className="muted fusion-note">
                      {s.why.strip(result.atlas.fusion.words, result.atlas.fusion.meaning, result.atlas.fusion.both)}
                    </span>
                  )}
                </summary>
                <pre>{JSON.stringify(result.atlas.pipeline, null, 2)}</pre>
              </details>
            )}
            {result && answeredMode === "combined" && (
              <div className="demo-row">
                <label className="demo-toggle">
                  <input type="checkbox" role="switch" checked={demo === "on"} onChange={(event) => setDemo(event.target.checked ? "on" : "off")} />
                  {s.why.demoMode}
                </label>
                {demo === "on" && <FusionSwitch s={s} value={fusion} onChange={switchFusion} />}
              </div>
            )}
            <p className="visually-hidden" aria-live="polite">{announced}</p>
            {typed && answeredMode && answeredMode !== mode && <p className="store-note">{s.wordsOnly}</p>}
            {failure === "other" && <p className="store-note">{s.storeError}</p>}
            {failure && failure !== "other" && <OutageNotice s={s} outage={failure} />}
            {shown && shown.length === 0 && <p className="store-note">{s.noResults}</p>}
            {shelves && (
              <div className="grid">
                {shelves.inStock.map(tile)}
                {shelves.soldOut.length > 0 && <h3 className="grid-sep">{s.soldOutSection(place)}</h3>}
                {shelves.soldOut.map(tile)}
              </div>
            )}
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
      {favoriteNote && (
        <div className="toast fav-toast" role="status">
          <Icon name="heart" className={favoriteNote.saved ? "filled" : undefined} />
          <span>{favoriteNote.saved ? s.savedToFavorites(favoriteNote.name) : s.removedFromFavorites(favoriteNote.name)}</span>
          <span className="toast-atlas">
            <Hint text={s.atlasHint} focusable={false}>
              <BrandIcon brand="mongodb" size={13} />
            </Hint>
            <code>{favoriteNote.write}</code>
            <span className="muted">{favoriteNote.ms} ms</span>
          </span>
          {favoriteNote.saved && (
            <button
              type="button"
              className="link-button"
              onClick={() => {
                setFavoriteNote(null);
                showAccount("favorites");
              }}
            >
              {s.seeFavorites}
            </button>
          )}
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
          onSignIn={
            guest
              ? () => {
                  setCartOpen(false);
                  setShopperOpen(true);
                }
              : undefined
          }
        />
      )}
      <StoreFooter s={s} locale={prefs.locale} />
      {whatsAppOpen && (
        <WhatsAppSim
          t={t}
          s={s}
          session={session}
          locale={prefs.locale}
          theme={prefs.theme}
          suggestions={s.miraSuggestions}
          onClose={() => {
            setWhatsAppOpen(false);
            requestAnimationFrame(() => whatsAppButton.current?.focus());
          }}
        />
      )}
      {miraOpen ? (
        <MiraPanel
          t={t}
          s={s}
          conversation={conversation}
          suggestions={s.miraSuggestions}
          shopperName={name.split(" ")[0]}
          onClose={() => setMiraOpen(false)}
        />
      ) : (
        <div className={tucked ? "mira-fab-wrap tucked" : "mira-fab-wrap"}>
          <div className="fab-row">
          <button
            ref={whatsAppButton}
            type="button"
            className="whatsapp-fab"
            aria-label={s.whatsapp.open}
            aria-haspopup="dialog"
            onClick={() => signedInOr(() => setWhatsAppOpen(true))}
          >
            <WhatsAppLogo />
            <span className="whatsapp-fab-text">{s.whatsapp.open}</span>
          </button>
          <button type="button" className="mira-fab" aria-label={s.askMira} title={s.miraHint} onClick={() => signedInOr(() => setMiraOpen(true))}>
            <Mira size={26} onAction />
            <span className="mira-fab-text">{s.askMira}</span>
          </button>
          </div>
        </div>
      )}
    </div>
  );
}

/** "Mira remembers: wears M · shoe 38. Opening on Outerwear and Tops, from your orders." */
function ForYou({ s, profile }: { s: StoreText; profile: ShopperProfile }) {
  const { clothing, shoe } = profile.sizes;
  const sizes = [clothing && s.wears(clothing), shoe && s.shoeSize(shoe)].filter(Boolean).join(" · ");
  const categories = profile.categories.slice(0, 2).map((category) => s.categories[category] ?? category);
  if (!sizes && categories.length === 0) return null;
  return (
    <p className="for-you">
      <Mira size={22} />
      <span>
        {sizes && <>{s.miraRemembers(sizes)} </>}
        {categories.length > 0 && s.openingOn(categories)}
      </span>
      <span className="for-you-source">{profile.atlas.sources.join(" + ")}</span>
    </p>
  );
}


function chipLabel(key: string, value: string, s: (typeof STORE_TEXT)["en"]): string {
  if (key === "category") return s.categories[value] ?? value;
  if (key === "color") return s.colors[value] ?? value;
  if (key === "material") return s.materials[value] ?? value;
  if (key === "waterproof") return `${s.waterproof}: ${value === "true" ? s.yes : s.no}`;
  return sizeLabel(value, s);
}

/** Which release is on screen: a quiet line at the bottom, so a bug report can name it. */
function StoreFooter({ s, locale }: { s: StoreText; locale: string }) {
  const [release, setRelease] = useState<AppVersion | null>(null);
  useEffect(() => {
    api.version().then(setRelease).catch(() => setRelease(null));
  }, []);
  const when = release && new Date(release.started_at).toLocaleString(locale, { dateStyle: "short", timeStyle: "short" });
  return (
    <footer className="store-foot">
      MyOnlineRetail · {s.syntheticDemo}
      {release && when && ` · ${s.release(release.version, when)}`}
    </footer>
  );
}

/** A choice that survives a new search and a reload; the link can set it (?fusao=nota, ?demo=1). */
function useSavedChoice<T extends string>(key: string, fallback: T, fromLink: (asked: URLSearchParams) => T | null) {
  const [value, setValue] = useState<T>(() => fromLink(new URLSearchParams(location.search)) ?? ((localStorage.getItem(key) as T | null) ?? fallback));
  const choose = (next: T) => {
    localStorage.setItem(key, next);
    setValue(next);
  };
  return [value, choose] as const;
}

const fusionFromLink = (asked: URLSearchParams): Fusion | null =>
  asked.get("fusao") === "nota" || asked.get("fusion") === "score" ? "score" : asked.get("fusao") === "posicao" ? "rank" : null;
const demoFromLink = (asked: URLSearchParams): "on" | "off" | null => (asked.has("demo") ? (asked.get("demo") === "0" ? "off" : "on") : null);

/** The floating buttons step aside while the page scrolls down, and come back on the way up. */
function useTuckedOnScrollDown(): boolean {
  const [tucked, setTucked] = useState(false);
  useEffect(() => {
    let last = window.scrollY;
    const onScroll = () => {
      const now = window.scrollY;
      if (Math.abs(now - last) < 8) return;
      setTucked(now > last && now > 120);
      last = now;
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);
  return tucked;
}
