// The only way the screen reaches data: the FastAPI endpoints. Never Atlas directly.
import type { Locale } from "./i18n";

export type Role = "agent" | "customer";
export interface CustomerCard {
  id: string;
  region: string; // where they shop from: prices, stock, policies (Mexico: US)
  market?: string; // the customer's own region, on their chip (Mexico: LATAM)
  name: string | null;
  country: string | null;
  tier: string | null;
}
/** A store visitor who has not said who they are: browses the US store, signs in to buy or talk to Mira. */
export interface AppVersion {
  version: string;
  started_at: string;
}
export const GUEST_ID = "GUEST";
export interface Session {
  session_id: string;
  role: Role;
  customer: CustomerCard;
  purchases_left: number;
  /** The API can transcribe voice (OpenAI key set, not in replay mode): show the microphone. */
  voice?: boolean;
}
export interface TraceEvent {
  node: string;
  op: "read" | "write" | "decide" | "llm";
  collection: string | null;
  detail: Record<string, unknown>;
  ms: number;
  node_ms?: number; // time of the whole node; repeated on each event of that node
}
/** Where a turn comes from (backend/copilot/roles.py Channel). A screen is never the real WhatsApp. */
export type Channel = "web" | "whatsapp_sim";

export interface Turn {
  reply: string;
  route: string;
  role: Role;
  facts: Record<string, string>;
  trace: TraceEvent[];
  thread_id?: string; // short-term memory key: "customerId:sessionId"
}
/** The compiled graph as /api/graph serves it: the code is the source of the drawing's check. */
export interface GraphEdge {
  source: string;
  target: string;
  conditional: boolean;
}
export interface GraphStructure {
  mermaid: string;
  nodes: string[];
  edges: GraphEdge[];
  retention_days?: Retention; // TTL of each memory collection, from the backend settings
}
/** Days a memory collection keeps a document before its TTL index removes it. */
export type Retention = Record<string, number>;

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
// One change seen by the change streams on orders, inventory and store feedback (GET /api/live).
export interface LiveEvent {
  kind: "order_placed" | "order_status" | "stock" | "restock_request" | "report" | "back_in_stock";
  committed_at: string | null;
  atlas_to_api_ms: number | null;
  order_id?: string;
  customer_name?: string | null;
  country?: string | null;
  product?: string;
  lines?: number; // products in the order: a cart order shows "Coat + 2"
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
  region?: string;
  channel?: string; // restock_request: where the shopper wants the notice
  reason?: string; // report
  waiting?: number; // back_in_stock: shoppers who asked
  channels?: Record<string, number>;
}

// The store window (backend/copilot/store.py). Prices are in the region's currency.
export type SearchMode = "exact" | "smart" | "combined";
export interface ProductCard {
  id: string;
  name: string;
  description: string;
  category: string;
  image: string;
  attributes: { material?: string; waterproof?: boolean; sole?: string; fit?: string };
  colors: string[];
  sizes: string[];
  price: number;
  currency: string;
  rating: { average: number | null; count: number };
  units: number;
  units_by_variant: Record<string, number>; // "color/size" -> units in the shopper's region
  score: number | null;
  /** Combined mode: the product's 1-based rank in the words and the meaning search, null where it was not found. */
  ranks?: Record<FusedSearch, number | null> | null;
  /** Combined by score: the product's normalized score (0..1) in each search, null where it was not found. */
  notes?: Record<FusedSearch, number | null> | null;
  low_stock: boolean;
}
export type FusedSearch = "words" | "meaning";
/** How the combined search merges its two lists: by rank ($rankFusion) or by score ($scoreFusion). */
export type Fusion = "rank" | "score";
export type Facets = Record<"category" | "color" | "size" | "material", Record<string, number>>;
export interface StoreFilters {
  category: string[];
  color: string[];
  size: string[];
  material: string[];
  waterproof: boolean | null;
  in_stock: boolean;
}
export interface SearchResult {
  products: ProductCard[];
  facets: Facets;
  atlas: { mode: SearchMode | null; pipeline: unknown[]; ms: number; fusion?: FusionCounts | null; fused_by?: Fusion | null };
}
/** Combined mode: how many shown products each search found, and how many both did. */
export interface FusionCounts {
  words: number;
  meaning: number;
  both: number;
}
export interface ProductDetail {
  product: ProductCard;
  stock_by_region: Record<string, number>;
}

