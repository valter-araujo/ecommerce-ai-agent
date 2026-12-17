"""Execution plans (explain) of the agent's own reads, as a short summary.

The DBA question "does this query use an index?" gets the same answer the
Explain Plan tab of Atlas Data Explorer gives: the winning stage, the index,
and how many keys and documents the server examined for what it returned.
Read-only: explain runs the query planner, it never writes.
"""

from dataclasses import dataclass

from pymongo.collection import Collection

# Stages that read through an index. EXPRESS_* and IDHACK are the fast paths for _id lookups.
INDEX_STAGES = {"IXSCAN", "EXPRESS_IXSCAN", "IDHACK", "EXPRESS_IDHACK", "COUNT_SCAN", "DISTINCT_SCAN"}
COLLECTION_SCAN = "COLLSCAN"
NATURAL_ORDER = {"$natural": 1}  # hint that forces a collection scan, for the contrast


@dataclass(frozen=True)
class FindQuery:
    """One find, described the way the agent sends it."""

    collection: Collection
    filter: dict
    projection: dict | None = None
    sort: dict | None = None
    limit: int = 0
    hint: dict | str | None = None

    def explain_command(self) -> dict:
        command = {"find": self.collection.name, "filter": self.filter}
        optional = {"projection": self.projection, "sort": self.sort, "limit": self.limit, "hint": self.hint}
        command.update({key: value for key, value in optional.items() if value})
        return command


@dataclass(frozen=True)
class PlanSummary:
    stage: str  # the access stage of the winning plan: IXSCAN, COLLSCAN, ...
    index: str | None  # index name, when the stage reads one
    keys_examined: int
    docs_examined: int
    returned: int
    millis: int

    @property
    def uses_index(self) -> bool:
        return self.stage in INDEX_STAGES

    def describe(self) -> str:
        where = f"{self.stage} {self.index}" if self.index else self.stage
        return (
            f"{where} · keys examined {self.keys_examined} · docs examined {self.docs_examined}"
            f" · returned {self.returned} · {self.millis} ms"
        )


def explain_find(query: FindQuery) -> PlanSummary:
    output = query.collection.database.command("explain", query.explain_command(), verbosity="executionStats")
    return summarize(output)


def summarize(explain_output: dict) -> PlanSummary:
    """Reduce an explain document (classic or slot-based engine) to what the audience needs to see."""
    access = access_stage(winning_plan(explain_output["queryPlanner"]))
    stats = explain_output["executionStats"]
    return PlanSummary(
        stage=access.get("stage", "?"),
        index=access.get("indexName"),
        keys_examined=stats.get("totalKeysExamined", 0),
        docs_examined=stats.get("totalDocsExamined", 0),
        returned=stats.get("nReturned", 0),
        millis=stats.get("executionTimeMillis", 0),
    )


def winning_plan(query_planner: dict) -> dict:
    """The slot-based engine nests the plan under queryPlan; the classic engine does not."""
    plan = query_planner["winningPlan"]
    return plan.get("queryPlan", plan)


def access_stage(plan: dict) -> dict:
    """The leaf stage that reads data: an index scan, an _id lookup or a collection scan."""
    if plan.get("stage") in INDEX_STAGES | {COLLECTION_SCAN}:
        return plan
    children = [plan["inputStage"]] if "inputStage" in plan else plan.get("inputStages", [])
    for child in children:
        found = access_stage(child)
        if found:
            return found
    return {}
