"""How an order is priced: one rule for the synthetic orders and for the live purchase."""

REGION_CURRENCY = {"US": "USD", "EU": "EUR", "LATAM": "BRL", "APAC": "SGD"}
FREE_SHIPPING_FROM = 100  # subtotal, in the order's currency
SHIPPING_FEE = 6.95
TAX_RATE = 0.10


def order_totals(items: list[dict], currency: str, discount_rate: float = 0.0) -> dict:
    """Subtotal, discount, shipping, tax and total of order items ({unitPrice, qty}), rounded to cents.

    The discount (a coupon) comes off the subtotal before shipping and tax are worked out.
    """
    subtotal = round(sum(item["unitPrice"] * item["qty"] for item in items), 2)
    discount = round(subtotal * discount_rate, 2)
    discounted = round(subtotal - discount, 2)
    shipping = 0.0 if discounted >= FREE_SHIPPING_FROM else SHIPPING_FEE
    tax = round(discounted * TAX_RATE, 2)
    return {
        "subtotal": subtotal,
        "discount": discount,
        "shipping": shipping,
        "tax": tax,
        "total": round(discounted + shipping + tax, 2),
        "currency": currency,
    }
