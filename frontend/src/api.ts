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
  qrUrl: (sessionId: string) =>
    call<{ url: string }>(`/api/qr?session_id=${encodeURIComponent(sessionId)}`).then((r) => r.url),
};
