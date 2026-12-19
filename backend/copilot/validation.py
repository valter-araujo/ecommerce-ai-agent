"""Schema validation of the demo, as data: the rules MongoDB itself enforces on writes.

The answer to "MongoDB has no schema": orders carries a $jsonSchema validator, so an order
without a customer, with an unknown status or without items is refused by the database, not
by the API. scripts/apply_validation.py applies it (seed_admin); scripts/validation_check.py
counts the documents that would fail (retail_ro, read-only); scripts/validation_demo.py shows
the refusal (checkout_app, nothing is written).

Level "moderate": inserts and updates of valid orders are checked; an order that was already
invalid can still be updated (none is today: validation_check proves it). Fields not listed are
allowed, so the schema stays flexible where it should.
"""

from dataclasses import dataclass

from pymongo.database import Database

from copilot import db
from copilot.pricing import REGION_CURRENCY

# Every status an order can have: seed (scripts/generate_data.py) and the order-status
# Trigger (atlas/triggers/advance_order_status.js) write only these.
ORDER_STATUSES = ["placed", "processing", "shipped", "delivered", "cancelled", "return_requested"]

LEVEL = "moderate"
ACTION_ERROR = "error"
ACTION_WARN = "warn"  # writes go through; MongoDB only logs the violation

ORDER_ITEM = {
    "bsonType": "object",
    "required": ["productId", "sku", "qty", "unitPrice"],
    "properties": {
        "productId": {"bsonType": "string"},
        "sku": {"bsonType": "string"},
        "qty": {"bsonType": "int", "minimum": 1, "description": "whole units, at least 1"},
        "unitPrice": {"bsonType": ["double", "int", "decimal"], "minimum": 0},
    },
}

ORDER_SCHEMA = {
    "bsonType": "object",
    "title": "orders: what every order must have",
    "required": ["tenantId", "customerId", "region", "status", "placedAt", "items", "totals", "statusHistory"],
    "properties": {
        "_id": {"bsonType": "string", "pattern": "^ORD-[0-9]+$"},
        "tenantId": {"bsonType": "string"},
        "customerId": {"bsonType": "string", "pattern": "^CUS-[0-9]+$"},
        "region": {"enum": list(REGION_CURRENCY)},
        "status": {"enum": ORDER_STATUSES, "description": f"one of {', '.join(ORDER_STATUSES)}"},
        "placedAt": {"bsonType": "date"},
        "items": {"bsonType": "array", "minItems": 1, "items": ORDER_ITEM},
        "totals": {
            "bsonType": "object",
            "required": ["total", "currency"],
            "properties": {
                "total": {"bsonType": ["double", "int", "decimal"], "minimum": 0},
                "currency": {"enum": sorted(set(REGION_CURRENCY.values()))},
            },
        },
        "statusHistory": {
            "bsonType": "array",
            "minItems": 1,
            "items": {
                "bsonType": "object",
                "required": ["status", "at"],
                "properties": {"status": {"enum": ORDER_STATUSES}, "at": {"bsonType": "date"}},
            },
        },
    },
}


@dataclass(frozen=True)
class Validator:
    collection: str
    schema: dict
    purpose: str

    def filter(self) -> dict:
        return {"$jsonSchema": self.schema}

    def failing_filter(self) -> dict:
        """The documents that do not match: the query the docs give, {$nor: [schema]}."""
        return {"$nor": [self.filter()]}


VALIDATORS = [Validator(db.ORDERS, ORDER_SCHEMA, "an order has a customer, items, totals and a known status")]


def apply_validators(database: Database, action: str = ACTION_ERROR) -> list[str]:
    """collMod each collection with its validator; idempotent. Returns one line per collection."""
    existing = set(database.list_collection_names())
    lines = []
    for validator in VALIDATORS:
        if validator.collection not in existing:
            database.create_collection(validator.collection)
        database.command(
            "collMod",
            validator.collection,
            validator=validator.filter(),
            validationLevel=LEVEL,
            validationAction=action,
        )
        lines.append(f"validator  {validator.collection:<12} level={LEVEL} action={action}  {validator.purpose}")
    return lines


def current_rules(database: Database, collection: str) -> dict:
    """The validator, level and action the server holds for a collection; empty when it has none."""
    info = next(database.list_collections(filter={"name": collection}), None)
    return (info or {}).get("options", {})


def count_failing(database: Database) -> dict[str, int]:
    """How many documents of each validated collection do not match its schema (read-only)."""
    return {v.collection: database[v.collection].count_documents(v.failing_filter()) for v in VALIDATORS}


def rule_failures(err_info: dict) -> list[str]:
    """The rules a refused document broke, one line each, from the server's errInfo.

    For example "status: enum, value was not found in enum (got 'flying')" or "missing: customerId".
    The docs say the shape of errInfo may change: this is for people to read, never for code to branch on.
    """
    return list(_broken_rules(err_info.get("details", {}), []))


NESTED = ("schemaRulesNotSatisfied", "propertiesNotSatisfied", "details")


def _broken_rules(node, path: list[str]):
    if isinstance(node, list):
        for child in node:
            yield from _broken_rules(child, path)
        return
    if not isinstance(node, dict):
        return
    here = path + [node["propertyName"]] if "propertyName" in node else path
    here = here + [f"[{node['itemIndex']}]"] if "itemIndex" in node else here
    if "missingProperties" in node:
        yield f"{_dotted(here)}missing: {', '.join(node['missingProperties'])}"
    elif "reason" in node and not any(key in node for key in NESTED):
        got = f" (got {node['consideredValue']!r})" if "consideredValue" in node else ""
        yield f"{_dotted(here)}{node.get('operatorName', '?')}, {node['reason']}{got}"
    for key in NESTED:
        yield from _broken_rules(node.get(key), here)


def _dotted(path: list[str]) -> str:
    return ".".join(path).replace(".[", "[") + ": " if path else ""
