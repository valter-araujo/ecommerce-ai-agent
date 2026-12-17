"""How a price and an order are worked out: the one rule for every screen, the synthetic orders and the live purchase.

The catalog keeps one base price per variant, in US dollars (variants[].price). Each region sells in its own
currency: the base price is converted at a fixed reference rate and rounded to that currency's retail ending
(211.99 USD -> 195.99 EUR, 1,145.90 BRL, 282.90 SGD). Shipping and the free-shipping threshold are set per
currency. Premises and dates: docs/precos-por-regiao.md.
"""

from dataclasses import dataclass

TAX_RATE = 0.10  # one rate in every region, shown apart from the price on the cart and the order


@dataclass(frozen=True)
class CurrencyRule:
    usd_per_unit: float  # invented reference rate, not market data; fx_rates start their daily walk here
    retail_ending: float  # cents every shelf price ends in: .99 or .90
    shipping_fee: float  # standard shipping below the threshold
    free_shipping_from: float  # subtotal after discount, in this currency


CURRENCY_RULES = {
    # USD and EUR: fee and threshold as the shipping policies of the knowledge base say (shipping-us.md, -eu.md).
    "USD": CurrencyRule(usd_per_unit=1.0, retail_ending=0.99, shipping_fee=6.95, free_shipping_from=100),
    "EUR": CurrencyRule(usd_per_unit=1.08, retail_ending=0.99, shipping_fee=6.95, free_shipping_from=100),
    # BRL and SGD: the USD fee and threshold converted and rounded to a round local amount.
    "BRL": CurrencyRule(usd_per_unit=0.185, retail_ending=0.90, shipping_fee=37.90, free_shipping_from=500),
    "SGD": CurrencyRule(usd_per_unit=0.75, retail_ending=0.90, shipping_fee=9.90, free_shipping_from=130),
}
REGION_CURRENCY = {"US": "USD", "EU": "EUR", "LATAM": "BRL", "APAC": "SGD"}
BASE_CURRENCY = "USD"
REFERENCE_USD_PER_UNIT = {code: rule.usd_per_unit for code, rule in CURRENCY_RULES.items()}


def to_usd(amount: float, usd_per_unit: float) -> float:
    return round(amount * usd_per_unit, 2)


def from_usd(amount_usd: float, currency: str) -> float:
    """Plain conversion to cents, no retail ending: for costs, which the shopper never sees."""
    return round(amount_usd / CURRENCY_RULES[currency].usd_per_unit, 2)


def retail_price(amount: float, currency: str) -> float:
    """The nearest amount with the currency's retail ending: 196.29 EUR -> 195.99, 1,145.89 BRL -> 1,145.90."""
    ending = CURRENCY_RULES[currency].retail_ending
    whole = max(round(amount - ending), 0)
    return round(whole + ending, 2)


def shelf_price(base_usd: float, currency: str) -> float:
    """What the shopper pays for one unit in this currency, from the catalog's base price in US dollars."""
    return retail_price(base_usd / CURRENCY_RULES[currency].usd_per_unit, currency)


def variant_price(variant: dict, currency: str) -> float:
    return shelf_price(variant["price"], currency)


def variant_cost(variant: dict, currency: str) -> float | None:
    """What the store paid for one unit, in the order's currency: the margin charts compare it with unitPrice."""
    cost = variant.get("unitCost")
    return None if cost is None else from_usd(cost, currency)


def max_base_price(max_price: float, currency: str) -> float:
    """A base-price ceiling (USD) that keeps every variant whose shelf price can be at most max_price.

    The retail ending moves a price by less than one unit of the currency, so one unit of slack is enough;
    the store drops the few extra cards by their shelf price.
    """
    return (max_price + 1) * CURRENCY_RULES[currency].usd_per_unit


def order_totals(items: list[dict], currency: str, discount_rate: float = 0.0) -> dict:
    """Subtotal, discount, shipping, tax and total of order items ({unitPrice, qty}), rounded to cents.

    The discount (a coupon) comes off the subtotal before shipping and tax are worked out.
    """
    rule = CURRENCY_RULES[currency]
    subtotal = round(sum(item["unitPrice"] * item["qty"] for item in items), 2)
    discount = round(subtotal * discount_rate, 2)
    discounted = round(subtotal - discount, 2)
    shipping = 0.0 if discounted >= rule.free_shipping_from else rule.shipping_fee
    tax = round(discounted * TAX_RATE, 2)
    return {
        "subtotal": subtotal,
        "discount": discount,
        "shipping": shipping,
        "tax": tax,
        "total": round(discounted + shipping + tax, 2),
        "currency": currency,
    }
