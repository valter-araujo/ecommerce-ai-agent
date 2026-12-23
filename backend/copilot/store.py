"""The store window: product search in three modes, product page and similar products.

Read-only, as retail_ro. One search box, three ways to search the same catalog:
- exact     ($search): words and typos, with language analyzers (English, Portuguese, Spanish)
- smart     ($vectorSearch): meaning, from the embedding of the product description
- combined  ($rankFusion or $scoreFusion): both lists merged by rank, or by their normalized scores
Each result carries its stock in the shopper's region, read from inventory in the same pipeline.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from enum import StrEnum
from functools import lru_cache

from pymongo.collection import Collection

from copilot import db
from copilot.pricing import REGION_CURRENCY, max_base_price, shelf_price

log = logging.getLogger(__name__)

PRODUCTS_TEXT_INDEX = "products_text"
PRODUCTS_VECTOR_INDEX = "products_vector"
CANDIDATES_PER_RESULT = 10  # the ANN search explores 10x the results it keeps
DEFAULT_LIMIT = 24
# A vector search always fills its limit, so «calça» brought the whole catalog in the smart and combined modes.
# Measured on the M10 (18/12, EU, 8 queries): related products score 0.66-0.77, unrelated ones 0.53-0.65
# («casaco para chuva»: 9 coats at 0.667+, then pants at 0.652; «bolsa»: 3 bags at 0.660+, then 0.612).
MEANING_FLOOR = 0.66
# Vague words («presente para minha mãe»: best 0.589) clear no floor: then keep what is near the best one.
NEAR_BEST = 0.03
SIMILAR_LIMIT = 5
LOW_STOCK = 3  # «only 2 left» from this many units down
# Screen locale -> key of products[].locales; English reads the top-level name and description.
TEXT_LOCALE = {"pt-BR": "pt", "es": "es"}


def localized_names(product: dict) -> dict[str, str]:
    """The product's name in each text locale, so a screen can show it in the shopper's language."""
    names = {text_locale: text["name"] for text_locale, text in product.get("locales", {}).items() if text.get("name")}
    return {"en": product["name"], **names}


ANALYZER = {"en": "lucene.english", "pt": "lucene.portuguese", "es": "lucene.spanish"}


class Mode(StrEnum):
    EXACT = "exact"
    SMART = "smart"
    COMBINED = "combined"


class Fusion(StrEnum):
    """How the combined mode merges its two lists («Combinar por: Posição | Nota», approved 19/12)."""

    RANK = "rank"  # $rankFusion: 1/(60 + rank) per list, scores ignored
    SCORE = "score"  # $scoreFusion: each list's score squeezed to 0..1 by a sigmoid, then averaged


# Measured on the M10 (19/12, 8 queries): sigmoid keeps every hit; minMaxScaler gave 0 to a lone meaning hit.
SCORE_NORMALIZATION = "sigmoid"


def product_embedding_input(product: dict) -> str:
    """What the vector of a product means: its name, what it is for, category and material."""
    material = product.get("attributes", {}).get("material", "")
    return f"{product['description']} Category: {product['category']}. Material: {material}."


@dataclass(frozen=True)
class Filters:
    """What the shopper ticked. Empty means «any»."""

    categories: tuple[str, ...] = ()
    colors: tuple[str, ...] = ()
    sizes: tuple[str, ...] = ()
    materials: tuple[str, ...] = ()
    waterproof: bool | None = None
    max_price: float | None = None  # in the shopper's currency
    in_stock: bool = False  # only products with units in the shopper's region


@dataclass(frozen=True)
class StoreQuery:
    tenant_id: str
    region: str
    text: str
    mode: Mode = Mode.COMBINED
    locale: str = "en"
    filters: Filters = field(default_factory=Filters)
    limit: int = DEFAULT_LIMIT
    # The shopper's categories, most bought first (their orders): the window without words opens on them.
    prefer: tuple[str, ...] = ()
    fusion: Fusion = Fusion.RANK

    @property
    def text_locale(self) -> str:
        return TEXT_LOCALE.get(self.locale, "en")


NAME_BOOST = 3  # a word in the product name counts 3x the same word in its description
TYPO_WEIGHT = 0.5  # a typo match («jaket») counts half a spelled match
# Measured locally (23/12): typos on every word brought «grain» for «rain» (a belt in «rain jacket») and
# «Parka» for «para» («presente para minha mãe»). Typos now keep the first letter and never reach the English name.
TYPOS = {"maxEdits": 1, "prefixLength": 1}


def text_paths(text_locale: str) -> tuple[str, str]:
    """The name and description fields in the shopper's language."""
    if text_locale == "en":
        return "name", "description"
    return f"locales.{text_locale}.name", f"locales.{text_locale}.description"


