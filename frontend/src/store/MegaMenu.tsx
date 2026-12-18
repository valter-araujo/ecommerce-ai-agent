// The category menu. On a computer: a bar of categories, each with a chevron that opens a panel (by type,
// by material, shortcuts and the region's offer); the mouse opens it too. On a phone: ☰ opens a drawer with the
// same sections as an accordion, the bar scrolls as shortcuts, and the chosen category shows its types as chips.
import { type ReactNode, useEffect, useRef, useState } from "react";
import { api, type Offer, type Session, type StoreFilters } from "../api";
import type { Locale } from "../i18n";
import { formatMoney } from "../liveFeed";
import { Icon } from "./Icon";
import type { MenuNarrowing } from "./storeLogic";
import type { StoreText } from "./storeText";

/** The catalog's shape: product types (the picture name) and materials per category, as the seed writes them. */
export const CATALOG_MENU: Record<string, { types: string[]; materials: string[]; waterproof: boolean }> = {
  outerwear: { types: ["wool-coat", "puffer", "parka", "rain-jacket"], materials: ["wool blend", "recycled nylon"], waterproof: true },
  footwear: { types: ["runner", "boot", "sneaker"], materials: ["mesh", "leather", "canvas"], waterproof: false },
  tops: { types: ["sweater", "shirt", "tee"], materials: ["merino", "linen", "organic cotton"], waterproof: false },
  bottoms: { types: ["jeans", "trousers", "shorts"], materials: ["denim", "twill", "ripstop"], waterproof: false },
  accessories: { types: ["tote", "beanie", "belt"], materials: ["canvas", "wool", "leather"], waterproof: false },
};
const CATEGORIES = Object.keys(CATALOG_MENU);
const OPEN_DELAY_MS = 150; // a mouse passing over the bar does not flash panels
const CLOSE_DELAY_MS = 250; // room to move from the bar into the panel

/** What one menu choice puts on screen. */
export interface MenuPick {
  category: string | null;
  type?: string;
  material?: string;
  waterproof?: true;
  soldOutOnly?: true;
}

interface MegaMenuProps {
  s: StoreText;
  session: Session;
  locale: Locale;
  place: string; // the region's warehouse city, in the shopper's words
  filters: StoreFilters;
  narrowing: MenuNarrowing;
  onPick: (pick: MenuPick) => void;
  onOpenProduct: (productId: string) => void;
  drawerFoot?: (close: () => void) => ReactNode; // the phone menu's last rows (my orders, the theme)
}

