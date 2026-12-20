"""Grafana dashboard (DIF-02): built from the generator, only catalogued series, no person, every panel explained."""

import importlib.util
import json
import re

from copilot.config import REPO_ROOT

GRAFANA = REPO_ROOT / "infra" / "grafana"
ALLOY_CONFIG = REPO_ROOT / "infra" / "alloy" / "config.alloy"
PERSON_LABELS = {"customerId", "customer_id", "sessionId", "session_id", "ip", "email"}
SCRAPE_UP = "up"  # Prometheus' own series per scrape target: 0 when the API does not answer
PROMQL_WORDS = {"sum", "max", "min", "by", "rate", "increase", "abs", "changes", "histogram_quantile", "le"}


def generator():
    spec = importlib.util.spec_from_file_location("build_dashboard", GRAFANA / "build_dashboard.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def kept_name_patterns() -> list[re.Pattern]:
    """The name keep rules of the collector, the only series that reach Grafana Cloud."""
    text = ALLOY_CONFIG.read_text()
    rules = re.findall(r'source_labels = \["__name__"\]\s+regex\s+= "([^"]+)"', text)
    return [re.compile(rule) for rule in rules]


def metric_names(expr: str) -> set[str]:
    without_labels = re.sub(r"\{[^}]*\}", "", expr)
    return {
        word
        for word in re.findall(r"[a-zA-Z_][a-zA-Z0-9_]*", without_labels)
        if word.startswith(("retail_", "mongodb_")) or word == SCRAPE_UP
    }


def targets(dashboard: dict) -> list[tuple[dict, dict]]:
    return [(panel, target) for panel in dashboard["panels"] for target in panel.get("targets", [])]


def test_committed_json_is_what_the_generator_builds():
    committed = json.loads((GRAFANA / "dashboards" / "retail-copilot.json").read_text())
    assert committed == json.loads(json.dumps(generator().dashboard(), ensure_ascii=False))


def test_every_query_uses_only_series_the_collector_keeps():
    patterns = kept_name_patterns()
    for panel, target in targets(generator().dashboard()):
        names = metric_names(target["expr"])
        assert names, panel["title"]
        for name in names:
            assert any(p.fullmatch(name) for p in patterns), f"{panel['title']}: {name} is dropped by the collector"


def test_every_query_is_scoped_to_this_project():
    for panel, target in targets(generator().dashboard()):
        selectors = re.findall(r"\{([^}]*)\}", target["expr"])
        assert selectors and all('project="retail-copilot"' in s for s in selectors), panel["title"]


def test_no_query_groups_or_filters_by_a_person():
    for panel, target in targets(generator().dashboard()):
        used = set(re.findall(r"[a-zA-Z_]+", target["expr"])) - PROMQL_WORDS
        assert not used & PERSON_LABELS, panel["title"]


def test_every_panel_has_a_title_and_a_description():
    for panel in generator().dashboard()["panels"]:
        assert panel["title"]
        if panel["type"] != "row":
            assert panel["description"], panel["title"]


def test_panels_fit_the_grid_without_overlap():
    taken = set()
    for panel in generator().dashboard()["panels"]:
        grid = panel["gridPos"]
        assert grid["x"] + grid["w"] <= 24, panel["title"]
        cells = {
            (x, y) for x in range(grid["x"], grid["x"] + grid["w"]) for y in range(grid["y"], grid["y"] + grid["h"])
        }
        assert not cells & taken, panel["title"]
        taken |= cells


def test_legends_use_a_placement_grafana_draws():
    """Grafana 13 draws no time series when the legend sits on top (measured 17/12)."""
    for panel in generator().dashboard()["panels"]:
        legend = panel.get("options", {}).get("legend", {})
        assert legend.get("placement", "bottom") in {"bottom", "right"}, panel["title"]