/** The query string of a store search: lists repeat the key (?color=navy&color=red), as FastAPI reads them. */
export function searchQuery(
  sessionId: string,
  text: string,
  mode: SearchMode,
  locale: Locale,
  filters: StoreFilters,
  prefer: string[] = [],
  fusion: Fusion = "rank",
): string {
  const params = new URLSearchParams({ session_id: sessionId, q: text, mode, locale, fusion });
  for (const category of prefer) params.append("prefer", category);
  for (const key of ["category", "color", "size", "material"] as const) {
    for (const value of filters[key]) params.append(key, value);
  }
  if (filters.waterproof !== null) params.set("waterproof", String(filters.waterproof));
  if (filters.in_stock) params.set("in_stock", "true");
  return params.toString();
}

// What POST /api/reset removed and restored (backend/copilot/demo_reset.py).
export interface ResetResult {
  purchases_removed: number;
  shipments_removed: number;
  events_removed: number;
  feedback_removed: number;
  stock_rows_restored: number;
  demo_order_id: string;
}

export class ApiError extends Error {
  /** The part the API names when it is down (503 body "component"): "atlas", "llm"… */
  constructor(public status: number, message: string, public component?: string) {
    super(message);
  }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, { headers: { "Content-Type": "application/json" }, ...init });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new ApiError(response.status, body.detail ?? response.statusText, body.component);
  }
  return response.json() as Promise<T>;
}

const post = <T>(path: string, body: unknown) => call<T>(path, { method: "POST", body: JSON.stringify(body) });

/** GET /api/health: each component's last known state. 503 still carries the body, so it is read either way. */
export interface Health {
  status: "ok" | "degraded";
  components?: Record<string, { state: "up" | "down" | "off" | "checking"; reason: string }>;
}
async function health(): Promise<Health> {
  const response = await fetch("/api/health");
  if (response.status !== 200 && response.status !== 503) throw new ApiError(response.status, response.statusText);
  return response.json() as Promise<Health>;
}

