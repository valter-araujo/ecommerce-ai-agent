"""The store window: catalog polish, the three search pipelines, cards, stock and the API contract."""

import json
from dataclasses import replace

from fastapi.testclient import TestClient

from copilot import api
from copilot.config import DATA_DIR
from copilot.store import (
    MEANING_FLOOR,
    NAME_BOOST,
    PRODUCTS_TEXT_INDEX,
    PRODUCTS_VECTOR_INDEX,
    TYPO_WEIGHT,
    Card,
    Filters,
    Fusion,
    Mode,
    StoreQuery,
    StoreWindow,
    card_from,
    close_ids,
    facet_counts,
    fusion_counts,
    fusion_notes,
    fusion_ranks,
    in_stock_for,
    preference_stages,
    search_pipeline,
    short_pipeline,
    similar_pipeline,
)
from tests.test_api import CUSTOMER_CODE, settings_with_codes, start, unreachable_atlas

PRODUCTS = json.loads((DATA_DIR / "seed" / "products.json").read_text())
VECTOR = [0.1] * 4


def query(mode: Mode, **filters) -> StoreQuery:
    return StoreQuery("myonlineretail", "LATAM", "casaco para chuva", mode, "pt-BR", Filters(**filters))


# Pipelines ---------------------------------------------------------------------------------------


def test_exact_search_uses_the_portuguese_fields_and_never_needs_a_vector():
    first = search_pipeline(query(Mode.EXACT), None)[0]["$search"]
    assert first["index"] == PRODUCTS_TEXT_INDEX
    paths = [clause["text"]["path"] for clause in first["compound"]["should"]]
    assert paths == ["locales.pt.name", "locales.pt.description", ["locales.pt.name", "locales.pt.description"], "name"]
    assert first["compound"]["minimumShouldMatch"] == 1


def test_exact_search_weighs_the_name_over_the_description_and_typos_least():
    clauses = search_pipeline(query(Mode.EXACT), None)[0]["$search"]["compound"]["should"]
    boosts = [clause["text"]["score"]["boost"]["value"] for clause in clauses]
    assert boosts == [NAME_BOOST, 1, TYPO_WEIGHT, NAME_BOOST]


def test_typos_keep_the_first_letter_and_never_reach_the_english_name():
    clauses = search_pipeline(query(Mode.EXACT), None)[0]["$search"]["compound"]["should"]
    fuzzy = [clause["text"] for clause in clauses if "fuzzy" in clause["text"]]
    assert len(fuzzy) == 1
    assert fuzzy[0]["fuzzy"] == {"maxEdits": 1, "prefixLength": 1}
    assert "name" not in fuzzy[0]["path"]


def test_every_mode_keeps_to_the_region_and_the_ticked_filters():
    q = query(Mode.COMBINED, colors=("navy",), waterproof=True)
    fused = search_pipeline(q, VECTOR)[0]["$rankFusion"]["input"]["pipelines"]
    words = fused["words"][0]["$search"]["compound"]["filter"]
    meaning = fused["meaning"][0]["$vectorSearch"]
    assert {"equals": {"path": "regionAvailability", "value": "LATAM"}} in words
    assert {"in": {"path": "variants.color", "value": ["navy"]}} in words
    assert meaning["index"] == PRODUCTS_VECTOR_INDEX
    assert {"variants.color": {"$in": ["navy"]}} in meaning["filter"]["$and"]
    assert {"attributes.waterproof": True} in meaning["filter"]["$and"]


def test_smart_search_reads_the_vector_score_and_joins_the_regional_stock():
    pipeline = search_pipeline(query(Mode.SMART), VECTOR)
    assert pipeline[1] == {"$set": {"score": {"$meta": "vectorSearchScore"}}}
    lookup = next(stage["$lookup"] for stage in pipeline if "$lookup" in stage)
    assert lookup["from"] == "inventory" and lookup["pipeline"][0] == {"$match": {"region": "LATAM"}}


def test_close_ids_keep_what_clears_the_floor():
    hits = [{"_id": "coat", "score": MEANING_FLOOR + 0.1}, {"_id": "pants", "score": MEANING_FLOOR - 0.01}]
    assert close_ids(hits) == ["coat"]


def test_close_ids_keep_what_is_near_the_best_when_nothing_clears_the_floor():
    hits = [{"_id": "bag", "score": 0.589}, {"_id": "scarf", "score": 0.567}, {"_id": "boot", "score": 0.55}]
    assert close_ids(hits) == ["bag", "scarf"]
    assert close_ids([]) == []


def test_smart_search_keeps_only_the_close_products():
    pipeline = search_pipeline(query(Mode.SMART), VECTOR, ["PRD-0004"])
    assert pipeline[2] == {"$match": {"_id": {"$in": ["PRD-0004"]}}}


def test_combined_search_keeps_only_the_close_products_in_its_meaning_input():
    fused = search_pipeline(query(Mode.COMBINED), VECTOR, ["PRD-0004"])[0]["$rankFusion"]["input"]["pipelines"]
    assert fused["meaning"][-1] == {"$match": {"_id": {"$in": ["PRD-0004"]}}}
    assert "$match" not in fused["words"][-1]  # the words search keeps its own hits


