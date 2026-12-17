// The filter column: in stock in my region, category, waterproof, color, size and material, with counts.
import type { Facets, StoreFilters } from "../api";
import { PRODUCT_COLOR } from "./art";
import { Icon } from "./Icon";
import { type ListFilter, sizeLabel, sizeOrder, sizeRows, toggled } from "./storeLogic";
import type { StoreText } from "./storeText";

interface PanelProps {
  s: StoreText;
  facets: Facets;
  filters: StoreFilters;
  place: string;
  onChange: (filters: StoreFilters) => void;
  /** On the phone the panel is a sheet: open, its result count, and how to close it. */
  sheet: { open: boolean; results: number; onClose: () => void };
}

interface CheckRowProps {
  label: string;
  count?: number;
  checked: boolean;
  swatch?: string; // a color filter shows the color beside its name
  onClick: () => void;
}

function CheckRow({ label, count, checked, swatch, onClick }: CheckRowProps) {
  return (
    <button type="button" role="checkbox" aria-checked={checked} className="check-row" onClick={onClick}>
      <span className={checked ? "box on" : "box"}>{checked && <Icon name="check" size={14} />}</span>
      {swatch && <span className="row-swatch" style={{ background: swatch }} aria-hidden="true" />}
      <span>{label}</span>
      {count !== undefined && <span className="count">{count}</span>}
    </button>
  );
}

/** Values to offer: the ticked ones always stay, so the shopper can untick them. */
function values(facet: Record<string, number>, ticked: string[]): string[] {
  return [...new Set([...Object.keys(facet), ...ticked])];
}

export function FilterPanel({ s, facets, filters, place, onChange, sheet }: PanelProps) {
  const flip = (key: ListFilter, value: string) => onChange(toggled(filters, key, value));
  const sizes = values(facets.size, filters.size).sort((a, b) => sizeOrder(a) - sizeOrder(b));
  return (
    <aside className={sheet.open ? "filters open" : "filters"} aria-label={s.filters}>
      <div className="filter-head">
        <h2>{s.filters}</h2>
        <button type="button" className="ghost-x" aria-label={s.close} onClick={sheet.onClose}>
          <Icon name="x" size={20} />
        </button>
      </div>
      <button
        type="button"
        role="switch"
        aria-checked={filters.in_stock}
        className="stock-switch"
        onClick={() => onChange({ ...filters, in_stock: !filters.in_stock })}
      >
        <span className={filters.in_stock ? "switch on" : "switch"} />
        <Icon name="map-pin" size={16} />
        {s.inStockIn(place)}
      </button>
      <h3>{s.category}</h3>
      {values(facets.category, filters.category).map((value) => (
        <CheckRow
          key={value}
          label={s.categories[value] ?? value}
          count={facets.category[value]}
          checked={filters.category.includes(value)}
          onClick={() => flip("category", value)}
        />
      ))}
      <h3>
        <Icon name="droplets" size={15} />
        {s.waterproof}
      </h3>
      {[true, false].map((value) => (
        <CheckRow
          key={String(value)}
          label={value ? s.yes : s.no}
          checked={filters.waterproof === value}
          onClick={() => onChange({ ...filters, waterproof: filters.waterproof === value ? null : value })}
        />
      ))}
      <h3>{s.color}</h3>
      {values(facets.color, filters.color).map((value) => (
        <CheckRow
          key={value}
          label={s.colors[value] ?? value}
          count={facets.color[value]}
          swatch={PRODUCT_COLOR[value]}
          checked={filters.color.includes(value)}
          onClick={() => flip("color", value)}
        />
      ))}
      <h3>
        <Icon name="ruler" size={15} />
        {s.size}
      </h3>
      {sizeRows(sizes).map((row) => (
        <div className="size-row" key={row[0]}>
          {row.map((value) => (
            <button
              key={value}
              type="button"
              className={filters.size.includes(value) ? "size on" : "size"}
              aria-pressed={filters.size.includes(value)}
              onClick={() => flip("size", value)}
            >
              {sizeLabel(value, s)}
            </button>
          ))}
        </div>
      ))}
      <h3>{s.material}</h3>
      {values(facets.material, filters.material).map((value) => (
        <CheckRow
          key={value}
          label={s.materials[value] ?? value}
          count={facets.material[value]}
          checked={filters.material.includes(value)}
          onClick={() => flip("material", value)}
        />
      ))}
      <div className="filter-foot">
        <button type="button" className="primary" onClick={sheet.onClose}>
          {s.showResults(sheet.results)}
        </button>
      </div>
    </aside>
  );
}
