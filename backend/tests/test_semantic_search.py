"""The $vectorSearch pre-filter: tenant, region and the language of the screen."""

from copilot.tools.semantic_search import KnowledgeQuery, knowledge_locale


def test_portuguese_screen_reads_portuguese_chunks():
    assert knowledge_locale("pt-BR") == "pt-BR"


def test_other_screen_languages_read_english_chunks():
    assert [knowledge_locale(locale) for locale in ("en", "es", None)] == ["en", "en", "en"]


def test_filter_has_tenant_region_and_locale():
    query = KnowledgeQuery(tenant_id="t", region="EU", limit=4, min_score=0.72, locale="pt-BR")
    assert query.filter == {"tenantId": "t", "region": {"$in": ["EU", "GLOBAL"]}, "locale": "pt-BR"}
