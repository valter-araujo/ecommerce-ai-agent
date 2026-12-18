// «My orders» logic, apart from the screen: the delivery steps, the period and tab filters, the return window.
import type { MyOrder } from "../api";

export const STEPS = ["placed", "processing", "shipped", "delivered"] as const;
export type OrdersTab = "all" | "on_the_way" | "delivered";
export const PERIODS = [3, 12, 0] as const; // months; 0 = every order
export const RETURN_DAYS = 30; // as the store promises: «free returns within 30 days»
const ON_THE_WAY = new Set(["placed", "processing", "shipped"]);
const DAY_MS = 86_400_000;

/** How far the order went on the four steps; -1 when it left them (cancelled, return requested). */
export function stepIndex(status: string): number {
  return STEPS.indexOf(status as (typeof STEPS)[number]);
}

export function inTab(order: MyOrder, tab: OrdersTab): boolean {
  if (tab === "on_the_way") return ON_THE_WAY.has(order.status);
  if (tab === "delivered") return order.status === "delivered";
  return true;
}

export function inPeriod(order: MyOrder, months: number, now: Date): boolean {
  if (months === 0) return true;
  const since = new Date(now);
  since.setMonth(since.getMonth() - months);
  return new Date(order.placed_at) >= since;
}

/** The words typed match an item's name or the order number. */
export function matches(order: MyOrder, words: string): boolean {
  const query = words.trim().toLowerCase();
  if (!query) return true;
  return order.id.toLowerCase().includes(query) || order.items.some((item) => item.name.toLowerCase().includes(query));
}

/** The last day of free returns, counted from the delivery; null before it is delivered. */
export function returnUntil(order: MyOrder): Date | null {
  const delivered = order.shipment?.delivered_at;
  return order.status === "delivered" && delivered ? new Date(new Date(delivered).getTime() + RETURN_DAYS * DAY_MS) : null;
}

export function shownOrders(orders: MyOrder[], tab: OrdersTab, months: number, words: string, now: Date): MyOrder[] {
  return orders.filter((order) => inTab(order, tab) && inPeriod(order, months, now) && matches(order, words));
}
