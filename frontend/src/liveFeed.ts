// The projector's live feed: orders and stock as Atlas changes them (change streams, via SSE).
import { useEffect, useState } from "react";
import { api, type LiveEvent } from "./api";

const KEPT_EVENTS = 20;
// Warehouse codes in the data, as a person reads them on the screen.
const WAREHOUSE_CITY: Record<string, string> = {
  "WH-LATAM-SAO": "São Paulo",
  "WH-EU-MAD": "Madrid",
  "WH-EU-FRA": "Frankfurt",
  "WH-US-EAST": "US East",
  "WH-US-WEST": "US West",
  "WH-APAC-SIN": "Singapore",
};

export const cityOf = (warehouse?: string) => (warehouse ? (WAREHOUSE_CITY[warehouse] ?? warehouse) : "");

export interface LiveFeed {
  connected: boolean;
  events: LiveEvent[]; // newest first
  latestStock: LiveEvent | null;
  received: number; // events since the screen opened, for the tab badge
}

// Newest first, at most KEPT_EVENTS.
export function withEvent(events: LiveEvent[], event: LiveEvent): LiveEvent[] {
  return [event, ...events].slice(0, KEPT_EVENTS);
}

export function latestStockOf(events: LiveEvent[]): LiveEvent | null {
  return events.find((event) => event.kind === "stock") ?? null;
}

export function useLiveFeed(sessionId: string): LiveFeed {
  const [connected, setConnected] = useState(false);
  const [events, setEvents] = useState<LiveEvent[]>([]);
  const [received, setReceived] = useState(0);

  useEffect(() => {
    const source = new EventSource(api.liveUrl(sessionId));
    source.addEventListener("snapshot", (message) => {
      const snapshot = JSON.parse((message as MessageEvent).data) as { status: { connected: boolean }; events: LiveEvent[] };
      setConnected(snapshot.status.connected);
      setEvents([...snapshot.events].reverse().slice(0, KEPT_EVENTS));
    });
    source.addEventListener("change", (message) => {
      setConnected(true);
      setEvents((current) => withEvent(current, JSON.parse((message as MessageEvent).data) as LiveEvent));
      setReceived((count) => count + 1);
    });
    source.onerror = () => setConnected(false); // EventSource reconnects by itself
    return () => source.close();
  }, [sessionId]);

  return { connected, events, latestStock: latestStockOf(events), received };
}

export function formatMoney(value: number | undefined, currency: string | undefined, locale: string): string {
  if (value === undefined || !currency) return "";
  return new Intl.NumberFormat(locale, { style: "currency", currency }).format(value);
}
