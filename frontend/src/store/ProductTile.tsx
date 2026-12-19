// One product in the grid: drawing, name, rating, price, installment, stock in the region and the add button.
import type { ProductCard } from "../api";
import type { Locale } from "../i18n";
import { formatMoney } from "../liveFeed";
import { PRODUCT_COLOR, ProductArt } from "./art";
import { Icon } from "./Icon";
import { installment, sizeLabel, stockLevel } from "./storeLogic";
import type { StoreText } from "./storeText";
import { priceWithTax } from "./cart";
import { type WhyProps, WhyLine, WhyPanel } from "./WhyResult";

export function Rating({ card, locale, s }: { card: ProductCard; locale: Locale; s: StoreText }) {
  if (!card.rating.count || card.rating.average === null) return <span className="rating muted">{s.noReviews}</span>;
  return (
    <span className="rating">
      <Icon name="star" size={14} className="filled" />
      <b>{card.rating.average.toLocaleString(locale, { minimumFractionDigits: 1 })}</b>
      <span className="muted">({card.rating.count})</span>
    </span>
  );
}

export function StockLine({ units, place, s }: { units: number; place: string; s: StoreText }) {
  const level = stockLevel(units);
  if (level === "out") return <span className="stock out">{s.soldOutIn(place)}</span>;
  if (level === "low") {
    return (
      <span className="stock low">
        <Icon name="circle-alert" size={14} />
        {s.onlyLeft(units, place)}
      </span>
    );
  }
  return (
    <span className="stock">
      <Icon name="package" size={14} />
      {s.inStockIn(place)}
    </span>
  );
}

interface TileProps {
  card: ProductCard;
  s: StoreText;
  locale: Locale;
  place: string;
  onOpen: () => void;
  /** The grid's add button; similar products have none. size null: the shopper chooses on the product page. */
  add?: { size: string | null; onAdd: () => void };
  /** Combined search only: where the product came in each search («Por que aqui?»). */
  why?: WhyProps;
  /** The heart: saved in favorites (checkout_app). Similar products show none. */
  favorite?: { on: boolean; onToggle: () => void };
}

export function ProductTile({ card, s, locale, place, onOpen, add, why, favorite }: TileProps) {
  const color = card.colors[0];
  const soldOut = card.units <= 0;
  return (
    <article className={["tile", soldOut ? "is-out" : "", why?.open ? "why-open" : ""].join(" ").trim()}>
      <button type="button" className="tile-open" onClick={onOpen} aria-label={card.name}>
        <ProductArt image={card.image} color={color} />
      </button>
      {soldOut && <span className="tile-badge">{s.soldOut}</span>}
      {favorite && (
        <button
          type="button"
          className="tile-fav"
          aria-pressed={favorite.on}
          aria-label={favorite.on ? s.unfavoriteOf(card.name) : s.favoriteOf(card.name)}
          onClick={favorite.onToggle}
        >
          <Icon name="heart" className={favorite.on ? "filled" : undefined} />
        </button>
      )}
      <div className="tile-info">
        <button type="button" className="tile-name" onClick={onOpen}>
          {card.name}
        </button>
        <span className="muted small">{s.materials[card.attributes.material ?? ""] ?? card.attributes.material}</span>
        <Rating card={card} locale={locale} s={s} />
        <div className="tile-price-row">
          <span className="price">
            {formatMoney(card.price, card.currency, locale)} <span className="plus-tax">{s.plusTax}</span>
          </span>
          <span className="swatches" aria-hidden="true">
            {card.colors.map((c) => (
              <i key={c} className="swatch" style={{ background: PRODUCT_COLOR[c] }} />
            ))}
          </span>
        </div>
        <span className="muted small installments">{s.installmentsWithTax(formatMoney(installment(priceWithTax(card.price)), card.currency, locale))}</span>
        <StockLine units={card.units} place={place} s={s} />
        {why && <WhyLine s={s} why={why} name={card.name} locale={locale} />}
        {add && soldOut && (
          <button type="button" className="tile-add notify" onClick={onOpen}>
            <Icon name="bell" size={16} />
            {s.notifyMe}
          </button>
        )}
        {add && !soldOut && (
          <button type="button" className="tile-add" onClick={add.size === null ? onOpen : add.onAdd}>
            <Icon name={add.size === null ? "ruler" : "shopping-bag"} size={16} />
            {add.size === null ? s.chooseSize : s.addSize(sizeLabel(add.size, s))}
          </button>
        )}
      </div>
      {why?.open && <WhyPanel s={s} locale={locale} why={why} name={card.name} />}
    </article>
  );
}