def word_clauses(query: StoreQuery) -> list[dict]:
    """How the words score: name over description, spelled over typo, plus the English name (the brand word)."""
    name, description = text_paths(query.text_locale)

    def words(path, boost: float = 1, **options) -> dict:
        return {"text": {"query": query.text, "path": path, "score": {"boost": {"value": boost}}, **options}}

    clauses = [words(name, NAME_BOOST), words(description), words([name, description], TYPO_WEIGHT, fuzzy=TYPOS)]
    if query.text_locale != "en":
        clauses.append(words("name", NAME_BOOST))
    return clauses


def base_price_ceiling(query: StoreQuery) -> float:
    """The catalog keeps base prices in US dollars; the shopper's ceiling is in their currency."""
    return max_base_price(query.filters.max_price, REGION_CURRENCY[query.region])


def search_filters(query: StoreQuery) -> list[dict]:
    """The ticked filters as $search filter clauses (they narrow, they do not score)."""
    f = query.filters
    clauses = [
        {"equals": {"path": "tenantId", "value": query.tenant_id}},
        {"equals": {"path": "regionAvailability", "value": query.region}},
    ]
    for path, values in [
        ("category", f.categories),
        ("variants.color", f.colors),
        ("variants.size", f.sizes),
        ("attributes.material", f.materials),
    ]:
        if values:
            clauses.append({"in": {"path": path, "value": list(values)}})
    if f.waterproof is not None:
        clauses.append({"equals": {"path": "attributes.waterproof", "value": f.waterproof}})
    if f.max_price is not None:
        clauses.append({"range": {"path": "variants.price", "lte": base_price_ceiling(query)}})
    return clauses


def vector_filter(query: StoreQuery) -> dict:
    """The same filters for $vectorSearch: every field here is a filter field of products_vector."""
    f = query.filters
    conditions: list[dict] = [{"tenantId": query.tenant_id}, {"regionAvailability": query.region}]
    for path, values in [
        ("category", f.categories),
        ("variants.color", f.colors),
        ("variants.size", f.sizes),
        ("attributes.material", f.materials),
    ]:
        if values:
            conditions.append({path: {"$in": list(values)}})
    if f.waterproof is not None:
        conditions.append({"attributes.waterproof": f.waterproof})
    if f.max_price is not None:
        conditions.append({"variants.price": {"$lte": base_price_ceiling(query)}})
    return {"$and": conditions}


def text_stage(query: StoreQuery) -> dict:
    return {
        "$search": {
            "index": PRODUCTS_TEXT_INDEX,
            "compound": {"should": word_clauses(query), "minimumShouldMatch": 1, "filter": search_filters(query)},
        }
    }


def vector_stage(query: StoreQuery, vector: list[float], limit: int) -> dict:
    return {
        "$vectorSearch": {
            "index": PRODUCTS_VECTOR_INDEX,
            "path": "embedding",
            "queryVector": vector,
            "numCandidates": limit * CANDIDATES_PER_RESULT,
            "limit": limit,
            "filter": vector_filter(query),
        }
    }


def meaning_scores(query: StoreQuery, vector: list[float]) -> list[dict]:
    """The vector hits with their score: the input of close_ids."""
    return [
        vector_stage(query, vector, query.limit),
        {"$project": {"_id": 1, "score": {"$meta": "vectorSearchScore"}}},
    ]


