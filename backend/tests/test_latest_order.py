"""«Where is my last order?» must point the model at the newest order, not at the one with a shipment."""

from datetime import UTC, datetime

from copilot.graph.nodes import LATEST_ORDER_NOTE, context_block
from copilot.routes import Route

CUSTOMER = {"_id": "CUS-0001", "displayName": "Javier Ortega", "region": "EU", "tier": "plus"}


def order(order_id: str, day: int, shipment=None) -> dict:
    placed = datetime(2026, 12, day, 12, tzinfo=UTC)
    return {"_id": order_id, "status": "placed", "placedAt": placed, "items": [{"name": "Bolsa"}], "shipment": shipment}


def test_several_orders_say_the_first_is_the_latest():
    orders = [order("ORD-377254", 18), order("ORD-100002", 14, {"carrier": "Rapido Post"})]

    lines = context_block({"customer": CUSTOMER, "route": Route.ORDERS, "orders": orders}).splitlines()

    note = lines.index(LATEST_ORDER_NOTE)
    assert lines[note + 1].startswith("Order ORD-377254")


def test_one_order_needs_no_note():
    block = context_block({"customer": CUSTOMER, "route": Route.ORDERS, "orders": [order("ORD-377254", 18)]})

    assert LATEST_ORDER_NOTE not in block


def test_asking_for_the_latest_order_reads_only_the_newest():
    from copilot.tools.orders_lookup import MAX_ORDERS, orders_limit

    query = {"tenantId": "t", "customerId": "CUS-0001"}
    for text in ("Where is my last order?", "Onde está meu último pedido?", "¿Dónde está mi último pedido?"):
        assert orders_limit(query, text) == 1
    assert orders_limit(query, "Where are my orders?") == MAX_ORDERS
    assert orders_limit({**query, "_id": {"$in": ["ORD-1"]}}, "last order ORD-1") == MAX_ORDERS
