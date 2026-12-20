// Which part is out when a call fails: the store says it instead of showing an empty page.
import { ApiError } from "./api";

/** api: the store's server does not answer; atlas: the API answers but the database does not. */
export type Outage = "api" | "atlas";

/** How often a screen that lost a part tries again. The API probes Atlas every 15 s too. */
export const OUTAGE_RETRY_MS = 15_000;

// The proxy answers these when the API container is stopped or does not answer in time.
const PROXY_WITHOUT_API = new Set([502, 504]);

export function outageOf(error: unknown): Outage | null {
  if (error instanceof ApiError) {
    if (error.component === "atlas") return "atlas";
    return !error.component && PROXY_WITHOUT_API.has(error.status) ? "api" : null;
  }
  return error instanceof TypeError ? "api" : null; // fetch reached no server at all
}