def close_ids(hits: list[dict]) -> list[str]:
    """The products close enough in meaning: above the floor, or else near the best hit."""
    if not hits:
        return []
    above = [hit["_id"] for hit in hits if hit["score"] >= MEANING_FLOOR]
    if above:
        return above
    best = max(hit["score"] for hit in hits)
    return [hit["_id"] for hit in hits if hit["score"] >= best - NEAR_BEST]


def search_stages(query: StoreQuery, vector: list[float] | None, close: list[str] | None = None) -> list[dict]:
    """The first stages of the pipeline, by mode, ending with a «score» field.

    The meaning searches take close, the products close enough in meaning (close_ids): $rankFusion cannot filter
    its inputs by score, so both modes keep only those ids.
    """
    if query.mode == Mode.EXACT:
        return [text_stage(query), {"$limit": query.limit}, {"$set": {"score": {"$meta": "searchScore"}}}]
    if vector is None:
        raise ValueError(f"mode {query.mode} needs the query vector")
    meaning = [vector_stage(query, vector, query.limit)]
    if close is not None:
        meaning.append({"$match": {"_id": {"$in": close}}})
    if query.mode == Mode.SMART:
        return [meaning[0], {"$set": {"score": {"$meta": "vectorSearchScore"}}}, *meaning[1:]]
    pipelines = {"words": [text_stage(query), {"$limit": query.limit}], "meaning": meaning}
    return [
        fusion_stage(pipelines, query.fusion),
        {"$limit": query.limit},
        {"$set": {"score": {"$meta": "score"}, "why": {"$meta": "scoreDetails"}}},
    ]


def fusion_stage(pipelines: dict, fusion: Fusion) -> dict:
    """The stage that merges the two searches; scoreDetails feeds «Por que este resultado?»."""
    if fusion == Fusion.SCORE:
        return {
            "$scoreFusion": {
                "input": {"pipelines": pipelines, "normalization": SCORE_NORMALIZATION},
                "combination": {"method": "avg"},
                "scoreDetails": True,  # each product's normalized score in each search
            }
        }
    return {"$rankFusion": {"input": {"pipelines": pipelines}, "scoreDetails": True}}  # each product's rank


def stock_stages(region: str) -> list[dict]:
    """Units available per SKU in the region, joined from inventory (index productId+region)."""
    return [
        {
            "$lookup": {
                "from": db.INVENTORY,
                "localField": "_id",
                "foreignField": "productId",
                "pipeline": [
                    {"$match": {"region": region}},
                    {"$group": {"_id": "$sku", "units": {"$sum": {"$subtract": ["$onHand", "$reserved"]}}}},
                ],
                "as": "stock",
            }
        },
    ]


CARD_FIELDS = {
    "_id": 1,
    "name": 1,
    "locales": 1,
    "category": 1,
    "image": 1,
    "attributes": 1,
    "variants": 1,
    "rating": 1,
    "regionAvailability": 1,
    "score": 1,
    "why": 1,
    "stock": 1,
}


def search_pipeline(query: StoreQuery, vector: list[float] | None, close: list[str] | None = None) -> list[dict]:
    return [*search_stages(query, vector, close), *stock_stages(query.region), {"$project": CARD_FIELDS}]


@dataclass(frozen=True)
class Card:
    """One product as the store shows it, in the shopper's language and currency."""

    id: str
    name: str
    description: str
    category: str
    image: str
    attributes: dict
    colors: list[str]
    sizes: list[str]
    price: float
    currency: str
    rating: dict
    units: int  # in the shopper's region, all variants
    units_by_variant: dict[str, int]  # "color/size" -> units in the region
    score: float | None
    ranks: dict[str, int | None] | None = None  # combined by rank: rank in the words and in the meaning search
    notes: dict[str, float | None] | None = None  # combined by score: normalized score (0..1) in each search

    @property
    def low_stock(self) -> bool:
        return 0 < self.units <= LOW_STOCK

    def view(self) -> dict:
        return {**self.__dict__, "low_stock": self.low_stock}


