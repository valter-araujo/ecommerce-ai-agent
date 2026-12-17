// The only way the screen reaches data: the FastAPI endpoints. Never Atlas directly.
import type { Locale } from "./i18n";

export type Role = "agent" | "customer";
export interface CustomerCard {
  id: string;
  region: string;
  name: string | null;
  country: string | null;
  tier: string | null;
}
export interface Session {
  session_id: string;
  role: Role;
  customer: CustomerCard;
  messages_left: number;
}
export interface TraceEvent {
  node: string;
  op: "read" | "write" | "decide" | "llm";
  collection: string | null;
  detail: Record<string, unknown>;
  ms: number;
  node_ms?: number; // time of the whole node; repeated on each event of that node
}
export interface Turn {
  reply: string;
  route: string;
  role: Role;
  facts: Record<string, string>;
  trace: TraceEvent[];
  messages_left: number;
}

export interface Offer {
  product_id: string;
  name: string;
  sku: string;
  color: string;
  size: string;
  price: number;
  currency: string;
  warehouse: string;
  available: number;
  low_stock: boolean;
}
export interface PurchaseResult {
  status: "placed" | "sold_out";
  order_id: string | null;
  offer: Offer;
  purchases_left: number;
}
// One change seen by the change streams on orders and inventory (GET /api/live).
export interface LiveEvent {
  kind: "order_placed" | "order_status" | "stock";
  committed_at: string | null;
  atlas_to_api_ms: number | null;
  order_id?: string;
  customer_name?: string | null;
  country?: string | null;
  product?: string;
  color?: string;
  size?: string;
  total?: number;
  currency?: string;
  status?: string;
  previous_status?: string | null;
  by?: string | null;
  stock_id?: string;
  sku?: string;
  warehouse?: string;
  available?: number;
  before?: number | null;
  low_stock?: boolean;
}

// What POST /api/reset removed and restored (backend/copilot/demo_reset.py).
export interface ResetResult {
  purchases_removed: number;
  shipments_removed: number;
  events_removed: number;
  stock_rows_restored: number;
  demo_order_id: string;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, { headers: { "Content-Type": "application/json" }, ...init });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new ApiError(response.status, body.detail ?? response.statusText);
  }
  return response.json() as Promise<T>;
}

const post = <T>(path: string, body: unknown) => call<T>(path, { method: "POST", body: JSON.stringify(body) });

export const api = {
  customers: () => call<{ customers: CustomerCard[] }>("/api/customers").then((r) => r.customers),
  startSession: (accessCode: string, customerId: string) =>
    post<Session>("/api/session", { access_code: accessCode, customer_id: customerId }),
  switchCustomer: (sessionId: string, customerId: string) =>
    post<Session>("/api/session/customer", { session_id: sessionId, customer_id: customerId }),
  chat: (sessionId: string, message: string, locale: Locale) =>
    post<Turn>("/api/chat", { session_id: sessionId, message, locale }),
  offer: (sessionId: string, locale: Locale) =>
    call<{ offer: Offer; purchases_left: number }>(
      `/api/offer?session_id=${encodeURIComponent(sessionId)}&locale=${encodeURIComponent(locale)}`,
    ),
  purchase: (sessionId: string, locale: Locale) => post<PurchaseResult>("/api/purchase", { session_id: sessionId, locale }),
  liveUrl: (sessionId: string) => `/api/live?session_id=${encodeURIComponent(sessionId)}`,
  qrUrl: (sessionId: string) =>
    call<{ url: string }>(`/api/qr?session_id=${encodeURIComponent(sessionId)}`).then((r) => r.url),
  resetPreview: (sessionId: string) =>
    call<{ live_purchases: number }>(`/api/reset?session_id=${encodeURIComponent(sessionId)}`).then((r) => r.live_purchases),
  resetDemo: (sessionId: string) => post<ResetResult>("/api/reset", { session_id: sessionId }),
};
