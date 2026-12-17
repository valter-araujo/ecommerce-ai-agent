// Mirrors backend/copilot/pricing.py: each region's currency, its shipping fee and free-shipping threshold.
// Prices arrive from the server already in the shopper's currency; only the cart preview works out totals here.
// pricing.golden.json holds the numbers both sides are tested against (pricing.test.ts and test_pricing.py).

export const TAX_RATE = 0.1;

export interface ShippingRule {
  fee: number;
  freeFrom: number; // subtotal, in the same currency
}

export const REGION_CURRENCY: Record<string, string> = { US: "USD", EU: "EUR", LATAM: "BRL", APAC: "SGD" };

export const SHIPPING: Record<string, ShippingRule> = {
  USD: { fee: 6.95, freeFrom: 100 },
  EUR: { fee: 6.95, freeFrom: 100 },
  BRL: { fee: 37.9, freeFrom: 500 },
  SGD: { fee: 9.9, freeFrom: 130 },
};

export function currencyOf(region: string): string {
  return REGION_CURRENCY[region] ?? "USD";
}

export function shippingRule(currency: string): ShippingRule {
  return SHIPPING[currency] ?? SHIPPING.USD;
}
