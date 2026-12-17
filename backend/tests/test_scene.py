"""The Europe x Latin America scene, without Atlas: canned turns from a stub agent."""

from copilot import db
from copilot.routes import Route
from scripts.scene import ANA, JAVIER, QUALITY_PREFIX, chunk_regions, run_scene

REGIONS = {"returns-eu#a": "EU", "returns-latam#a": "LATAM", "returns-global#a": "GLOBAL"}
OWN_REGION_CHUNK = {JAVIER.id: "returns-eu#a", ANA.id: "returns-latam#a"}
ORDERS = {JAVIER.own_order: JAVIER.id, ANA.own_order: ANA.id}


class StubAgent:
    """Answers like the graph would: region filter from the customer, orders only if they are theirs."""

    def __init__(self, leak: bool = False):
        self.leak = leak  # True: Javier also gets the Latin American rule

    def ask(self, customer_id: str, session_id: str, text: str) -> dict:
        if "ORD-" in text:
            order = text.split()[-1].rstrip("?")
            found = [order] if ORDERS[order] == customer_id else []
            return {"route": Route.ORDERS, "reply": "", "trace": [read(db.ORDERS, {"found": found})]}
        region = "EU" if customer_id == JAVIER.id else "LATAM"
        hits = [OWN_REGION_CHUNK[customer_id], "returns-global#a"]
        if self.leak and customer_id == JAVIER.id:
            hits.append("returns-latam#a")
        detail = {
            "filter": {"region": [region, "GLOBAL"]},
            "hits": [{"id": hit, "kept": True} for hit in hits],
        }
        return {"route": Route.RETRIEVE, "reply": "Yes [1]", "trace": [read(db.KNOWLEDGE, detail)]}


def read(collection: str, detail: dict) -> dict:
    return {"collection": collection, "detail": detail}


def failed(results) -> list[str]:
    return [name for name, ok, _ in results if not ok]


def test_scene_passes_when_each_customer_sees_only_their_region():
    results = run_scene(StubAgent(), REGIONS)
    assert failed(results) == []
    assert any(name.startswith(QUALITY_PREFIX) for name, _, _ in results)
    assert "Ana cannot read Javier's order" in [name for name, _, _ in results]


def test_scene_fails_when_another_regions_rule_leaks():
    assert failed(run_scene(StubAgent(leak=True), REGIONS)) == ["Javier sees no other region's rules"]


def test_every_chunk_language_has_a_region():
    regions = chunk_regions("myonlineretail")
    assert regions["returns-latam#seven-day-right-of-regret-in-brazil"] == "LATAM"
    assert regions["pt-BR/returns-eu#extended-window-for-outerwear-in-the-eu"] == "EU"
