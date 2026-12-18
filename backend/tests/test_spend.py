"""PUB-03: the daily spend cap of the visitors (phones, store assistant, WhatsApp)."""

from datetime import datetime, timedelta

from pymongo.errors import ServerSelectionTimeoutError

from copilot.roles import Role
from copilot.spend import DEMO_TIMEZONE, DailySpend

NOON = datetime(2026, 12, 23, 12, 0, tzinfo=DEMO_TIMEZONE)


class Clock:
    def __init__(self, moment: datetime):
        self.moment = moment

    def __call__(self) -> datetime:
        return self.moment


def test_visitors_pause_at_the_cap_and_the_agent_does_not():
    spend = DailySpend(cap_usd=0.01, now=Clock(NOON))
    spend.add(Role.CUSTOMER, 0.01)
    assert spend.paused(Role.CUSTOMER)
    assert not spend.paused(Role.AGENT)


def test_the_agent_does_not_use_the_visitors_budget():
    spend = DailySpend(cap_usd=0.01, now=Clock(NOON))
    spend.add(Role.AGENT, 5.0)
    assert spend.spent_usd == 0.0


def test_the_counter_starts_over_at_midnight_brasilia_time():
    clock = Clock(NOON)
    spend = DailySpend(cap_usd=0.01, now=clock)
    spend.add(Role.CUSTOMER, 0.02)
    clock.moment = NOON + timedelta(hours=12)
    assert not spend.paused(Role.CUSTOMER)
    assert spend.spent_usd == 0.0


class FakeTraces:
    def __init__(self, totals=None, error=None):
        self.totals, self.error, self.pipelines = totals or [], error, []

    def aggregate(self, pipeline):
        self.pipelines.append(pipeline)
        if self.error:
            raise self.error
        return iter(self.totals)


def test_a_restart_keeps_what_visitors_already_spent_today():
    spend = DailySpend(cap_usd=3.0, now=Clock(NOON))
    traces = FakeTraces([{"_id": None, "usd": 1.25}])
    spend.load_today(traces)
    assert spend.spent_usd == 1.25
    match = traces.pipelines[0][0]["$match"]
    assert match["role"] == {"$ne": Role.AGENT}
    assert match["at"]["$gte"] == datetime(2026, 12, 23, tzinfo=DEMO_TIMEZONE)


def test_without_atlas_the_counter_starts_at_zero():
    spend = DailySpend(cap_usd=3.0, now=Clock(NOON))
    spend.load_today(FakeTraces(error=ServerSelectionTimeoutError("down")))
    assert spend.spent_usd == 0.0
