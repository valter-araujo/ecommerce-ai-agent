"""«Minha conta»: what the store knows of the signed-in customer, from what exists in Atlas only.

customers (name, country, region, language, since) and restock_requests are read as retail_ro;
the preferences Mira keeps come from agent_memories (copilot_app). Nothing here invents a field:
there is no e-mail, phone or address in customers, so the page has none.
"""

from datetime import datetime

from pymongo.database import Database

from copilot import db

MAX_ALERTS = 20
CUSTOMER_FIELDS = {"displayName": 1, "country": 1, "region": 1, "locale": 1, "createdAt": 1}
ALERT_FIELDS = {"_id": 0, "productId": 1, "name": 1, "sku": 1, "color": 1, "size": 1, "channel": 1, "region": 1}


def account_card(database: Database, tenant_id: str, customer_id: str) -> dict:
    found = database[db.CUSTOMERS].find_one({"_id": customer_id, "tenantId": tenant_id}, CUSTOMER_FIELDS) or {}
    return {
        "id": customer_id,
        "name": found.get("displayName"),
        "country": found.get("country"),
        "region": found.get("region"),  # the customer's own region (Mexico: LATAM, though it ships from the US)
        "locale": found.get("locale"),
        "since": iso(found.get("createdAt")),
    }


def restock_alerts(database: Database, tenant_id: str, customer_id: str, region: str) -> list[dict]:
    """The shopper's «Avise-me» in the region they shop from (where a cancel applies)."""
    query = {"tenantId": tenant_id, "customerId": customer_id, "region": region}
    cursor = database[db.RESTOCK_REQUESTS].find(query, ALERT_FIELDS).sort("createdAt", -1).limit(MAX_ALERTS)
    return [
        {
            "product_id": alert.get("productId"),
            "name": alert.get("name"),
            "sku": alert.get("sku"),
            "color": alert.get("color"),
            "size": alert.get("size"),
            "channel": alert.get("channel"),
            "region": alert.get("region"),
        }
        for alert in cursor
    ]


def preference_rows(dated: list[tuple[str, str, datetime]]) -> list[dict]:
    return [{"key": key, "value": value, "at": iso(at)} for key, value, at in dated]


def iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None