def test_the_screen_sees_the_pipeline_without_the_1536_numbers():
    shown = short_pipeline(search_pipeline(query(Mode.SMART), [0.0] * 1536))
    assert shown[0]["$vectorSearch"]["queryVector"] == "[1536 floats]"


def test_similar_products_never_return_the_product_itself():
    product = {"_id": "PRD-0001", "tenantId": "myonlineretail", "embedding": VECTOR}
    conditions = similar_pipeline(product, "LATAM", "M")[0]["$vectorSearch"]["filter"]["$and"]
    assert {"_id": {"$ne": "PRD-0001"}} in conditions and {"variants.size": "M"} in conditions


# Cards -------------------------------------------------------------------------------------------


def doc_with_stock(units: dict[str, int]) -> dict:
    product = PRODUCTS[0]
    return {**product, "stock": [{"_id": sku, "units": n} for sku, n in units.items()], "score": 0.9}


def test_a_card_speaks_the_shopper_language_and_currency():
    card = card_from(doc_with_stock({}), "LATAM", "pt-BR")
    assert card.name == PRODUCTS[0]["locales"]["pt"]["name"] and card.currency == "BRL"
    assert card_from(doc_with_stock({}), "EU", "en").name == "Alder Wool Coat"


def test_stock_counts_only_units_left_and_flags_the_last_ones():
    sku = PRODUCTS[0]["variants"][0]["sku"]
    card = card_from(doc_with_stock({sku: 2}), "LATAM", "en")
    assert card.units == 2 and card.low_stock
    assert card_from(doc_with_stock({sku: -1}), "LATAM", "en").units == 0


def test_in_stock_filter_looks_at_the_ticked_size():
    variant = PRODUCTS[0]["variants"][0]
    card = card_from(doc_with_stock({variant["sku"]: 3}), "LATAM", "en")
    assert in_stock_for(card, Filters(sizes=(variant["size"],)))
    other = next(v["size"] for v in PRODUCTS[0]["variants"] if v["size"] != variant["size"])
    assert not in_stock_for(card, Filters(sizes=(other,)))


def test_facets_count_the_results_per_value():
    cards = [card_from(doc_with_stock({}), "LATAM", "en"), card_from({**PRODUCTS[1], "stock": []}, "LATAM", "en")]
    facets = facet_counts(cards)
    assert sum(facets["category"].values()) == 2


# StoreWindow -------------------------------------------------------------------------------------


class FakeProducts:
    """Answers every aggregate with the stage coat; remembers the pipeline."""

    def __init__(self):
        self.pipelines = []

    def aggregate(self, pipeline):
        self.pipelines.append(pipeline)
        return [doc_with_stock({})]


class FakeDatabase(dict):
    def __init__(self):
        super().__init__(products=FakeProducts(), inventory=None)


def test_without_an_embedder_the_meaning_search_answers_with_words():
    window = StoreWindow(FakeDatabase(), embed_query=None)
    answer = window.search(query(Mode.COMBINED))
    assert answer.mode == Mode.EXACT and "$search" in window.products.pipelines[0][0]


def test_a_failing_embedder_does_not_fail_the_search():
    def broken(text):
        raise TimeoutError

    answer = StoreWindow(FakeDatabase(), embed_query=broken).search(query(Mode.SMART))
    assert answer.mode == Mode.EXACT and len(answer.cards) == 1


def test_an_empty_box_lists_the_region_catalog():
    window = StoreWindow(FakeDatabase(), embed_query=None)
    window.search(StoreQuery("myonlineretail", "LATAM", "", Mode.COMBINED))
    assert "$match" in window.products.pipelines[0][0]


# API ---------------------------------------------------------------------------------------------


class FakeStore:
    def __init__(self):
        self.queries = []

    def search(self, store_query):
        from copilot.store import SearchAnswer

        self.queries.append(store_query)
        card = card_from(doc_with_stock({}), store_query.region, store_query.locale)
        return SearchAnswer([card], facet_counts([card]), [], store_query.mode)

    def bought_categories(self, tenant_id, customer_id):
        return ["footwear", "tops"]

    def close(self):
        pass


def test_store_search_reads_the_region_from_the_session(monkeypatch):
    monkeypatch.setattr(api.db, "connect", unreachable_atlas)
    monkeypatch.setattr(api, "get_settings", settings_with_codes)
    with TestClient(api.app) as client:
        store = FakeStore()
        api.app.state.store = store
        session_id = start(client, CUSTOMER_CODE).json()["session_id"]
        params = {"session_id": session_id, "q": "rain", "mode": "smart", "color": ["navy", "red"], "in_stock": True}
        answer = client.get("/api/store/search", params=params).json()
        assert client.get("/api/store/search", params={"session_id": "nope"}).status_code == 401
        client.get("/api/store/search", params={"session_id": session_id, "q": "rain", "fusion": "score"})
    assert store.queries[1].fusion == Fusion.SCORE and store.queries[0].fusion == Fusion.RANK
    sent = store.queries[0]
    assert sent.region == api.app.state.demo_customers["CUS-0001"]["region"]
    assert sent.filters.colors == ("navy", "red") and sent.filters.in_stock and sent.mode == Mode.SMART
    assert answer["products"][0]["id"] == "PRD-0001" and "low_stock" in answer["products"][0]


