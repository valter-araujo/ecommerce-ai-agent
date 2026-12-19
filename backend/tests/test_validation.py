"""Schema validation of orders: the rules as data and how a refusal is read (no Atlas)."""

import re
from datetime import UTC, datetime
from pathlib import Path

from copilot import db
from copilot.proof import bad_orders, valid_order
from copilot.validation import ORDER_STATUSES, VALIDATORS, rule_failures
from scripts.seed import load_seed_documents

TRIGGER = Path(__file__).parents[2] / "atlas" / "triggers" / "advance_order_status.js"
NOW = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)


def test_every_status_the_seed_and_the_trigger_write_is_allowed():
    seeded = {order["status"] for order in load_seed_documents(db.ORDERS)}
    next_status = re.search(r"NEXT_STATUS = \{([^}]*)\}", TRIGGER.read_text()).group(1)
    by_trigger = {status for pair in re.findall(r'(\w+): "(\w+)"', next_status) for status in pair}
    assert seeded | by_trigger <= set(ORDER_STATUSES)


def test_the_failing_filter_is_the_query_the_docs_give():
    validator = VALIDATORS[0]
    assert validator.collection == db.ORDERS
    assert validator.failing_filter() == {"$nor": [{"$jsonSchema": validator.schema}]}


def test_each_bad_order_breaks_the_valid_one_on_purpose():
    valid = valid_order(NOW)
    for _, order in bad_orders(NOW):
        assert order != valid and order["_id"] == valid["_id"]


def test_a_refusal_is_read_as_one_line_per_broken_rule():
    err_info = {  # shape returned by MongoDB 8.3 for the first bad order (measured on a local server)
        "failingDocumentId": "ORD-999999",
        "details": {
            "operatorName": "$jsonSchema",
            "schemaRulesNotSatisfied": [
                {
                    "operatorName": "properties",
                    "propertiesNotSatisfied": [
                        {
                            "propertyName": "status",
                            "details": [
                                {
                                    "operatorName": "enum",
                                    "reason": "value was not found in enum",
                                    "consideredValue": "flying",
                                }
                            ],
                        },
                        {
                            "propertyName": "items",
                            "details": [
                                {
                                    "operatorName": "items",
                                    "reason": "At least one item did not match the sub-schema",
                                    "itemIndex": 0,
                                    "details": [
                                        {
                                            "operatorName": "properties",
                                            "propertiesNotSatisfied": [
                                                {
                                                    "propertyName": "qty",
                                                    "details": [
                                                        {
                                                            "operatorName": "minimum",
                                                            "reason": "comparison failed",
                                                            "consideredValue": 0,
                                                        }
                                                    ],
                                                }
                                            ],
                                        }
                                    ],
                                }
                            ],
                        },
                    ],
                },
                {"operatorName": "required", "missingProperties": ["customerId"]},
            ],
        },
    }

    assert rule_failures(err_info) == [
        "status: enum, value was not found in enum (got 'flying')",
        "items[0].qty: minimum, comparison failed (got 0)",
        "missing: customerId",
    ]


def test_an_empty_err_info_gives_no_lines():
    assert rule_failures({}) == []