def unique(values) -> list:
    return list(dict.fromkeys(values))


def card_from(doc: dict, region: str, locale: str) -> Card:
    """A pipeline result -> Card, priced at the region's shelf price: the one the order charges (copilot/pricing.py)."""
    text_locale = TEXT_LOCALE.get(locale)
    localized = doc.get("locales", {}).get(text_locale, {}) if text_locale else {}
    units_by_sku = {row["_id"]: max(row["units"], 0) for row in doc.get("stock", [])}
    variants = doc["variants"]
    return Card(
        id=doc["_id"],
        name=localized.get("name", doc["name"]),
        description=localized.get("description", doc.get("description", "")),
        category=doc["category"],
        image=doc.get("image", ""),
        attributes=doc.get("attributes", {}),
        colors=unique(v["color"] for v in variants),
        sizes=unique(v["size"] for v in variants),
        price=shelf_price(min(v["price"] for v in variants), REGION_CURRENCY[region]),
        currency=REGION_CURRENCY[region],
        rating=doc.get("rating", {"average": None, "count": 0}),
        units=sum(units_by_sku.values()),
        units_by_variant={f"{v['color']}/{v['size']}": units_by_sku.get(v["sku"], 0) for v in variants},
        score=doc.get("score"),
        ranks=fusion_ranks(doc.get("why")),
        notes=fusion_notes(doc.get("why")),
    )


FUSED_SEARCHES = ("words", "meaning")


def fusion_ranks(details: dict | None) -> dict[str, int | None] | None:
    """$rankFusion's scoreDetails -> {"words": 1, "meaning": None}: the 1-based rank in each search, None if absent."""
    if not details or "normalization" in details:
        return None
    ranks = {row.get("inputPipelineName"): row.get("rank") for row in details.get("details", [])}
    return {name: ranks.get(name) if isinstance(ranks.get(name), int) else None for name in FUSED_SEARCHES}


def fusion_notes(details: dict | None) -> dict[str, float | None] | None:
    """$scoreFusion's scoreDetails -> {"words": 0.94, "meaning": None}: the normalized score in each search.

    A search that did not return the product still has a row, with value 0 and no "details" of its own.
    """
    if not details or "normalization" not in details:
        return None
    found = {row.get("inputPipelineName"): row.get("value") for row in details.get("details", []) if "details" in row}
    return {name: float(found[name]) if name in found else None for name in FUSED_SEARCHES}


def fusion_counts(cards: list[Card]) -> dict[str, int] | None:
    """How many shown products each search found, and how many both did: the strip's «5 in both»."""
    found_by = [card.ranks or card.notes for card in cards if card.ranks or card.notes]
    if not found_by:
        return None
    found = {name: sum(1 for each in found_by if each[name] is not None) for name in FUSED_SEARCHES}
    return {**found, "both": sum(1 for each in found_by if all(each[name] is not None for name in FUSED_SEARCHES))}


def facet_counts(cards: list[Card]) -> dict[str, dict[str, int]]:
    """How many results each filter value would keep, over the current results."""
    counts: dict[str, dict[str, int]] = {"category": {}, "color": {}, "size": {}, "material": {}}

    def bump(group: str, value) -> None:
        if value is not None and value != "":
            counts[group][str(value)] = counts[group].get(str(value), 0) + 1

    for card in cards:
        bump("category", card.category)
        bump("material", card.attributes.get("material"))
        for color in card.colors:
            bump("color", color)
        for size in card.sizes:
            bump("size", size)
    return counts


def shown_cards(docs, query: StoreQuery) -> list[Card]:
    """Pipeline results -> the cards the shopper sees: at most their price ceiling, in stock when ticked."""
    cards = [card_from(doc, query.region, query.locale) for doc in docs]
    if query.filters.max_price is not None:
        cards = [card for card in cards if card.price <= query.filters.max_price]
    if query.filters.in_stock:
        cards = [card for card in cards if in_stock_for(card, query.filters)]
    return cards


