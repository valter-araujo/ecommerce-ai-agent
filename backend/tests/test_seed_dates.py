"""make seed moves the committed history so that it ends on the day of the load."""

from datetime import UTC, datetime, timedelta

from copilot import db
from copilot.seed_data import SEED_ANCHOR, days_to_today, load_seed_documents, shifted_document
from scripts.seed import dated_seed_documents, seeded_checkout_events

DEMO_MORNING = datetime(2026, 12, 23, 9, 30, tzinfo=UTC)
REHEARSAL_EVENING = datetime(2026, 12, 17, 17, 45, tzinfo=UTC)


def latest(docs: list[dict], field: str) -> datetime:
    return max(doc[field] for doc in docs)


def test_the_history_ends_on_the_day_of_the_load_and_never_after_now():
    for now in (DEMO_MORNING, REHEARSAL_EVENING, SEED_ANCHOR):
        end = SEED_ANCHOR + days_to_today(now)
        assert end <= now < end + timedelta(days=1)
    assert days_to_today(SEED_ANCHOR) == timedelta(0)


def test_no_seeded_order_or_funnel_step_is_in_the_future():
    delta = days_to_today(REHEARSAL_EVENING)
    now = REHEARSAL_EVENING.replace(tzinfo=None)  # the seed files hold UTC dates without a zone
    orders = dated_seed_documents(db.ORDERS, delta)
    assert latest(orders, "placedAt") <= now
    assert all(step["at"] <= now for order in orders for step in order["statusHistory"])
    assert latest(seeded_checkout_events(delta), "at") <= now


def test_every_date_moves_by_whole_days_and_the_rest_stays():
    delta = days_to_today(REHEARSAL_EVENING)
    before = load_seed_documents(db.ORDERS)[0]
    after = shifted_document(before, delta)
    assert after["placedAt"] - before["placedAt"] == delta == timedelta(days=-5)
    assert (after["_id"], after["status"], after["totals"]) == (before["_id"], before["status"], before["totals"])


def test_a_day_inside_an_id_moves_with_the_date():
    spend = load_seed_documents(db.MARKETING_SPEND)[0]
    moved = shifted_document(spend, timedelta(days=-5))
    assert moved["_id"] == spend["_id"].replace(f"{spend['date']:%Y-%m-%d}", f"{moved['date']:%Y-%m-%d}")
    assert len({doc["_id"] for doc in dated_seed_documents(db.MARKETING_SPEND, timedelta(days=-5))}) == len(
        load_seed_documents(db.MARKETING_SPEND)
    )
