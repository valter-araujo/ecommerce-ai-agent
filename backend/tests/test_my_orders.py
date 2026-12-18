"""«My orders»: the session's customer only, newest first, with shipment and the product in the shopper's language."""

from datetime import UTC, datetime

from copilot.my_orders import MAX_ORDERS, my_orders_pipeline, order_from

ROW = {
    "_id": "ORD-100006",
    "status": "shipped",
    "placedAt": datetime(2026, 12, 19, 12, tzinfo=UTC),
    "items": [{"productId": "PRD-0041", "name": "Cedar Rain Jacket", "color": "black", "size": "S", "qty": 2}],
    "totals": {"total": 1689.38, "currency": "BRL"},
    "statusHistory": [{"status": "placed", "at": datetime(2026, 12, 19, 12, tzinfo=UTC)}],
    "shipment": [
        {
            "carrier": "Andes Express",
            "trackingNumber": "TRK1",
            "status": "in_transit",
            "eta": datetime(2026, 12, 25, tzinfo=UTC),
            "deliveredAt": None,
        }
    ],
    "products": [
        {
            "_id": "PRD-0041",
            "name": "Cedar Rain Jacket",
            "image": "rain-jacket",
            "locales": {"pt": {"name": "Jaqueta de Chuva Cedar"}},
        }
    ],
}


def test_pipeline_reads_only_the_session_customer_newest_first():
    pipeline = my_orders_pipeline("myonlineretail", "CUS-0020")
    assert pipeline[0] == {"$match": {"tenantId": "myonlineretail", "customerId": "CUS-0020"}}
    assert pipeline[1] == {"$sort": {"placedAt": -1}}
    assert pipeline[2] == {"$limit": MAX_ORDERS}
    assert [stage["$lookup"]["from"] for stage in pipeline if "$lookup" in stage] == ["shipments", "products"]


def test_order_carries_the_shipment_and_the_product_in_the_shopper_language():
    order = order_from(ROW, "pt-BR")
    assert order.items[0].name == "Jaqueta de Chuva Cedar"
    assert order.items[0].image == "rain-jacket"
    assert order.shipment is not None and order.shipment.tracking == "TRK1"
    assert order.shipment.eta == "2026-12-25T00:00:00+00:00"
    assert order.shipment.delivered_at is None


def test_english_reads_the_catalog_name_and_an_order_without_shipment_has_none():
    order = order_from({**ROW, "shipment": []}, "en")
    assert order.items[0].name == "Cedar Rain Jacket"
    assert order.shipment is None
