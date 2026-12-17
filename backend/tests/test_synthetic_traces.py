"""Fabricated traces for Atlas Charts: same shape as real ones, always marked synthetic."""

from collections import Counter
from datetime import datetime, timedelta, timezone

from copilot.trace_store import Build, LlmPrice, Source
from scripts.synthetic_traces import DAYS, synthetic_traces

BUILD = Build(commit="synthetic", source=Source.SYNTHETIC, price=LlmPrice(0.15, 0.60))


def traces(count: int = 300) -> list[dict]:
    return synthetic_traces("myonlineretail", BUILD, count=count)


def test_every_trace_is_marked_synthetic_and_timed():
    documents = traces()
    assert len(documents) == 300
    assert {document["source"] for document in documents} == {Source.SYNTHETIC}
    assert all(document["totalMs"] > 0 and document["steps"] for document in documents)
    assert all(step["ms"] >= 0 for document in documents for step in document["steps"])


def test_traces_fall_inside_the_window():
    now = datetime.now(timezone.utc)
    moments = [document["at"] for document in traces()]
    assert min(moments) > now - timedelta(days=DAYS + 1)
    assert max(moments) < now + timedelta(hours=1)


def test_charts_have_every_language_route_and_outcome():
    documents = traces(1500)
    assert set(Counter(d["locale"] for d in documents)) == {"en", "pt-BR", "es"}
    assert set(Counter(d["route"] for d in documents)) == {"retrieve", "orders", "direct", "refuse", "forget"}
    assert {"answered", "not_found", "refused", "forgotten"} <= {d["outcome"] for d in documents}


def test_same_seed_same_traces():
    first, second = traces(50), traces(50)
    assert [d["totalMs"] for d in first] == [d["totalMs"] for d in second]


def test_node_times_never_exceed_the_total():
    for document in traces():
        assert sum(node["ms"] for node in document["nodes"]) <= document["totalMs"]
        assert len({node["node"] for node in document["nodes"]}) == len(document["nodes"])
