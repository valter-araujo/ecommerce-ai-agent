// The two Atlas Charts dashboards shown inside the MyOnlineRetail frame (/insights, support-agent mode).
// Both are embedded without sign-in: they show synthetic aggregates only (Charts: Embed → Unauthenticated).

export const CHARTS_BASE_URL = "https://charts.mongodb.com/charts-ecommerce-ai-agent-epazivs";
export type Board = "store" | "agent";
export const BOARDS: Board[] = ["store", "agent"];
export const DASHBOARD_IDS: Record<Board, string> = {
  store: "73619c2d-752d-4cd7-8fad-4854216ac23a",
  agent: "e19050c6-3032-429f-804e-cf21834f36e1",
};
export const REFRESH_MS = 60_000; // Charts serves data at most this old (its minimum)
export const STALE_MS = 120_000; // two refreshes missed: the status chip stops claiming fresh data
const SHOWN_ZONE = "America/Sao_Paulo"; // the dashboards group hours and days in BRT

export function atlasUrl(board: Board): string {
  return `${CHARTS_BASE_URL}/dashboards/${DASHBOARD_IDS[board]}`;
}

export function isStale(lastRefresh: number | null, now: number): boolean {
  return lastRefresh === null || now - lastRefresh > STALE_MS;
}

/** "14:58", the moment in Brasília time, whatever the projector's own zone is. */
export function brtClock(at: number): string {
  return new Intl.DateTimeFormat("pt-BR", { hour: "2-digit", minute: "2-digit", timeZone: SHOWN_ZONE }).format(at);
}
