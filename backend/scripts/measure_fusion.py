"""Combined search by position ($rankFusion) and by score ($scoreFusion), side by side. Read-only.

Connects as retail_ro, like the store, embeds each query once and runs the same two input searches
(words and meaning) merged three ways: by rank, by score with sigmoid and by score with minMaxScaler.
Prints the top results of each, how many positions change, and the median time of each stage,
so the store's toggle can be chosen from numbers measured on the cluster.
Run: python -m scripts.measure_fusion
"""

import statistics
import time

from copilot import db
from copilot.api import build_providers
from copilot.config import get_settings
from copilot.store import (
    StoreQuery,
    close_ids,
    meaning_scores,
    text_stage,
    vector_stage,
)

SHOWN = 8
RUNS = 5
QUERIES = [
    ("pt-BR", "casaco para chuva"),
    ("pt-BR", "jaqueta"),
    ("pt-BR", "presente para minha mãe"),
    ("pt-BR", "bota de couro"),
    ("en", "warm jacket for hiking"),
    ("en", "leather boots"),
    ("es", "chaqueta impermeable"),
    ("es", "bolso"),
]
SCORE_NORMALIZATIONS = ("sigmoid", "minMaxScaler")


def input_pipelines(query: StoreQuery, vector: list[float], close: list[str]) -> dict:
    """The two searches the store fuses, exactly as store.search_stages builds them."""
    meaning = [vector_stage(query, vector, query.limit), {"$match": {"_id": {"$in": close}}}]
    return {"words": [text_stage(query), {"$limit": query.limit}], "meaning": meaning}


def by_rank(pipelines: dict) -> dict:
    return {"$rankFusion": {"input": {"pipelines": pipelines}, "scoreDetails": True}}


def by_score(pipelines: dict, normalization: str) -> dict:
    return {
        "$scoreFusion": {
            "input": {"pipelines": pipelines, "normalization": normalization},
            "combination": {"method": "avg"},
            "scoreDetails": True,
        }
    }


def run(products, stage: dict) -> tuple[list[dict], float]:
    """The top products of one fused search and its median time in ms over RUNS runs."""
    pipeline = [
        stage,
        {"$limit": SHOWN},
        {"$project": {"name": 1, "score": {"$meta": "score"}, "why": {"$meta": "scoreDetails"}}},
    ]
    times, docs = [], []
    for _ in range(RUNS):
        started = time.perf_counter()
        docs = list(products.aggregate(pipeline))
        times.append((time.perf_counter() - started) * 1000)
    return docs, statistics.median(times)


def inputs_of(doc: dict) -> str:
    """Which search found the product, with its rank or normalized score: «w1 m3», «w0.91 m-»."""
    parts = []
    for row in sorted(doc.get("why", {}).get("details", []), key=lambda row: row.get("inputPipelineName", "")):
        name = row.get("inputPipelineName", "?")[0]
        value = row.get("rank", row.get("value"))
        parts.append(f"{name}{value:.2f}" if isinstance(value, float) else f"{name}{value}")
    return " ".join(parts)


def main() -> None:
    settings = get_settings()
    client = db.connect(settings, settings.retail_user)
    products = client[settings.mongodb_db][db.PRODUCTS]
    _, embed_query = build_providers(settings)
    region = products.find_one({"tenantId": settings.tenant_id}, {"regionAvailability": 1})["regionAvailability"][0]
    for locale, text in QUERIES:
        query = StoreQuery(tenant_id=settings.tenant_id, region=region, text=text, locale=locale)
        vector = embed_query(text)
        close = close_ids(list(products.aggregate(meaning_scores(query, vector))))
        pipelines = input_pipelines(query, vector, close)
        ranked, rank_ms = run(products, by_rank(pipelines))
        print(f"\n«{text}» ({locale}, {region}): meaning keeps {len(close)}")
        print(f"  rank   {rank_ms:6.1f} ms: " + " | ".join(f"{d['name']} [{inputs_of(d)}]" for d in ranked))
        for normalization in SCORE_NORMALIZATIONS:
            scored, score_ms = run(products, by_score(pipelines, normalization))
            moved = sum(1 for a, b in zip(ranked, scored, strict=False) if a["_id"] != b["_id"])
            print(
                f"  {normalization[:6]} {score_ms:6.1f} ms, {moved}/{SHOWN} positions differ: "
                + " | ".join(f"{d['name']} [{inputs_of(d)}]" for d in scored)
            )
    client.close()


if __name__ == "__main__":
    main()