export const api = {
  health,
  customers: () => call<{ customers: CustomerCard[] }>("/api/customers").then((r) => r.customers),
  startSession: (accessCode: string, customerId: string, visitorId: string) =>
    post<Session>("/api/session", { access_code: accessCode, customer_id: customerId, visitor_id: visitorId }),
  version: () => call<AppVersion>("/api/version"),
  graph: () => call<GraphStructure>("/api/graph"),
  signIn: (sessionId: string, customerId: string) =>
    post<Session>("/api/session/sign-in", { session_id: sessionId, customer_id: customerId }),
  switchCustomer: (sessionId: string, customerId: string) =>
    post<Session>("/api/session/customer", { session_id: sessionId, customer_id: customerId }),
  chat: (sessionId: string, message: string, locale: Locale, channel: Channel = "web") =>
    post<Turn>("/api/chat", { session_id: sessionId, message, locale, channel }),
  offer: (sessionId: string, locale: Locale) =>
    call<{ offer: Offer; purchases_left: number }>(
      `/api/offer?session_id=${encodeURIComponent(sessionId)}&locale=${encodeURIComponent(locale)}`,
    ),
  /** The recording as the body, in the browser's own format; the text comes back, nothing is sent to the agent. */
  voice: (sessionId: string, locale: Locale, audio: Blob) => {
    const query = new URLSearchParams({ session_id: sessionId, locale });
    return call<{ text: string }>(`/api/voice?${query}`, {
      method: "POST",
      headers: { "Content-Type": audio.type || "audio/webm" },
      body: audio,
    });
  },
  purchase: (sessionId: string, locale: Locale) => post<PurchaseResult>("/api/purchase", { session_id: sessionId, locale }),
  liveUrl: (sessionId: string) => `/api/live?session_id=${encodeURIComponent(sessionId)}`,
  qrUrl: (sessionId: string) =>
    call<{ url: string }>(`/api/qr?session_id=${encodeURIComponent(sessionId)}`).then((r) => r.url),
  resetPreview: (sessionId: string) =>
    call<{ live_purchases: number }>(`/api/reset?session_id=${encodeURIComponent(sessionId)}`).then((r) => r.live_purchases),
  resetDemo: (sessionId: string) => post<ResetResult>("/api/reset", { session_id: sessionId }),
  search: (
    sessionId: string,
    text: string,
    mode: SearchMode,
    locale: Locale,
    filters: StoreFilters,
    prefer: string[] = [],
    fusion: Fusion = "rank",
  ) => call<SearchResult>(`/api/store/search?${searchQuery(sessionId, text, mode, locale, filters, prefer, fusion)}`),
  account: (sessionId: string) => call<MyAccount>(`/api/store/account?session_id=${encodeURIComponent(sessionId)}`),
  forgetPreference: (sessionId: string, factType: string) =>
    call<{ deleted: boolean }>(
      `/api/store/account/preferences/${encodeURIComponent(factType)}?session_id=${encodeURIComponent(sessionId)}`,
      { method: "DELETE" },
    ),
  myOrders: (sessionId: string, locale: Locale) =>
    call<MyOrders>(`/api/store/orders?session_id=${encodeURIComponent(sessionId)}&locale=${locale}`),
  profile: (sessionId: string) => call<ShopperProfile>(`/api/store/profile?session_id=${encodeURIComponent(sessionId)}`),
  product: (sessionId: string, productId: string, locale: Locale) =>
    call<ProductDetail>(
      `/api/store/products/${encodeURIComponent(productId)}?session_id=${encodeURIComponent(sessionId)}&locale=${locale}`,
    ),
  similar: (sessionId: string, productId: string, locale: Locale, size: string | null) =>
    call<{ products: ProductCard[] }>(
      `/api/store/products/${encodeURIComponent(productId)}/similar?` +
        new URLSearchParams({ session_id: sessionId, locale, ...(size ? { size } : {}) }).toString(),
    ).then((r) => r.products),
};

// The cart's purchase (POST /api/store/checkout): every line and the order in one transaction, or nothing.
export interface CheckoutLine {
  product_id: string;
  color: string;
  size: string;
  qty: number;
}
export interface StockAfter {
  sku: string;
  warehouse: string;
  available: number;
}
export interface CheckoutResult {
  status: "placed" | "sold_out";
  order_id: string | null;
  totals: { subtotal: number; shipping: number; tax: number; total: number; currency: string } | null;
  sold_out: CheckoutLine[];
  stock: StockAfter[];
  purchases_left: number;
  atlas: { ms: number; transaction: string[] };
}
export type CartStep = "add_to_cart" | "checkout_started";

export const storeCart = {
  checkout: (sessionId: string, locale: Locale, lines: CheckoutLine[]) =>
    post<CheckoutResult>("/api/store/checkout", { session_id: sessionId, locale, lines }),
  step: (sessionId: string, locale: Locale, step: CartStep, line: CheckoutLine) =>
    post<{ recorded: string }>("/api/store/cart/step", { session_id: sessionId, locale, step, line }).catch(() => null),
};

// «My orders» (GET /api/store/orders): the session customer's orders with shipment and products, read as retail_ro.
export interface MyOrderItem {
  product_id: string;
  name: string;
  image: string;
  color: string;
  size: string;
  qty: number;
}
export interface MyOrder {
  id: string;
  placed_at: string;
  status: string;
  total: number;
  currency: string;
  items: MyOrderItem[];
  shipment: { carrier: string; tracking: string; status: string; eta: string | null; delivered_at: string | null } | null;
  history: { status: string; at: string }[];
}
export interface MyOrders {
  guest: boolean;
  orders: MyOrder[];
  atlas: { ms: number; pipeline: unknown[] };
}

