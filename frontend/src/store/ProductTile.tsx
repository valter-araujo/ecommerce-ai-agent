// One product in the grid: drawing, name, rating, price, installment, stock in the region and the add button.
import type { ProductCard } from "../api";
import type { Locale } from "../i18n";
import { formatMoney } from "../liveFeed";
import { PRODUCT_COLOR, ProductArt } from "./art";
import { Icon } from "./Icon";
import { installment, sizeLabel, stockLevel } from "./storeLogic";
import type { StoreText } from "./storeText";

export function Rating({ card, compact = false }: { card: ProductCard; compact?: boolean }) {
  if (!card.rating.count || card.rating.average === null) return null;
  return (
    <span className={compact ? "rating compact" : "rating"}>
      <Icon name="star" size={14} className="filled" />
      <b>{card.rating.average.toLocaleString(undefined, { minimumFractionDigits: 1 })}</b>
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
      <Icon name="truck" size={14} />
      {s.unitsIn(units, place)}
    </span>
  );
}

interface TileProps {
  card: ProductCard;
  s: StoreText;
  locale: Locale;
  place: string;
  addSize: string | null; // null: the tile has no add button (similar products)
  onOpen: () => void;
  onAdd?: () => void;
}

export function ProductTile({ card, s, locale, place, addSize, onOpen, onAdd }: TileProps) {
  const color = card.colors[0];
  return (
    <article className="tile">
      <button type="button" className="tile-open" onClick={onOpen} aria-label={card.name}>
        <ProductArt image={card.image} color={color} />
      </button>
      <span className="tile-fav" aria-hidden="true">
        <Icon name="heart" />
      </span>
      <div className="tile-info">
        <button type="button" className="tile-name" onClick={onOpen}>
          {card.name}
        </button>
        <span className="muted small">{s.materials[card.attributes.material ?? ""] ?? card.attributes.material}</span>
        <Rating card={card} compact />
        <div className="tile-price-row">
          <span className="price">{formatMoney(card.price, card.currency, locale)}</span>
          <span className="swatches" aria-hidden="true">
            {card.colors.map((c) => (
              <i key={c} className="swatch" style={{ background: PRODUCT_COLOR[c] }} />
            ))}
          </span>
        </div>
        <span className="muted small installments">{s.installments(formatMoney(installment(card.price), card.currency, locale))}</span>
        <StockLine units={card.units} place={place} s={s} />
        {addSize !== null && (
          <button type="button" className="tile-add" disabled={card.units <= 0} onClick={onAdd}>
            <Icon name="shopping-bag" size={16} />
            {s.addSize(sizeLabel(addSize, s))}
          </button>
        )}
      </div>
    </article>
  );
}
