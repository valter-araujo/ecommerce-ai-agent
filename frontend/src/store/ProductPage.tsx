// The product page: drawing per color, rating, price, color and size, stock in the region, trust, details, similar.
// A sold-out size offers «Avise-me quando chegar»; any product can be reported («Relatar um problema»).
import { useEffect, useRef, useState } from "react";
import { api, GUEST_ID, storeFeedback, type ProductCard, type ProductDetail, type RestockNotice as Notice, type Session } from "../api";
import type { Locale } from "../i18n";
import { formatMoney } from "../liveFeed";
import { PRODUCT_COLOR, ProductArt } from "./art";
import { Icon } from "./Icon";
import { ProductTile } from "./ProductTile";
import { ReportDialog } from "./ReportDialog";
import { RestockNotice } from "./RestockNotice";
import { installment, mySize, sizeLabel, sizeOrder, stars, trustLines, unitsOfSize } from "./storeLogic";
import { regionName, type StoreText } from "./storeText";
import { priceWithTax } from "./cart";

interface PageProps {
  s: StoreText;
  session: Session;
  locale: Locale;
  productId: string;
  place: string;
  preferredSize: string | null;
  onOpen: (productId: string) => void;
  onAdd: (card: ProductCard, size: string, color?: string) => void;
  mySizes: { clothing: string | null; shoe: string | null };
  /** A visitor is sent to the sign-in list before asking for a notice. */
  signedInOr: (action: () => void) => void;
  /** Opens Mira with this message (an order problem from the report dialog). */
  onAskMira: (text: string) => void;
  /** The heart: whether this product is a favorite, and the tap (a visitor signs in first). */
  isFavorite: (productId: string) => boolean;
  onToggleFavorite: (card: ProductCard) => void;
  /** The breadcrumb: «Home» opens the whole store, the category opens that shelf. */
  onBrowse: (category: string | null) => void;
  /** Goes up when a purchase found the stock gone: the page reads the stock again, keeping color and size. */
  stockRead: number;
}

