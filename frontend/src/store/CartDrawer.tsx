// The cart drawer: lines with quantity, totals, Finish order (one transaction in Atlas) and the confirmation.
import { useState } from "react";
import { type CheckoutResult, type RestockNotice, type Session, storeCart, storeFeedback } from "../api";
import type { Locale } from "../i18n";
import { formatMoney } from "../liveFeed";
import { ProductArt } from "./art";
import {
  type CartItem,
  cartTotals,
  checkoutLines,
  itemCount,
  MAX_QTY,
  sameVariant,
  withoutItem,
  withQty,
} from "./cart";
import { Icon } from "./Icon";
import { installment, sizeLabel, stockLevel } from "./storeLogic";
import type { StoreText } from "./storeText";

interface DrawerProps {
  s: StoreText;
  session: Session;
  locale: Locale;
  place: string;
  cart: CartItem[];
  purchasesLeft: number;
  onCart: (cart: CartItem[]) => void;
  onPlaced: (purchasesLeft: number) => void;
  onClose: () => void;
  onSignIn?: () => void; // set for a visitor: Finish asks who is buying first
  /** The order was aborted for lack of stock: pages that show stock read it again. */
  onSoldOut: () => void;
}

type Stage = { kind: "cart" } | { kind: "placing" } | { kind: "placed"; result: CheckoutResult; items: CartItem[] };

export function CartDrawer({ s, session, locale, place, cart, purchasesLeft, onCart, onPlaced, onClose, onSignIn, onSoldOut }: DrawerProps) {
  const [stage, setStage] = useState<Stage>({ kind: "cart" });
  const [problem, setProblem] = useState<string | null>(null);
  const [soldOut, setSoldOut] = useState<CartItem[]>([]);
  const [aborted, setAborted] = useState<CheckoutResult | null>(null);
  const money = (value: number) => formatMoney(value, cart[0]?.currency ?? "USD", locale);
  const remaining = cart.filter((item) => !soldOut.some((gone) => sameVariant(gone, item)));

  /** Any change to the cart starts over: the sold-out notice belonged to the cart as it was. */
  function changeCart(next: CartItem[]) {
    setProblem(null);
    setSoldOut([]);
    setAborted(null);
    onCart(next);
  }

  async function finish(items: CartItem[]) {
    setProblem(null);
    setSoldOut([]);
    setAborted(null);
    const lines = checkoutLines(items);
    storeCart.step(session.session_id, locale, "checkout_started", lines[0]);
    setStage({ kind: "placing" });
    try {
      const result = await storeCart.checkout(session.session_id, locale, lines);
      if (result.status === "placed") {
        setStage({ kind: "placed", result, items });
        onPlaced(result.purchases_left);
        return;
      }
      setSoldOut(items.filter((item) => result.sold_out.some((line) => sameVariant(item, lineAsItem(line)))));
      setAborted(result);
      setProblem(s.soldOutLine(place));
      onSoldOut();
    } catch (error) {
      setProblem(isLimit(error) ? s.purchaseLimit : s.checkoutFailed);
    }
    setStage({ kind: "cart" });
  }

  return (
    <>
      <div className="drawer-scrim" aria-hidden="true" onClick={onClose} />
      <aside className="cart-drawer" aria-label={s.yourCart}>
        <header className="drawer-head">
          <Icon name="handbag" />
          <h2>{stage.kind === "placed" ? s.orderPlacedTitle : s.yourCart}</h2>
          {stage.kind !== "placed" && <span className="muted">{s.itemCount(itemCount(cart))}</span>}
          <button type="button" className="square ghost-x" aria-label={s.close} onClick={onClose}>
            <Icon name="x" />
          </button>
        </header>
        {stage.kind === "placed" ? (
          <Confirmation s={s} session={session} locale={locale} result={stage.result} items={stage.items} />
        ) : cart.length === 0 ? (
          <p className="drawer-empty muted">{s.emptyCart}</p>
        ) : (
          <>
            <ul className="cart-lines">
              {cart.map((item) => (
                <CartRow
                  key={`${item.productId}-${item.color}-${item.size}`}
                  s={s}
                  session={session}
                  locale={locale}
                  item={item}
                  place={place}
                  money={money}
                  soldOut={soldOut.some((gone) => sameVariant(gone, item))}
                  onQty={(qty) => changeCart(withQty(cart, item, qty))}
                  onRemove={() => changeCart(withoutItem(cart, item))}
                />
              ))}
            </ul>
            <Totals s={s} totals={cartTotals(remaining)} money={money} />
            {aborted && <AbortedBox s={s} result={aborted} items={soldOut} place={place} />}
          </>
        )}
        <footer className="drawer-foot">
          {problem && (
            <p className="drawer-problem" role="alert">
              <Icon name="circle-alert" size={16} />
              {problem}
            </p>
          )}
          {stage.kind !== "placed" && purchasesLeft <= 0 && <p className="drawer-problem">{s.purchaseLimit}</p>}
          {stage.kind !== "placed" && remaining.length > 0 && (
            <button
              type="button"
              className="primary"
              aria-busy={stage.kind === "placing"}
              disabled={stage.kind === "placing" || purchasesLeft <= 0 || remaining.length === 0}
              onClick={() => {
                if (onSignIn) return onSignIn();
                if (soldOut.length > 0) changeCart(remaining);
                finish(remaining);
              }}
            >
              <Icon name={onSignIn ? "user" : "lock"} />
              {onSignIn ? s.signInToFinish : stage.kind === "placing" ? s.placing : soldOut.length > 0 ? s.removeSoldOutAndFinish : s.checkout}
            </button>
          )}
          <button type="button" className="link-button" onClick={onClose}>
            <Icon name="arrow-left" size={16} />
            {s.keepShopping}
          </button>
          <span className="muted small">{s.demoNote}</span>
        </footer>
      </aside>
    </>
  );
}

