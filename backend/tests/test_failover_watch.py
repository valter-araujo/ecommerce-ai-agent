"""failover_watch: one read and one write per tick, and the summary shown after the election."""

from datetime import datetime, timezone

from pymongo.errors import AutoReconnect

from copilot.cluster import PrimaryWatch
from scripts.failover_watch import Probe, Step, Tick, probe_writer, summary, tick_line

T0 = datetime(2026, 12, 23, 17, 0, tzinfo=timezone.utc)


def lost_write(number):
    raise AutoReconnect("primary stepped down")


def test_a_failed_operation_is_reported_not_raised():
    watch = PrimaryWatch()
    tick = Probe(read=lambda: None, write=lost_write, watch=watch, clock=lambda: T0).tick(0)
    assert tick.read.ok and tick.write == Step(None, "AutoReconnect")
    assert "FAIL AutoReconnect" in tick_line(tick)
    assert "(no primary: election)" in tick_line(tick)


def test_summary_counts_lost_operations_and_lists_primary_changes():
    watch = PrimaryWatch(clock=lambda: T0)
    for primary in ("a:27017", None, "b:27017"):
        watch.observe(primary)
    ticks = [
        Tick(T0, "a:27017", Step(12), Step(30)),
        Tick(T0, None, Step(4100), Step(None, "AutoReconnect")),
        Tick(T0, "b:27017", Step(15), Step(5200)),
    ]
    lines = summary(ticks, watch)
    assert lines[:2] == ["primary change 17:00:00: a:27017 -> None", "primary change 17:00:00: None -> b:27017"]
    assert lines[-1] == "3 ticks: 0 reads lost, 1 writes lost, slowest write 5200 ms"


class Audit:
    def __init__(self):
        self.documents = []

    def insert_one(self, document):
        self.documents.append(document)


def test_probe_writes_are_labelled_in_the_audit_log():
    audit = Audit()
    probe_writer(audit, "myonlineretail", "run1")(7)
    document = audit.documents[0]
    assert document["op"] == "resilience_probe"
    assert document["namespace"] == "myonlineretail/failover-watch/run1"
    assert document["after"] == "7"
