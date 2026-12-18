// Operations panel "Live" tab: orders, stock, «Avise-me» notices and product reports as Atlas changes them,
// seen through change streams.
import type { LiveEvent } from "../api";
import type { Messages } from "../i18n";
import type { Locale } from "../i18n";
import { cityOf, formatMoney, type LiveFeed } from "../liveFeed";
import { REGION_PLACE } from "../store/storeText";

const MS_PER_MINUTE = 60_000;

export function LivePanel({ t, feed, locale, now }: { t: Messages; feed: LiveFeed; locale: string; now: number }) {
  return (
    <section className="live" aria-label={t.liveTab} aria-live="polite">
      <p className="live-status">
        <span className={feed.connected ? "dot on" : "dot"} aria-hidden="true" />
        {feed.connected ? t.liveConnected : t.liveOff}
      </p>
      {feed.latestStock && <StockCard t={t} stock={feed.latestStock} />}
      {feed.events[0]?.atlas_to_api_ms != null && (
        <p className="live-status">
          {t.atlasToApi} <span className="latency">{feed.events[0].atlas_to_api_ms} ms</span>
        </p>
      )}
      {feed.events.length === 0 && <p className="io-empty">{t.liveEmpty}</p>}
      <ul className="feed">
        {feed.events.map((event, index) => (
          <FeedRow key={`${event.committed_at}-${index}`} t={t} event={event} fresh={index < 2} locale={locale} now={now} />
        ))}
      </ul>
    </section>
  );
}

function StockCard({ t, stock }: { t: Messages; stock: LiveEvent }) {
  const city = cityOf(stock.warehouse);
  return (
    <div className={stock.low_stock ? "stock-card alert" : "stock-card"}>
      <div className="stock-head">
        <strong>{stock.sku}</strong>
        <span className="mono">{stock.warehouse}</span>
      </div>
      <div className="stock-units">
        {stock.before != null && stock.before !== stock.available && <span className="from">{stock.before}</span>}
        {stock.available} <span className="unit">{t.stockAvailable}</span>
      </div>
      {stock.low_stock && <p className="warn">⚠ {t.lowStock(stock.available ?? 0, city)}</p>}
    </div>
  );
}

const INSERTS = new Set<LiveEvent["kind"]>(["order_placed", "restock_request", "report"]);

function FeedRow({ t, event, fresh, locale, now }: { t: Messages; event: LiveEvent; fresh: boolean; locale: string; now: number }) {
  const insert = INSERTS.has(event.kind);
  return (
    <li className={fresh ? "event fresh" : "event"}>
      <span className={`op ${insert ? "insert" : "update"} kind-${event.kind}`}>{insert ? "INSERT" : "UPDATE"}</span>
      <span className="what">{describe(t, event, locale)}</span>
      <span className="when">{age(t, event.committed_at, now)}</span>
    </li>
  );
}

function describe(t: Messages, event: LiveEvent, locale: string) {
  const who = [event.customer_name, event.country && `(${event.country})`].filter(Boolean).join(" ");
  const others = (event.lines ?? 1) - 1;
  const item = [event.product, event.color, event.size, others > 0 ? `+ ${others}` : ""].filter(Boolean).join(" ");
  const place = REGION_PLACE[locale as Locale]?.[event.region ?? ""] ?? event.region;
  if (event.kind === "restock_request") {
    return (
      <>
        <strong>{t.noticeLabel}</strong> {who && `· ${who}`}
        <br />
        {item} · {place} · {t.channelNames[event.channel ?? ""] ?? event.channel}
      </>
    );
  }
  if (event.kind === "report") {
    return (
      <>
        <strong>{t.reportLabel}</strong> {who && `· ${who}`}
        <br />
        {t.reportNames[event.reason ?? ""] ?? event.reason} · {event.product} · {place}
      </>
    );
  }
  if (event.kind === "back_in_stock") {
    const channels = Object.entries(event.channels ?? {}).map(([name, count]) => `${t.channelNames[name] ?? name} ${count}`);
    return (
      <>
        <strong>{t.backInStockLabel}</strong> {item} · {cityOf(event.warehouse)}
        <br />
        {t.waitingFor(event.waiting ?? 0)} · {channels.join(" · ")}
      </>
    );
  }
  if (event.kind === "stock") {
    return (
      <>
        <strong>{t.stockLabel}</strong> {event.sku} · {cityOf(event.warehouse)}
        <br />
        <span className="mono">{event.before == null ? event.available : `${event.before} → ${event.available}`}</span>
      </>
    );
  }
  const status = (name?: string | null) => (name ? (t.statusNames[name] ?? name) : "");
  return (
    <>
      <strong>{t.orderLabel} {event.order_id}</strong> {who && `· ${who}`}
      <br />
      {event.kind === "order_placed"
        ? `${item} · ${formatMoney(event.total, event.currency, locale)}`
        : `${status(event.previous_status)} → ${status(event.status)} ${event.by === "atlas-trigger" ? t.byTrigger : ""}`}
    </>
  );
}

function age(t: Messages, committedAt: string | null, now: number): string {
  if (!committedAt) return "";
  const minutes = Math.floor((now - Date.parse(committedAt)) / MS_PER_MINUTE);
  return minutes < 1 ? t.now : t.minutesAgo(minutes);
}
