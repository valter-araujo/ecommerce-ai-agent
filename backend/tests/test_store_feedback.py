"""«Avise-me» and «Relatar um problema»: documents and validation (no Atlas)."""

from datetime import datetime, timezone

import pytest

from copilot import db
from copilot.checkout import Shopper
from copilot.store_feedback import (
    MAX_REPORT_CHARS,
    NoticeChannel,
    ReportReason,
    RestockRequest,
    UnknownVariant,
    Variant,
    report_document,
    request_view,
    restock_document,
    restock_id,
    valid_whatsapp,
    variant_of,
)

NOW = datetime(2026, 12, 23, 17, 0, tzinfo=timezone.utc)
CARLA = Shopper("myonlineretail", "s1", "CUS-0001", "EU", "pt-BR")
JEANS = {
    "_id": "PRD-0004",
    "name": "Juniper Denim Jeans",
    "variants": [{"sku": "PRD-0004-IND-40", "color": "indigo", "size": "40"}],
}
JEANS_40 = Variant("PRD-0004", "Juniper Denim Jeans", "PRD-0004-IND-40", "indigo", "40")


def test_a_variant_is_found_by_color_and_size():
    assert variant_of(JEANS, "indigo", "40") == JEANS_40
    with pytest.raises(UnknownVariant):
        variant_of(JEANS, "indigo", "42")


def test_one_request_per_shopper_variant_and_region():
    first = restock_document(CARLA, RestockRequest(JEANS_40, NoticeChannel.MIRA), NOW)
    again = restock_document(CARLA, RestockRequest(JEANS_40, NoticeChannel.WHATSAPP, "34600111222"), NOW)
    assert first["_id"] == again["_id"] == restock_id(CARLA, "PRD-0004-IND-40")
    assert first["status"] == "waiting" and first["source"] == db.LIVE_DEMO
    assert first["whatsapp"] is None and again["whatsapp"] == "34600111222"


def test_the_page_sees_the_request_without_the_phone():
    document = restock_document(CARLA, RestockRequest(JEANS_40, NoticeChannel.WHATSAPP, "34600111222"), NOW)
    assert request_view(document) == {
        "sku": "PRD-0004-IND-40",
        "color": "indigo",
        "size": "40",
        "channel": "whatsapp",
        "region": "EU",
    }
    assert request_view(None) is None


@pytest.mark.parametrize("typed", ["+34 600 111 222", "(11) 98765-4321"])
def test_a_whatsapp_number_keeps_only_digits(typed):
    assert valid_whatsapp(typed).isdigit()


@pytest.mark.parametrize("typed", [None, "", "12345", "1" * 16])
def test_a_whatsapp_number_needs_10_to_15_digits(typed):
    with pytest.raises(ValueError):
        valid_whatsapp(typed)


def test_a_report_keeps_the_reason_and_a_bounded_text_only():
    report = report_document(CARLA, JEANS, ReportReason.PRICE, "  " + "x" * 900, NOW)
    assert report["reason"] == "price" and len(report["text"]) == MAX_REPORT_CHARS
    assert report["productId"] == "PRD-0004" and report["source"] == db.LIVE_DEMO
    assert "email" not in report and "displayName" not in report


def test_an_order_problem_is_not_a_report_reason():
    assert "order" not in {reason.value for reason in ReportReason}
