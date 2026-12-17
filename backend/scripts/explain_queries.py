"""Execution plans of the order tool's reads on Atlas (DIF-05). Read-only.

Connects as retail_ro, the same user the agent uses, takes one customer and
explains each read the order tool makes, plus the same order query forced to a
collection scan for contrast. Prints the filter of each one so it can be pasted
into the Explain Plan tab of Atlas Data Explorer. Exit code 1 if a read the
agent makes does not use an index.
Run: python -m scripts.explain_queries
"""

import json
import sys
from dataclasses import dataclass

from pymongo.database import Database

from copilot import db
from copilot.config import get_settings
from copilot.explain import NATURAL_ORDER, FindQuery, PlanSummary, explain_find
from copilot.tools.orders_lookup import (
    MAX_ORDERS,
    NEWEST_FIRST,
    PROJECTION,
    SHIPMENT_PROJECTION,
    orders_filter,
    shipments_filter,
)


@dataclass(frozen=True)
class ExplainedRead:
    label: str
    query: FindQuery
    made_by_agent: bool  # False for the forced collection scan shown only for contrast


def order_tool_reads(database: Database, customer: dict) -> list[ExplainedRead]:
    """The reads of the order tool for this customer, built by the tool's own filter functions."""
    orders = database[db.ORDERS]
    latest = FindQuery(orders, orders_filter(customer, ""), PROJECTION, NEWEST_FIRST, MAX_ORDERS)
    reads = [
        ExplainedRead("orders: customer's latest", latest, made_by_agent=True),
        ExplainedRead(
            "orders: same, index forbidden",
            FindQuery(orders, latest.filter, PROJECTION, NEWEST_FIRST, MAX_ORDERS, hint=NATURAL_ORDER),
            made_by_agent=False,
        ),
    ]
    order_ids = [order["_id"] for order in orders.find(latest.filter, {"_id": 1}).limit(MAX_ORDERS)]
    if order_ids:
        named = FindQuery(orders, orders_filter(customer, order_ids[0]), PROJECTION, NEWEST_FIRST, MAX_ORDERS)
        reads.append(ExplainedRead("orders: one order named in the text", named, made_by_agent=True))
        shipments = FindQuery(database[db.SHIPMENTS], shipments_filter(order_ids), SHIPMENT_PROJECTION)
        reads.append(ExplainedRead("shipments: of those orders", shipments, made_by_agent=True))
    return reads


def explain_all(reads: list[ExplainedRead]) -> list[tuple[ExplainedRead, PlanSummary]]:
    return [(read, explain_find(read.query)) for read in reads]


def agent_reads_without_index(plans: list[tuple[ExplainedRead, PlanSummary]]) -> list[str]:
    return [read.label for read, plan in plans if read.made_by_agent and not plan.uses_index]


def demo_customer(database: Database, tenant_id: str) -> dict:
    customer = database[db.CUSTOMERS].find_one({"tenantId": tenant_id}, {"_id": 1, "tenantId": 1}, sort=[("_id", 1)])
    if customer is None:
        raise RuntimeError(f"no customer of tenant {tenant_id}; run make seed")
    return customer


def shell_form(query: FindQuery) -> str:
    """The find as typed in mongosh; filter and sort also go in the Explain Plan tab of Data Explorer."""
    text = f"db.{query.collection.name}.find({json.dumps(query.filter)})"
    if query.sort:
        text += f".sort({json.dumps(query.sort)})"
    if query.limit:
        text += f".limit({query.limit})"
    if query.hint:
        text += f".hint({json.dumps(query.hint)})"
    return text


def print_plan(read: ExplainedRead, plan: PlanSummary) -> None:
    if plan.uses_index:
        verdict = "index"
    else:
        verdict = "NO INDEX" if read.made_by_agent else "no index, for contrast"
    print(f"\n{read.label}  [{verdict}]")
    print(f"  {shell_form(read.query)}")
    print(f"  {plan.describe()}")


def main() -> int:
    settings = get_settings()
    with db.connect(settings, settings.retail_user) as client:
        database = client[settings.mongodb_db]
        customer = demo_customer(database, settings.tenant_id)
        print(f"customer {customer['_id']} · user {settings.retail_user.username} (read-only)")
        plans = explain_all(order_tool_reads(database, customer))
    for read, plan in plans:
        print_plan(read, plan)
    missing = agent_reads_without_index(plans)
    print(
        "\n" + ("agent reads without an index: " + ", ".join(missing) if missing else "every agent read uses an index")
    )
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