// «Minha conta» (GET /api/store/account): only fields that exist in customers, agent_memories, restock_requests.
export interface MyAccount {
  guest: boolean;
  customer?: { id: string; name: string | null; country: string | null; region: string | null; locale: string | null; since: string | null };
  preferences?: { key: string; value: string; at: string | null }[];
  alerts?: { product_id: string; name: string; sku: string; color: string; size: string; channel: string; region: string }[];
  atlas?: { ms: number; sources: string[] };
}

// What the store knows of the shopper (GET /api/store/profile): sizes from Mira's memory, categories from orders.
export interface ShopperProfile {
  sizes: { clothing: string | null; shoe: string | null };
  categories: string[];
  atlas: { ms: number; sources: string[] };
}

// «Avise-me» and «Relatar um problema» (backend/copilot/store_feedback.py), written by checkout_app.
export type NoticeChannel = "mira" | "whatsapp";
export interface RestockNotice {
  sku: string;
  color: string;
  size: string;
  channel: NoticeChannel;
  region: string;
}
// «Favoritos» (backend/copilot/favorites.py), written by checkout_app: the heart on each product.
export interface Favorite {
  product_id: string;
  name: string;
  image: string;
  color: string | null;
  saved_at: string;
}
export interface AtlasWrite {
  ms: number;
  write: string;
}
export interface FavoriteList {
  favorites: Favorite[];
  atlas: { ms: number; sources: string[] };
}
export type ReportReason = "missing_info" | "photos_mismatch" | "price" | "offensive" | "unsafe" | "other";

const sessionQuery = (sessionId: string, locale: Locale) =>
  `session_id=${encodeURIComponent(sessionId)}&locale=${encodeURIComponent(locale)}`;

export const storeFeedback = {
  notices: (sessionId: string, productId: string, locale: Locale) =>
    call<{ requests: RestockNotice[] }>(
      `/api/store/products/${encodeURIComponent(productId)}/restock?${sessionQuery(sessionId, locale)}`,
    ).then((r) => r.requests),
  notify: (sessionId: string, locale: Locale, line: Omit<CheckoutLine, "qty">, channel: NoticeChannel, whatsapp?: string) =>
    post<{ request: RestockNotice }>("/api/store/restock", { session_id: sessionId, locale, ...line, channel, whatsapp }).then(
      (r) => r.request,
    ),
  cancel: (sessionId: string, sku: string, locale: Locale) =>
    call<{ cancelled: boolean }>(`/api/store/restock/${encodeURIComponent(sku)}?${sessionQuery(sessionId, locale)}`, {
      method: "DELETE",
    }),
  report: (sessionId: string, locale: Locale, productId: string, reason: ReportReason, text: string) =>
    post<{ recorded: ReportReason }>("/api/store/report", { session_id: sessionId, locale, product_id: productId, reason, text }),
};

const favoritePath = (sessionId: string, productId: string, locale: Locale) =>
  `/api/store/favorites/${encodeURIComponent(productId)}?${sessionQuery(sessionId, locale)}`;

export const favorites = {
  list: (sessionId: string, locale: Locale) => call<FavoriteList>(`/api/store/favorites?${sessionQuery(sessionId, locale)}`),
  save: (sessionId: string, productId: string, locale: Locale) =>
    call<{ favorite: Favorite; atlas: AtlasWrite }>(favoritePath(sessionId, productId, locale), { method: "PUT" }),
  remove: (sessionId: string, productId: string, locale: Locale) =>
    call<{ removed: boolean; atlas: AtlasWrite }>(favoritePath(sessionId, productId, locale), { method: "DELETE" }),
};