interface RowProps {
  s: StoreText;
  session: Session;
  locale: Locale;
  item: CartItem;
  place: string;
  money: (value: number) => string;
  soldOut: boolean;
  onQty: (qty: number) => void;
  onRemove: () => void;
}

function CartRow({ s, session, locale, item, place, money, soldOut, onQty, onRemove }: RowProps) {
  const low = stockLevel(item.units) === "low";
  return (
    <li className={soldOut ? "cart-line gone" : "cart-line"}>
      <div className="cart-pic">
        <ProductArt image={item.image} color={item.color} />
      </div>
      <div className="cart-info">
        <b>{item.name}</b>
        <span className="muted small">
          {s.colors[item.color] ?? item.color} · {sizeLabel(item.size, s)}
        </span>
        {soldOut ? (
          <span className="stock out">
            <Icon name="circle-alert" size={14} />
            {s.soldOutIn(place)}
          </span>
        ) : (
          low && (
            <span className="stock low">
              <Icon name="circle-alert" size={14} />
              {s.onlyLeft(item.units, place)}
            </span>
          )
        )}
        {soldOut && <CartRestock s={s} session={session} locale={locale} item={item} place={place} />}
        {!soldOut && (
          <div className="qty" role="group" aria-label={item.name}>
            <button type="button" aria-label={s.less} disabled={item.qty <= 1} onClick={() => onQty(item.qty - 1)}>
              <Icon name="minus" size={16} />
            </button>
            <span aria-live="polite">{item.qty}</span>
            <button
              type="button"
              aria-label={s.more}
              disabled={item.qty >= Math.min(MAX_QTY, item.units)}
              onClick={() => onQty(item.qty + 1)}
            >
              <Icon name="plus" size={16} />
            </button>
          </div>
        )}
      </div>
      <div className="cart-right">
        <b>{money(item.price * item.qty)}</b>
        <button type="button" className="square ghost-x" aria-label={s.removeItem(item.name)} onClick={onRemove}>
          <Icon name="trash-2" size={18} />
        </button>
      </div>
    </li>
  );
}

/** «Avise-me quando chegar» on a line that sold out at Finish: one tap, the notice comes on Mira. */
function CartRestock({ s, session, locale, item, place }: { s: StoreText; session: Session; locale: Locale; item: CartItem; place: string }) {
  const [notice, setNotice] = useState<RestockNotice | null>(null);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  function ask() {
    setBusy(true);
    setFailed(false);
    storeFeedback
      .notify(session.session_id, locale, { product_id: item.productId, color: item.color, size: item.size }, "mira")
      .then(setNotice)
      .catch(() => setFailed(true))
      .finally(() => setBusy(false));
  }

  if (notice) {
    return (
      <p className="cart-notice" role="status">
        <Icon name="check" size={14} />
        <span>
          <b>{s.noticeSaved}</b> {s.notifySaved(s.onMira, `${item.name} ${s.colors[item.color] ?? item.color}`, sizeLabel(item.size, s), place)}
        </span>
      </p>
    );
  }
  return (
    <>
      <button type="button" className="link-button cart-notify" disabled={busy} onClick={ask}>
        <Icon name="bell" size={16} />
        {s.notifyWhenBack}
      </button>
      {failed && <span className="muted small">{s.tryAgain}</span>}
    </>
  );
}

