// «My orders» (approved option A, like a big store's «Your orders»): one card per order with the
// header line, the status in words, the four delivery steps, the items and what can be done next.
// Read from Atlas in one aggregation (orders + shipments + products); the strip at the end shows it.
import { BrandIcon } from "../components/BrandMarks";
import { Hint } from "../components/Hint";
import { useEffect, useState } from "react";
import { api, type MyOrder, type MyOrders, type Session } from "../api";
import type { Locale } from "../i18n";
import { formatMoney } from "../liveFeed";
import { ProductArt } from "./art";
import { Icon } from "./Icon";
import { type OrdersTab, PERIODS, returnUntil, shownOrders, STEPS, stepIndex } from "./myOrders";
import { sizeLabel } from "./storeLogic";
import type { StoreText } from "./storeText";

interface OrdersPageProps {
  s: StoreText;
  session: Session;
  locale: Locale;
  guest: boolean;
  onSignIn: () => void;
  onShop: () => void;
  onOpenProduct: (productId: string) => void;
  onAskMira: (text: string) => void;
}

const TABS: OrdersTab[] = ["all", "on_the_way", "delivered"];

export function OrdersPage({ s, session, locale, guest, onSignIn, onShop, onOpenProduct, onAskMira }: OrdersPageProps) {
  const o = s.orders;
  const [data, setData] = useState<MyOrders | null>(null);
  const [failed, setFailed] = useState(false);
  const [tab, setTab] = useState<OrdersTab>("all");
  const [months, setMonths] = useState<number>(PERIODS[0]);
  const [words, setWords] = useState("");

  useEffect(() => {
    if (guest) return;
    let current = true;
    setFailed(false);
    api
      .myOrders(session.session_id, locale)
      .then((answer) => current && setData(answer))
      .catch(() => current && setFailed(true));
    return () => {
      current = false;
    };
  }, [session.session_id, locale, guest]);

  if (guest) return <Empty title={o.guestTitle} action={o.guestAction} onAction={onSignIn} />;
  if (failed) return <Empty title={o.error} action={o.noneAction} onAction={onShop} />;
  if (!data) return <section className="orders-page" aria-busy="true" />;
  if (data.orders.length === 0) return <Empty title={o.noneTitle} action={o.noneAction} onAction={onShop} />;

  const shown = shownOrders(data.orders, tab, months, words, new Date());
  const seeAll = () => {
    setTab("all");
    setMonths(0);
    setWords("");
  };

  return (
    <section className="orders-page" aria-labelledby="orders-title">
      <div className="orders-head">
        <h1 id="orders-title">{o.title}</h1>
        <label className="orders-search">
          <Icon name="search" size={16} />
          <input type="search" value={words} placeholder={o.search} aria-label={o.search} onChange={(event) => setWords(event.target.value)} />
        </label>
      </div>
      <div className="orders-bar">
        <div className="orders-tabs" role="group" aria-label={o.title}>
          {TABS.map((value) => (
            <button key={value} type="button" className={tab === value ? "on" : ""} aria-pressed={tab === value} onClick={() => setTab(value)}>
              {o.tabs[value]}
            </button>
          ))}
        </div>
        <p className="orders-count">
          <b>{o.count(shown.length)}</b> {o.inThe}{" "}
          <select value={months} aria-label={o.periods[months]} onChange={(event) => setMonths(Number(event.target.value))}>
            {PERIODS.map((value) => (
              <option key={value} value={value}>
                {o.periods[value]}
              </option>
            ))}
          </select>
        </p>
      </div>
      {shown.length === 0 ? (
        <Empty title={o.noMatch} action={o.seeAll} onAction={seeAll} inline />
      ) : (
        <ol className="order-list">
          {shown.map((order) => (
            <OrderCard key={order.id} s={s} order={order} locale={locale} shipTo={session.customer} onOpenProduct={onOpenProduct} onAskMira={onAskMira} />
          ))}
        </ol>
      )}
      <details className="atlas-strip">
        <summary>
          <span className="atlas-k">
            <Hint text={s.atlasHint} focusable={false} align="start">
              <BrandIcon brand="mongodb" size={14} />
            </Hint>
            {s.queryPath}
          </span>
          <span className="atlas-stage">orders + $lookup</span>
          <span className="muted">{data.atlas.ms} ms · {data.orders.length} docs</span>
        </summary>
        <pre>{JSON.stringify(data.atlas.pipeline, null, 2)}</pre>
      </details>
    </section>
  );
}

interface CardProps {
  s: StoreText;
  order: MyOrder;
  locale: Locale;
  shipTo: Session["customer"];
  onOpenProduct: (productId: string) => void;
  onAskMira: (text: string) => void;
}