export function MegaMenu({ s, session, locale, place, filters, narrowing, onPick, onOpenProduct, drawerFoot }: MegaMenuProps) {
  const [panel, setPanel] = useState<string | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const offer = useRegionOffer(session, locale);
  const nav = useRef<HTMLElement>(null);
  const menuButton = useRef<HTMLButtonElement>(null);
  const timer = useRef<number>(undefined);
  const chosen = filters.category.length === 1 ? filters.category[0] : null;

  useEffect(() => {
    if (!panel) return;
    const outside = (event: MouseEvent) => nav.current?.contains(event.target as Node) || setPanel(null);
    const escape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setPanel(null);
      nav.current?.querySelector<HTMLButtonElement>(`[aria-controls="cat-panel"][aria-expanded="true"]`)?.focus();
    };
    document.addEventListener("mousedown", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("mousedown", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [panel]);
  useEffect(() => () => window.clearTimeout(timer.current), []);

  function later(next: string | null, ms: number) {
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setPanel(next), ms);
  }
  const hoverOpens = () => window.matchMedia("(hover: hover) and (pointer: fine)").matches;

  function pick(choice: MenuPick) {
    window.clearTimeout(timer.current);
    setPanel(null);
    setDrawerOpen(false);
    onPick(choice);
  }

  const onAll = filters.category.length === 0 && filters.waterproof === null && !narrowing.soldOutOnly && !narrowing.type;
  const onWaterproof = filters.category.length === 0 && filters.waterproof === true;
  return (
    <>
      <nav
        ref={nav}
        className="catbar"
        aria-label={s.category}
        onMouseEnter={() => panel && window.clearTimeout(timer.current)}
        onMouseLeave={() => panel && later(null, CLOSE_DELAY_MS)}
      >
        <button ref={menuButton} type="button" className="menu-button" aria-haspopup="dialog" onClick={() => setDrawerOpen(true)}>
          <Icon name="menu" size={18} />
          {s.menu.title}
        </button>
        <ul className="cat-list">
          <li>
            <button type="button" className={onAll ? "on" : ""} aria-pressed={onAll} onClick={() => pick({ category: null })}>
              {s.all}
            </button>
          </li>
          {CATEGORIES.map((category) => (
            <li
              key={category}
              className="cat-item"
              onMouseEnter={() => hoverOpens() && later(category, panel ? 0 : OPEN_DELAY_MS)}
            >
              <button type="button" className={chosen === category ? "on" : ""} aria-pressed={chosen === category} onClick={() => pick({ category })}>
                {s.categories[category]}
              </button>
              <button
                type="button"
                className="cat-more"
                aria-expanded={panel === category}
                aria-controls="cat-panel"
                aria-label={s.menu.moreIn(s.categories[category])}
                onClick={() => setPanel(panel === category ? null : category)}
              >
                <Icon name="chevron-down" size={14} />
              </button>
            </li>
          ))}
          <li className="cat-sep" aria-hidden="true" />
          <li>
            <button type="button" className={onWaterproof ? "on" : ""} aria-pressed={onWaterproof} onClick={() => pick({ category: null, waterproof: true })}>
              <Icon name="droplets" size={15} />
              {s.menu.waterproof}
            </button>
          </li>
          <li>
            <button type="button" className={narrowing.soldOutOnly ? "on" : ""} aria-pressed={narrowing.soldOutOnly} onClick={() => pick({ category: null, soldOutOnly: true })}>
              <Icon name="bell" size={15} />
              {s.menu.soldOut}
            </button>
          </li>
        </ul>
        {panel && (
          <CategoryPanel s={s} locale={locale} place={place} category={panel} narrowing={narrowing} offer={offer} onPick={pick} onOpenProduct={(id) => {
              setPanel(null);
              onOpenProduct(id);
            }} />
        )}
      </nav>
      {chosen && <TypeRow s={s} category={chosen} narrowing={narrowing} onPick={pick} />}
      {drawerOpen && (
        <MenuDrawer
          s={s}
          chosen={chosen}
          narrowing={narrowing}
          onAll={onAll}
          onPick={pick}
          foot={drawerFoot?.(() => setDrawerOpen(false))}
          onClose={() => {
            setDrawerOpen(false);
            requestAnimationFrame(() => menuButton.current?.focus());
          }}
        />
      )}
    </>
  );
}

/** The region's offer (the live-purchase product); hidden when there is none or purchase is off. */
function useRegionOffer(session: Session, locale: Locale): Offer | null {
  const [offer, setOffer] = useState<Offer | null>(null);
  useEffect(() => {
    api
      .offer(session.session_id, locale)
      .then((answer) => setOffer(answer.offer))
      .catch(() => setOffer(null));
  }, [session.session_id, locale]);
  return offer;
}

interface PanelProps {
  s: StoreText;
  locale: Locale;
  place: string;
  category: string;
  narrowing: MenuNarrowing;
  offer: Offer | null;
  onPick: (pick: MenuPick) => void;
  onOpenProduct: (productId: string) => void;
}

function CategoryPanel({ s, locale, place, category, narrowing, offer, onPick, onOpenProduct }: PanelProps) {
  const shape = CATALOG_MENU[category];
  const label = s.categories[category];
  return (
    <div id="cat-panel" className="cat-panel" role="region" aria-label={label}>
      <section>
        <h3>{s.menu.byType}</h3>
        {shape.types.map((type) => (
          <button key={type} type="button" className={narrowing.type === type ? "on" : ""} aria-pressed={narrowing.type === type} onClick={() => onPick({ category, type })}>
            {s.menu.types[type] ?? type}
          </button>
        ))}
        <button type="button" className="see-all" onClick={() => onPick({ category })}>
          {s.menu.seeAll(label)}
          <Icon name="chevron-right" size={15} />
        </button>
      </section>
      <section>
        <h3>{s.menu.byMaterial}</h3>
        {shape.materials.map((material) => (
          <button key={material} type="button" onClick={() => onPick({ category, material })}>
            {s.materials[material] ?? material}
          </button>
        ))}
      </section>
      <section>
        <h3>{s.menu.shortcuts}</h3>
        {shape.waterproof && (
          <button type="button" onClick={() => onPick({ category, waterproof: true })}>
            <Icon name="droplets" size={15} />
            {s.menu.waterproofIn(label)}
          </button>
        )}
        <button type="button" onClick={() => onPick({ category, soldOutOnly: true })}>
          <Icon name="bell" size={15} />
          {s.menu.soldOut}
        </button>
      </section>
      {offer && (
        <section className="cat-offer">
          <h3>{s.menu.offerIn(place)}</h3>
          <strong>{offer.name}</strong>
          <span className="price">{formatMoney(offer.price, offer.currency, locale)}</span>
          <span className={offer.low_stock ? "units low" : "units muted"}>{s.menu.unitsIn(offer.available, place, offer.low_stock)}</span>
          <button type="button" className="secondary" onClick={() => onOpenProduct(offer.product_id)}>
            {s.menu.seeOffer}
          </button>
        </section>
      )}
    </div>
  );
}

/** Phone: the chosen category's types as chips under the bar (the computer has the panel). */
function TypeRow({ s, category, narrowing, onPick }: { s: StoreText; category: string; narrowing: MenuNarrowing; onPick: (pick: MenuPick) => void }) {
  return (
    <div className="type-row" role="group" aria-label={s.menu.byType}>
      <button type="button" className={narrowing.type === null ? "on" : ""} aria-pressed={narrowing.type === null} onClick={() => onPick({ category })}>
        {s.menu.allTypes}
      </button>
      {CATALOG_MENU[category].types.map((type) => (
        <button key={type} type="button" className={narrowing.type === type ? "on" : ""} aria-pressed={narrowing.type === type} onClick={() => onPick({ category, type })}>
          {s.menu.types[type] ?? type}
        </button>
      ))}
    </div>
  );
}

interface DrawerProps {
  s: StoreText;
  chosen: string | null;
  narrowing: MenuNarrowing;
  onAll: boolean;
  onPick: (pick: MenuPick) => void;
  onClose: () => void;
  foot?: ReactNode;
}

/** Phone: the whole menu in a drawer, one category open at a time. */
function MenuDrawer({ s, chosen, narrowing, onAll, onPick, onClose, foot }: DrawerProps) {
  const [expanded, setExpanded] = useState<string | null>(chosen);
  const close = useRef<HTMLButtonElement>(null);
  const drawer = useRef<HTMLDivElement>(null);
  useEffect(() => {
    close.current?.focus();
    const scroll = document.body.style.overflow;
    document.body.style.overflow = "hidden"; // the page behind stays put
    const keys = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
      if (event.key === "Tab" && drawer.current) keepFocusInside(drawer.current, event);
    };
    document.addEventListener("keydown", keys);
    return () => {
      document.body.style.overflow = scroll;
      document.removeEventListener("keydown", keys);
    };
  }, [onClose]);

  return (
    <div className="menu-backdrop" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <div ref={drawer} className="menu-drawer" role="dialog" aria-modal="true" aria-label={s.menu.title}>
        <div className="menu-drawer-head">
          <h2>{s.menu.title}</h2>
          <button ref={close} type="button" className="ghost-x" aria-label={s.menu.close} onClick={onClose}>
            <Icon name="x" size={20} />
          </button>
        </div>
        <button type="button" className={onAll ? "drawer-row on" : "drawer-row"} aria-pressed={onAll} onClick={() => onPick({ category: null })}>
          {s.all}
        </button>
        {CATEGORIES.map((category) => (
          <div key={category} className="drawer-group">
            <button
              type="button"
              className={chosen === category ? "drawer-row on" : "drawer-row"}
              aria-expanded={expanded === category}
              onClick={() => setExpanded(expanded === category ? null : category)}
            >
              {s.categories[category]}
              <Icon name={expanded === category ? "minus" : "plus"} size={16} />
            </button>
            {expanded === category && (
              <div className="drawer-sub">
                <button type="button" className="see-all" onClick={() => onPick({ category })}>
                  {s.menu.seeAll(s.categories[category])}
                </button>
                {CATALOG_MENU[category].types.map((type) => (
                  <button
                    key={type}
                    type="button"
                    className={chosen === category && narrowing.type === type ? "on" : ""}
                    aria-pressed={chosen === category && narrowing.type === type}
                    onClick={() => onPick({ category, type })}
                  >
                    {s.menu.types[type] ?? type}
                  </button>
                ))}
              </div>
            )}
          </div>
        ))}
        <button type="button" className="drawer-row" onClick={() => onPick({ category: null, waterproof: true })}>
          <span>
            <Icon name="droplets" size={16} />
            {s.menu.waterproof}
          </span>
        </button>
        <button type="button" className="drawer-row" onClick={() => onPick({ category: null, soldOutOnly: true })}>
          <span>
            <Icon name="bell" size={16} />
            {s.menu.soldOut}
          </span>
        </button>
        {foot}
      </div>
    </div>
  );
}

/** A modal keeps Tab and Shift+Tab inside it (WCAG 2.4.3). */
function keepFocusInside(box: HTMLElement, event: KeyboardEvent) {
  const focusable = box.querySelectorAll<HTMLElement>("button:not([disabled]), a[href], input, [tabindex]:not([tabindex='-1'])");
  const first = focusable[0];
  const last = focusable[focusable.length - 1];
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault();
    first.focus();
  }
}