def in_stock_for(card: Card, filters: Filters) -> bool:
    """With «in stock in my region» on, a card stays if a variant matching the ticked colors and sizes has units."""
    for key, units in card.units_by_variant.items():
        color, size = key.split("/", 1)
        wanted_color = not filters.colors or color in filters.colors
        wanted_size = not filters.sizes or size in filters.sizes
        if units > 0 and wanted_color and wanted_size:
            return True
    return False


@dataclass
class SearchAnswer:
    cards: list[Card]
    facets: dict[str, dict[str, int]]
    pipeline: list[dict]  # shown on the Atlas I/O strip, with the query vector cut short
    mode: Mode | None = None  # the mode that answered (exact when the meaning search was unavailable)
    fusion: dict[str, int] | None = None  # combined mode: products found by each search and by both


def preference_stages(prefer: tuple[str, ...]) -> list[dict]:
    """Ranks the shopper's categories first (0, 1, ...) and the rest after them."""
    if not prefer:
        return []
    order = list(prefer)
    rank = {"$cond": [{"$in": ["$category", order]}, {"$indexOfArray": [order, "$category"]}, len(order)]}
    return [{"$set": {"preferred": rank}}]


def categories_pipeline(tenant_id: str, customer_id: str) -> list[dict]:
    return [
        {"$match": {"tenantId": tenant_id, "customerId": customer_id, "status": {"$ne": "cancelled"}}},
        {"$unwind": "$items"},
        {"$group": {"_id": "$items.category", "units": {"$sum": "$items.qty"}}},
        {"$match": {"_id": {"$nin": [None, ""]}}},
        {"$sort": {"units": -1, "_id": 1}},
    ]


def short_pipeline(pipeline: list[dict]) -> list[dict]:
    """The pipeline as the screen shows it: the 1536 numbers of a vector become «[1536 floats]»."""

    def cut(value):
        if isinstance(value, dict):
            return {k: (f"[{len(v)} floats]" if k == "queryVector" else cut(v)) for k, v in value.items()}
        if isinstance(value, list):
            return [cut(v) for v in value]
        return value

    return cut(pipeline)


def search_products(products: Collection, query: StoreQuery, vector: list[float] | None) -> SearchAnswer:
    close = close_ids(list(products.aggregate(meaning_scores(query, vector)))) if vector is not None else None
    pipeline = search_pipeline(query, vector, close)
    cards = shown_cards(products.aggregate(pipeline), query)
    return SearchAnswer(
        cards=cards,
        facets=facet_counts(cards),
        pipeline=short_pipeline(pipeline),
        mode=query.mode,
        fusion=fusion_counts(cards),
    )


@dataclass
class ProductPage:
    card: Card
    stock_by_region: dict[str, int]  # region -> units, every region the product is sold in


def product_page(products: Collection, inventory: Collection, product_id: str, region: str, locale: str):
    """One product with its stock in the shopper's region, plus the other regions («Outras regiões»)."""
    doc = products.find_one({"_id": product_id}, {"embedding": 0})
    if doc is None:
        return None
    rows = inventory.aggregate(
        [
            {"$match": {"productId": product_id}},
            {"$group": {"_id": "$region", "units": {"$sum": {"$subtract": ["$onHand", "$reserved"]}}}},
        ]
    )
    by_region = {row["_id"]: max(row["units"], 0) for row in rows}
    stock = list(inventory.aggregate([{"$match": {"productId": product_id, "region": region}}, *group_by_sku()]))
    card = card_from({**doc, "stock": stock}, region, locale)
    return ProductPage(card=card, stock_by_region=by_region)


def group_by_sku() -> list[dict]:
    return [{"$group": {"_id": "$sku", "units": {"$sum": {"$subtract": ["$onHand", "$reserved"]}}}}]