type Breakdown = Pick<ReturnType<typeof cartTotals>, "subtotal" | "shipping" | "tax" | "total">;

/** Subtotal, shipping, tax and total: the cart's estimate before Finish, the order's own numbers after. */
function Totals({ s, totals, money }: { s: StoreText; totals: Breakdown; money: (value: number) => string }) {
  return (
    <dl className="cart-totals">
      <dt>{s.subtotal}</dt>
      <dd>{money(totals.subtotal)}</dd>
      <dt>
        <Icon name="truck" size={16} />
        {s.shipping}
      </dt>
      <dd>{totals.shipping === 0 ? s.free : money(totals.shipping)}</dd>
      <dt>{s.tax}</dt>
      <dd>{money(totals.tax)}</dd>
      <dt className="grand">{s.total}</dt>
      <dd className="grand">{money(totals.total)}</dd>
      {totals.total > 0 && <dd className="muted small installments-total">{s.installments(money(installment(totals.total)))}</dd>}
    </dl>
  );
}

interface ConfirmationProps {
  s: StoreText;
  session: Session;
  locale: Locale;
  result: CheckoutResult;
  items: CartItem[];
}

function Confirmation({ s, session, locale, result, items }: ConfirmationProps) {
  const total = result.totals ? formatMoney(result.totals.total, result.totals.currency, locale) : "";
  const icons = ["inbox", "package", "truck", "house"] as const;
  return (
    <div className="confirmation">
      <div className="confirm-head">
        <span className="ok-badge">
          <Icon name="check" />
        </span>
        <div>
          <h3>{s.orderConfirmed(result.order_id ?? "")}</h3>
          <span className="muted">
            <Icon name="calendar" size={16} />
            {s.arrives(session.customer.name?.split(" ")[0] ?? "")}
          </span>
        </div>
      </div>
      <ul className="confirm-items">
        {items.map((item) => (
          <li key={`${item.productId}-${item.color}-${item.size}`}>
            <span className="confirm-pic">
              <ProductArt image={item.image} color={item.color} />
            </span>
            <span>
              {item.qty}× {item.name}
              <span className="muted small nowrap">
                {" "}
                · {s.colors[item.color] ?? item.color} · {sizeLabel(item.size, s)}
              </span>
            </span>
            <span>{formatMoney(item.price * item.qty, item.currency, locale)}</span>
          </li>
        ))}
      </ul>
      {result.totals ? (
        <Totals s={s} totals={result.totals} money={(value) => formatMoney(value, result.totals?.currency ?? "", locale)} />
      ) : (
        <p className="confirm-total">
          {s.total} <b>{total}</b>
        </p>
      )}
      <ol className="track">
        {s.track.map((step, index) => (
          <li key={step} className={index === 0 ? "on" : ""}>
            <span className="track-icon">
              <Icon name={icons[index]} size={20} />
            </span>
            {step}
          </li>
        ))}
      </ol>
      <div className="tx-box">
        <b className="write">{s.oneTransaction(result.atlas.ms)}</b>
        {result.stock.map((row, index) => (
          <div className="tx-row" key={`${row.sku}@${row.warehouse}`}>
            <code>
              inventory <span className="muted">{row.sku}@{row.warehouse}</span>
            </code>
            <code>
              {s.available} {row.available + (items[index]?.qty ?? 0)} → <span className="write">{row.available}</span>
            </code>
          </div>
        ))}
        <div className="tx-row">
          <code>
            orders insert <span className="muted">{result.order_id}</span>
          </code>
          <code>{total}</code>
        </div>
        <div className="tx-row">
          <code>checkout_events</code>
          <code>order_placed</code>
        </div>
      </div>
      <p className="muted small">{s.statusMoves}</p>
    </div>
  );
}

function lineAsItem(line: { product_id: string; color: string; size: string }) {
  return { productId: line.product_id, color: line.color, size: line.size };
}

function isLimit(error: unknown): boolean {
  return typeof error === "object" && error !== null && "status" in error && error.status === 429;
}

function AbortedBox({ s, result, items, place }: { s: StoreText; result: CheckoutResult; items: CartItem[]; place: string }) {
  return (
    <div className="tx-box aborted">
      <b>{s.transactionAborted(result.atlas.ms)}</b>
      {items.map((item) => (
        <div className="tx-row" key={`${item.productId}-${item.color}-${item.size}`}>
          <code>
            inventory <span className="muted">{item.productId} {item.color}/{item.size} · {place}</span>
          </code>
          <code>{s.noUnits}</code>
        </div>
      ))}
      <code>{s.nothingWritten}</code>
    </div>
  );
}

