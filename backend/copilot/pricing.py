"""How an order is priced: one rule for the synthetic orders and for the live purchase."""

REGION_CURRENCY = {"US": "USD", "EU": "EUR", "LATAM": "BRL", "APAC": "SGD"}
FREE_SHIPPING_FROM = 100  # subtotal, in the order's currency
SHIPPING_FEE = 6.95
TAX_RATE = 0.10


def order_totals(items: list[dict], currency: str) -> dict:
    """Subtotal, shipping, tax and total of order items ({unitPrice, qty}), rounded to cents."""
    subtotal = round(sum(item["unitPrice"] * item["qty"] for item in items), 2)
    shipping = 0.0 if subtotal >= FREE_SHIPPING_FROM else SHIPPING_FEE
    tax = round(subtotal * TAX_RATE, 2)
    return {
        "subtotal": subtotal,
        "shipping": shipping,
        "tax": tax,
        "total": round(subtotal + shipping + tax, 2),
        "currency": currency,
    }