def similar_pipeline(product: dict, region: str, size: str | None, limit: int = SIMILAR_LIMIT) -> list[dict]:
    """Products near this one in meaning, sold in the region, never itself; optionally in the shopper's size."""
    conditions: list[dict] = [
        {"tenantId": product["tenantId"]},
        {"regionAvailability": region},
        {"_id": {"$ne": product["_id"]}},
    ]
    if size:
        conditions.append({"variants.size": size})
    return [
        {
            "$vectorSearch": {
                "index": PRODUCTS_VECTOR_INDEX,
                "path": "embedding",
                "queryVector": product["embedding"],
                "numCandidates": limit * 2 * CANDIDATES_PER_RESULT,
                "limit": limit * 2,  # room for the ones without stock, dropped below
                "filter": {"$and": conditions},
            }
        },
        {"$set": {"score": {"$meta": "vectorSearchScore"}}},
        *stock_stages(region),
        {"$project": CARD_FIELDS},
    ]


def similar_products(products: Collection, product_id: str, region: str, locale: str, size: str | None = None):
    """Similar products with units in the region (in the size, when given)."""
    product = products.find_one({"_id": product_id}, {"embedding": 1, "tenantId": 1})
    if product is None or "embedding" not in product:
        return []
    cards = [card_from(doc, region, locale) for doc in products.aggregate(similar_pipeline(product, region, size))]
    wanted = Filters(sizes=(size,) if size else ())
    return [card for card in cards if in_stock_for(card, wanted)][:SIMILAR_LIMIT]


class StoreWindow:
    """The store's reads, against the database of the retail_ro user, plus the query embedder."""

    def __init__(self, database, embed_query: Callable[[str], list[float]] | None):
        self.products = database[db.PRODUCTS]
        self.inventory = database[db.INVENTORY]
        self.embed = lru_cache(maxsize=256)(lambda text: tuple(embed_query(text))) if embed_query else None

    def close(self) -> None:
        self.products.database.client.close()

    def search(self, query: StoreQuery) -> SearchAnswer:
        if not query.text:  # an empty box lists the catalog: the words search needs words
            return self.browse(query)
        if query.mode == Mode.EXACT:
            return search_products(self.products, query, None)
        vector = self.query_vector(query.text)
        if vector is None:  # meaning search unavailable on stage: answer with words, and say so
            return search_products(self.products, replace(query, mode=Mode.EXACT), None)
        return search_products(self.products, query, vector)

    def query_vector(self, text: str) -> list[float] | None:
        if self.embed is None:
            return None
        try:
            return list(self.embed(text))
        except Exception as error:  # provider down or slow: the words search still answers
            log.warning("store: query embedding failed (%s); words only", type(error).__name__)
            return None

    def browse(self, query: StoreQuery) -> SearchAnswer:
        """No words: the catalog of the region with the filters, best rated first."""
        match = {**vector_filter(query)}
        pipeline = [
            {"$match": match},
            *preference_stages(query.prefer),
            {"$sort": {**({"preferred": 1} if query.prefer else {}), "rating.count": -1, "_id": 1}},
            {"$limit": query.limit},
            *stock_stages(query.region),
            {"$project": CARD_FIELDS},
        ]
        cards = shown_cards(self.products.aggregate(pipeline), query)
        return SearchAnswer(cards=cards, facets=facet_counts(cards), pipeline=pipeline, mode=None)

    def bought_categories(self, tenant_id: str, customer_id: str) -> list[str]:
        """The categories of the shopper's orders, most units first: what the window opens on."""
        pipeline = categories_pipeline(tenant_id, customer_id)
        return [row["_id"] for row in self.products.database[db.ORDERS].aggregate(pipeline)]

    @property
    def database(self):
        """The retail database as retail_ro: other read-only screens («My orders») query it too."""
        return self.products.database

    def page(self, product_id: str, region: str, locale: str) -> ProductPage | None:
        return product_page(self.products, self.inventory, product_id, region, locale)

    def similar(self, product_id: str, region: str, locale: str, size: str | None) -> list[Card]:
        return similar_products(self.products, product_id, region, locale, size)
