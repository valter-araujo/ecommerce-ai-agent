// Phone (customer mode): the one product on offer and its "Buy now" button (live purchase, DIF-10).
import { useEffect, useState } from "react";
import { api, ApiError, type Offer, type Session } from "../api";
import type { Locale, Messages } from "../i18n";
import { cityOf, formatMoney } from "../liveFeed";

const PURCHASE_OFF = 503;
const LIMIT_REACHED = 429;

type Outcome = { kind: "placed"; orderId: string } | { kind: "sold_out" } | { kind: "limit" } | { kind: "error" };

export function BuyCard({ t, session, locale }: { t: Messages; session: Session; locale: Locale }) {
  const [offer, setOffer] = useState<Offer | null>(null);
  const [left, setLeft] = useState(0);
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);

  useEffect(() => {
    api
      .offer(session.session_id, locale)
      .then((answer) => {
        setOffer(answer.offer);
        setLeft(answer.purchases_left);
      })
      .catch(() => setOffer(null)); // purchase off (no checkout user) or no offer: the card stays hidden
  }, [session.session_id, session.customer.id, locale]);

  if (offer === null) return null;

  async function buy() {
    setBusy(true);
    try {
      const result = await api.purchase(session.session_id, locale);
      setOffer(result.offer);
      setLeft(result.purchases_left);
      setOutcome(result.order_id ? { kind: "placed", orderId: result.order_id } : { kind: "sold_out" });
    } catch (error) {
      const status = error instanceof ApiError ? error.status : 0;
      setOutcome(status === LIMIT_REACHED ? { kind: "limit" } : { kind: "error" });
      if (status === PURCHASE_OFF) setOffer(null);
    } finally {
      setBusy(false);
    }
  }

  const city = cityOf(offer.warehouse);
  const soldOut = offer.available <= 0;
  return (
    <section className="buy-card" aria-label={offer.name}>
      <div className="buy-info">
        <strong>{offer.name} · {offer.color} {offer.size}</strong>
        <span className="price">{formatMoney(offer.price, offer.currency, locale)}</span>
        <span className={soldOut ? "units muted" : offer.low_stock ? "units low" : "units"}>
          {soldOut ? t.soldOutIn(city) : t.unitsLeft(offer.available, city)}
        </span>
      </div>
      <button type="button" className="primary" disabled={soldOut || busy || left <= 0} onClick={() => void buy()}>
        {soldOut ? t.soldOut : busy ? t.buying : t.buyNow}
      </button>
      <p className="fine-print" role="status">{note(t, outcome, soldOut, left)}</p>
    </section>
  );
}

function note(t: Messages, outcome: Outcome | null, soldOut: boolean, left: number): string {
  if (outcome?.kind === "placed") return `${t.orderPlaced(outcome.orderId)} ${t.purchasesLeft(left)}`;
  if (outcome?.kind === "limit" || left <= 0) return t.purchaseLimit;
  if (outcome?.kind === "error") return t.errorGeneric;
  if (outcome?.kind === "sold_out" || soldOut) return t.soldOutNote;
  return t.fictionalPurchase;
}