function OrderCard({ s, order, locale, shipTo, onOpenProduct, onAskMira }: CardProps) {
  const o = s.orders;
  const [open, setOpen] = useState(false);
  const day = (iso: string) => new Intl.DateTimeFormat(locale, { day: "numeric", month: "short", year: "numeric" }).format(new Date(iso));
  const returnsEnd = returnUntil(order);
  const step = stepIndex(order.status);
  const detailsId = `order-${order.id}-details`;

  return (
    <li className="order-card">
      <header className="order-top">
        <span>
          <small>{o.placedOn}</small>
          {day(order.placed_at)}
        </span>
        <span>
          <small>{o.total}</small>
          {formatMoney(order.total, order.currency, locale)}
        </span>
        <span className="order-ship">
          <small>{o.shipTo}</small>
          {shipTo.name ?? shipTo.id}
        </span>
        <span className="order-id">
          <small>{o.order(order.id)}</small>
          <button type="button" className="link-button" aria-expanded={open} aria-controls={detailsId} onClick={() => setOpen(!open)}>
            {open ? o.hideDetails : o.details}
          </button>
        </span>
      </header>
      <div className="order-body">
        <h2 className={`order-status ${order.status}`}>{headline(s, order, day)}</h2>
        {returnsEnd && <p className="order-sub">{o.returnsUntil(day(returnsEnd.toISOString()))}</p>}
        {step >= 0 && <Track s={s} step={step} />}
        <ul className="order-items">
          {order.items.map((item, index) => (
            <li key={`${item.product_id}-${index}`}>
              <button type="button" className="order-thumb" aria-label={item.name} onClick={() => onOpenProduct(item.product_id)}>
                <ProductArt image={item.image} color={item.color} />
              </button>
              <span className="order-item">
                <button type="button" className="order-name" onClick={() => onOpenProduct(item.product_id)}>
                  {item.name}
                </button>
                <span className="muted">
                  {s.colors[item.color] ?? item.color} · {sizeLabel(item.size, s)} · {o.units(item.qty)}
                </span>
              </span>
            </li>
          ))}
        </ul>
        <div className="order-actions">
          {order.status === "delivered" ? (
            <>
              <button type="button" className="order-main" onClick={() => onAskMira(o.askReturn(order.id))}>
                {o.returnItems}
              </button>
              <button type="button" onClick={() => onOpenProduct(order.items[0].product_id)}>
                {o.buyAgain}
              </button>
            </>
          ) : (
            <>
              {order.shipment && (
                <button type="button" className="order-main" aria-expanded={open} aria-controls={detailsId} onClick={() => setOpen(true)}>
                  {o.track}
                </button>
              )}
              <button type="button" onClick={() => onAskMira(order.shipment ? o.askTrack(order.id) : o.askOrder(order.id))}>
                {o.askMira}
              </button>
            </>
          )}
        </div>
        {open && (
          <div id={detailsId} className="order-details">
            {order.shipment && <p className="mono">{o.tracking(order.shipment.carrier, order.shipment.tracking)}</p>}
            <ol>
              {order.history.map((event) => (
                <li key={`${event.status}-${event.at}`}>
                  <b>{o.steps[event.status] ?? o.status[event.status] ?? event.status}</b>
                  <span className="muted">{day(event.at)}</span>
                </li>
              ))}
              {order.status === "shipped" && order.shipment?.eta && (
                <li className="pending">
                  <b>{o.steps.delivered}</b>
                  <span>{o.expected(day(order.shipment.eta))}</span>
                </li>
              )}
            </ol>
          </div>
        )}
      </div>
    </li>
  );
}

/** The status in words, as the card's headline. */
export function headline(s: StoreText, order: MyOrder, day: (iso: string) => string): string {
  const o = s.orders;
  if (order.status === "shipped" && order.shipment?.eta) return o.arrivesBy(day(order.shipment.eta));
  if (order.status === "delivered" && order.shipment?.delivered_at) return o.deliveredOn(day(order.shipment.delivered_at));
  return o.status[order.status] ?? o.steps[order.status] ?? order.status;
}

function Track({ s, step }: { s: StoreText; step: number }) {
  return (
    <ol className="order-track" aria-label={s.orders.steps[STEPS[step]]}>
      {STEPS.map((name, index) => (
        <li key={name} className={index < step ? "done" : index === step ? "now" : ""} aria-current={index === step ? "step" : undefined}>
          <span className="dot" aria-hidden="true" />
          {s.orders.steps[name]}
        </li>
      ))}
    </ol>
  );
}

function Empty({ title, action, onAction, inline = false }: { title: string; action: string; onAction: () => void; inline?: boolean }) {
  return (
    <section className={inline ? "orders-empty inline" : "orders-page orders-empty"}>
      <Icon name="package" size={28} />
      <p>{title}</p>
      <button type="button" className="order-main" onClick={onAction}>
        {action}
      </button>
    </section>
  );
}
