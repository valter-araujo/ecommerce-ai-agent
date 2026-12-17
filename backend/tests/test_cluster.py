"""PrimaryWatch: the primary now and its changes, from the driver's topology events."""

from datetime import datetime, timezone
from types import SimpleNamespace

from pymongo.server_type import SERVER_TYPE

from copilot.cluster import PrimaryWatch, primary_of

T0 = datetime(2026, 12, 23, 17, 0, tzinfo=timezone.utc)


def topology(primary_host: str | None, hosts=("a", "b", "c")):
    """A stand-in for pymongo's TopologyDescription: one primary (or none), the rest secondaries."""
    servers = {
        (host, 27017): SimpleNamespace(
            server_type=SERVER_TYPE.RSPrimary if host == primary_host else SERVER_TYPE.RSSecondary
        )
        for host in hosts
    }
    return SimpleNamespace(server_descriptions=lambda: servers)


def changed(watch: PrimaryWatch, primary_host: str | None) -> None:
    watch.description_changed(SimpleNamespace(new_description=topology(primary_host)))


def test_primary_of_reads_the_primary_member():
    assert primary_of(topology("b")) == "b:27017"
    assert primary_of(topology(None)) is None


def test_the_first_primary_found_is_not_a_change():
    watch = PrimaryWatch(clock=lambda: T0)
    changed(watch, None)
    changed(watch, "a")
    assert watch.primary == "a:27017"
    assert watch.changes() == []


def test_an_election_is_recorded_as_lost_then_new_primary():
    watch = PrimaryWatch(clock=lambda: T0)
    for primary in ("a", "a", None, "b"):
        changed(watch, primary)
    assert [(change.old, change.new) for change in watch.changes()] == [("a:27017", None), (None, "b:27017")]
    assert watch.snapshot()["primary"] == "b:27017"
    assert watch.snapshot()["changes"][0]["at"] == T0.isoformat()