def test_store_is_503_without_the_retail_user(monkeypatch):
    monkeypatch.setattr(api.db, "connect", unreachable_atlas)
    monkeypatch.setattr(api, "get_settings", settings_with_codes)
    with TestClient(api.app) as client:
        api.app.state.store = None
        session_id = start(client, CUSTOMER_CODE).json()["session_id"]
        assert client.get("/api/store/search", params={"session_id": session_id}).status_code == 503


def test_card_view_is_plain_json():
    card = card_from(doc_with_stock({}), "LATAM", "en")
    assert isinstance(card, Card) and json.dumps(card.view())


def test_the_shoppers_categories_rank_first_and_the_rest_after():
    assert preference_stages(()) == []
    rank = preference_stages(("footwear", "tops"))[0]["$set"]["preferred"]["$cond"]
    assert rank[1] == {"$indexOfArray": [["footwear", "tops"], "$category"]} and rank[2] == 2


def test_store_profile_joins_memory_sizes_and_order_categories(monkeypatch):
    monkeypatch.setattr(api.db, "connect", unreachable_atlas)
    monkeypatch.setattr(api, "get_settings", settings_with_codes)
    monkeypatch.setattr(api, "shopper_facts", lambda owner: {"clothing_size": "m", "shoe_size": "38"})
    with TestClient(api.app) as client:
        api.app.state.store = FakeStore()
        session_id = start(client, CUSTOMER_CODE).json()["session_id"]
        profile = client.get("/api/store/profile", params={"session_id": session_id}).json()
        prefer = {"session_id": session_id, "prefer": ["footwear", "tops"]}
        client.get("/api/store/search", params=prefer)
    assert profile["sizes"] == {"clothing": "M", "shoe": "38"} and profile["categories"] == ["footwear", "tops"]
    assert api.app.state.store.queries[0].prefer == ("footwear", "tops")


def test_combined_search_asks_for_each_products_rank_in_both_searches():
    stages = search_pipeline(query(Mode.COMBINED), VECTOR)
    assert stages[0]["$rankFusion"]["scoreDetails"] is True
    assert stages[2]["$set"]["why"] == {"$meta": "scoreDetails"}


def test_fusion_ranks_read_the_rank_of_each_search_and_none_where_it_did_not_find_it():
    details = {
        "value": 0.03,
        "details": [
            {"inputPipelineName": "meaning", "rank": 2, "weight": 1.0},
            {"inputPipelineName": "words", "rank": "NA"},
        ],
    }
    assert fusion_ranks(details) == {"words": None, "meaning": 2}
    assert fusion_ranks(None) is None


def test_fusion_counts_say_how_many_each_search_found_and_both_did():
    def card(words, meaning):
        return replace(card_from(doc_with_stock({}), "LATAM", "pt-BR"), ranks={"words": words, "meaning": meaning})

    assert fusion_counts([card(1, 2), card(None, 1), card(2, None)]) == {"words": 2, "meaning": 2, "both": 1}
    assert fusion_counts([card_from(doc_with_stock({}), "LATAM", "pt-BR")]) is None


def test_combined_by_score_merges_the_same_two_searches_with_score_fusion_and_a_sigmoid():
    by_rank = search_pipeline(query(Mode.COMBINED), VECTOR)[0]["$rankFusion"]["input"]["pipelines"]
    stage = search_pipeline(replace(query(Mode.COMBINED), fusion=Fusion.SCORE), VECTOR)[0]["$scoreFusion"]
    assert stage["input"]["pipelines"] == by_rank
    assert stage["input"]["normalization"] == "sigmoid"
    assert stage["combination"] == {"method": "avg"} and stage["scoreDetails"] is True


def test_fusion_notes_read_each_searchs_normalized_score_and_none_where_it_did_not_find_it():
    details = {  # as $scoreFusion returned it on Atlas 9.0: the missing search has value 0 and no details
        "value": 0.45,
        "normalization": "sigmoid",
        "combination": {"method": "average"},
        "details": [
            {"inputPipelineName": "meaning", "inputPipelineRawScore": 0, "weight": 1.0, "value": 0},
            {"inputPipelineName": "words", "inputPipelineRawScore": 2.2, "weight": 1.0, "value": 0.9, "details": []},
        ],
    }
    assert fusion_notes(details) == {"words": 0.9, "meaning": None}
    assert fusion_ranks(details) is None
    assert fusion_notes({"value": 0.03, "details": []}) is None


def test_fusion_counts_also_count_the_searches_of_a_merge_by_score():
    def card(words, meaning):
        return replace(card_from(doc_with_stock({}), "LATAM", "pt-BR"), notes={"words": words, "meaning": meaning})

    assert fusion_counts([card(0.9, 0.6), card(None, 0.6)]) == {"words": 1, "meaning": 2, "both": 1}