export function ProductPage(props: PageProps) {
  const { s, session, locale, productId, place, preferredSize, mySizes, onOpen, onAdd, signedInOr, onAskMira, isFavorite, onToggleFavorite, onBrowse, stockRead } = props;
  const [detail, setDetail] = useState<ProductDetail | null>(null);
  const [similar, setSimilar] = useState<ProductCard[]>([]);
  const [color, setColor] = useState<string | null>(null);
  const [size, setSize] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const [needSize, setNeedSize] = useState(false);
  const [notices, setNotices] = useState<Notice[]>([]);
  const [reporting, setReporting] = useState(false);
  const trust = trustLines(s, session.customer.region, locale);

  function askForSize() {
    setNeedSize(true);
    document.getElementById("size-pick")?.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  useEffect(() => {
    setDetail(null);
    setFailed(false);
    api
      .product(session.session_id, productId, locale)
      .then((answer) => {
        setDetail(answer);
        const card = answer.product;
        setColor(card.colors[0]);
        const wanted = preferredSize ?? mySize(card, mySizes);
        const known = wanted && card.sizes.includes(wanted) ? wanted : card.sizes.length === 1 ? card.sizes[0] : null;
        const inStock = known && unitsOfSize(card, known, card.colors[0]) > 0;
        // A size that is sold out is preselected only when the whole product is: then the page offers «Avise-me».
        setSize(inStock || card.units <= 0 ? known : null);
      })
      .catch(() => setFailed(true));
  }, [session.session_id, productId, locale, preferredSize, mySizes]);

  const stockReadDone = useRef(stockRead);
  useEffect(() => {
    if (stockReadDone.current === stockRead) return;
    stockReadDone.current = stockRead;
    api.product(session.session_id, productId, locale).then(setDetail).catch(() => undefined);
  }, [stockRead, session.session_id, productId, locale]);

  useEffect(() => {
    if (session.customer.id === GUEST_ID) return setNotices([]);
    storeFeedback.notices(session.session_id, productId, locale).then(setNotices).catch(() => setNotices([]));
  }, [session.session_id, session.customer.id, productId, locale]);

  // Back on a sold-out product: show the size the shopper asked about, with its notice.
  const firstNotice = notices[0];
  const wholeSoldOut = detail !== null && detail.product.units <= 0;
  useEffect(() => {
    if (!firstNotice || !wholeSoldOut || size) return;
    setColor(firstNotice.color);
    setSize(firstNotice.size);
  }, [firstNotice, wholeSoldOut, size]);

  useEffect(() => {
    api.similar(session.session_id, productId, locale, size).then(setSimilar).catch(() => setSimilar([]));
  }, [session.session_id, productId, locale, size]);

  if (failed) return <p className="store-note">{s.storeError}</p>;
  if (!detail || !color) return <p className="store-note">{s.loading}</p>;
  const card = detail.product;
  const units = size ? unitsOfSize(card, size, color) : card.units;
  const others = Object.entries(detail.stock_by_region).filter(([region]) => region !== session.customer.region);
  const soldOut = units <= 0;
  const notice = notices.find((n) => n.color === color && n.size === size) ?? null;
  const keepNotice = (saved: Notice | null) =>
    setNotices((current) => [...current.filter((n) => n.color !== color || n.size !== size), ...(saved ? [saved] : [])]);

  return (
    <>
      <nav className="crumbs" aria-label="breadcrumb">
        <button type="button" onClick={() => onBrowse(null)}>
          {s.home}
        </button>
        <Icon name="chevron-right" size={14} />
        <button type="button" onClick={() => onBrowse(card.category)}>
          {s.categories[card.category] ?? card.category}
        </button>
        <Icon name="chevron-right" size={14} />
        <span aria-current="page">{card.name}</span>
      </nav>
      <section className="pdp">
        <div className="gallery">
          <ProductArt image={card.image} color={color} className="big" />
          <div className="thumbs">
            {card.colors.map((c) => (
              <button key={c} type="button" className={c === color ? "on" : ""} aria-label={s.colors[c] ?? c} onClick={() => setColor(c)}>
                <ProductArt image={card.image} color={c} />
              </button>
            ))}
          </div>
        </div>
        <div className="buy">
          {card.rating.count > 0 && card.rating.average !== null ? (
            <span className="rating big">
              {stars(card.rating.average).map((kind, i) => (
                <Icon key={i} name="star" size={16} className={kind === "empty" ? "" : kind === "full" ? "filled" : "half"} />
              ))}
              <b>{card.rating.average.toLocaleString(locale, { minimumFractionDigits: 1 })}</b>
              <span className="muted">· {s.reviews(card.rating.count)}</span>
            </span>
          ) : (
            <span className="muted small">{s.noReviews}</span>
          )}
          <h1>{card.name}</h1>
          <div className="price-row">
            <span className="price big">{formatMoney(card.price, card.currency, locale)}</span>
            <span className="muted">
              {s.plusTax} · {s.installmentsWithTax(formatMoney(installment(priceWithTax(card.price)), card.currency, locale))}
            </span>
          </div>
          <p className="muted">{card.description}</p>
          <div className="pick">
            <span className="label">
              {s.color}: <b>{s.colors[color] ?? color}</b>
            </span>
            <div className="color-dots">
              {card.colors.map((c) => (
                <button
                  key={c}
                  type="button"
                  className={c === color ? "color-dot on" : "color-dot"}
                  style={{ background: PRODUCT_COLOR[c] }}
                  aria-pressed={c === color}
                  aria-label={s.colors[c] ?? c}
                  onClick={() => setColor(c)}
                >
                  {c === color && <Icon name="check" size={16} />}
                </button>
              ))}
            </div>
          </div>
          <div className={needSize ? "pick need" : "pick"} id="size-pick">
            <span className="label">
              {s.size}: {size ? <b>{sizeLabel(size, s)}</b> : <span className="muted">{soldOut ? s.pickSizeToNotify : s.pickSize}</span>}
            </span>
            <div className="size-row">
              {[...card.sizes].sort((a, b) => sizeOrder(a) - sizeOrder(b)).map((value) => {
                const none = unitsOfSize(card, value, color) <= 0;
                return (
                  <button
                    key={value}
                    type="button"
                    className={["size", value === size ? "on" : "", none ? "off" : ""].join(" ").trim()}
                    aria-pressed={value === size}
                    aria-label={none ? `${sizeLabel(value, s)} · ${s.soldOut}` : undefined}
                    onClick={() => {
                      setSize(value);
                      setNeedSize(false);
                    }}
                  >
                    {sizeLabel(value, s)}
                  </button>
                );
              })}
            </div>
          </div>
          <div className="stock-box">
            <Icon name="map-pin" size={18} className="region-icon" />
            <span className={soldOut ? "sold-out" : undefined}>
              {soldOut ? (size ? s.soldOutSize(place, sizeLabel(size, s)) : s.soldOutIn(place)) : units <= 3 ? <b>{s.onlyLeft(units, place)}</b> : s.unitsIn(units, place)}
            </span>
            {others.length > 0 && (
              <details>
                <summary>{s.otherRegions}</summary>
                <ul>
                  {others.map(([region, n]) => (
                    <li key={region}>
                      {regionName(region, locale)}: {n}
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </div>
          {notice && !soldOut && (
            <p className="back-in-stock" role="status">
              <Icon name="bell" />
              {s.backInStock(card.name, sizeLabel(notice.size, s), place)}
            </p>
          )}
          {soldOut && (
            <RestockNotice
              s={s}
              session={session}
              locale={locale}
              product={card}
              color={color}
              size={size}
              place={place}
              notice={notice}
              onNotice={keepNotice}
              signedInOr={signedInOr}
              askForSize={askForSize}
            />
          )}
          {soldOut && similar.length > 0 && (
            <div className="dont-wait">
              <b>{size ? s.dontWait(sizeLabel(size, s)) : s.dontWaitAny}</b>
              <div className="dont-wait-list">
                {similar.slice(0, 2).map((other) => (
                  <button key={other.id} type="button" onClick={() => onOpen(other.id)}>
                    <ProductArt image={other.image} color={other.colors[0]} />
                    <span>{other.name}</span>
                    <b>{formatMoney(other.price, other.currency, locale)}</b>
                  </button>
                ))}
              </div>
            </div>
          )}
          <div className={soldOut ? "buy-row sold-out" : "buy-row"}>
            {soldOut && !notice && (
              <button type="button" className="primary jump-restock" onClick={() => document.getElementById("restock")?.scrollIntoView({ behavior: "smooth", block: "center" })}>
                <Icon name="bell" />
                {s.notifyWhenBack}
              </button>
            )}
            {!soldOut && (
              <button type="button" className="primary" onClick={() => (size ? onAdd(card, size, color ?? undefined) : askForSize())}>
                <Icon name="handbag" />
                {s.addToCart}
              </button>
            )}
            <button
              type="button"
              className="square fav"
              aria-pressed={isFavorite(card.id)}
              aria-label={s.favorite}
              onClick={() => onToggleFavorite(card)}
            >
              <Icon name="heart" className={isFavorite(card.id) ? "filled" : undefined} />
            </button>
            <button type="button" className="square" aria-label={s.share}>
              <Icon name="share-2" />
            </button>
          </div>
          <ul className="trust-list">
            <li>
              <Icon name="truck" />
              {trust[0]}
            </li>
            <li>
              <Icon name="refresh-ccw" />
              {trust[1]}
            </li>
            <li>
              <Icon name="credit-card" />
              {trust[2]}
            </li>
          </ul>
          <dl className="attrs">
            <dt>
              <Icon name="recycle" size={15} />
              {s.material}
            </dt>
            <dd>{s.materials[card.attributes.material ?? ""] ?? card.attributes.material}</dd>
            {card.attributes.waterproof !== undefined && (
              <>
                <dt>
                  <Icon name="droplets" size={15} />
                  {s.waterproof}
                </dt>
                <dd>{card.attributes.waterproof ? s.yes : s.no}</dd>
              </>
            )}
            <dt>
              <Icon name="truck" size={15} />
              {s.delivery}
            </dt>
            <dd>{s.deliveryDays}</dd>
            <dt>
              <Icon name="refresh-ccw" size={15} />
              {s.returns}
            </dt>
            <dd>{s.returnsFree}</dd>
          </dl>
          <button type="button" className="report-link" onClick={() => setReporting(true)}>
            <Icon name="flag" size={16} />
            {s.reportLink}
          </button>
        </div>
      </section>
      {similar.length > 0 && (
        <section className="similar">
          <h2>{s.similarTitle(place)}</h2>
          <p className="muted">{s.similarSub}</p>
          <div className="similar-grid">
            {similar.map((other) => (
              <ProductTile key={other.id} card={other} s={s} locale={locale} place={place} onOpen={() => onOpen(other.id)} />
            ))}
          </div>
        </section>
      )}
      {reporting && (
        <ReportDialog
          s={s}
          session={session}
          locale={locale}
          productId={card.id}
          onAskMira={() => {
            setReporting(false);
            onAskMira(s.orderProblemAsk);
          }}
          onClose={() => setReporting(false)}
        />
      )}
    </>
  );
}
