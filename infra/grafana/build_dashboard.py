"""Build the Grafana dashboard of the demo (DIF-02) as JSON, from the approved preview (17/12, «Aprovada»).

Three rows, the bands of docs/metrics.md: business (synthetic + live), agent, Atlas platform.
Every query filters project="retail-copilot" (the Grafana Cloud stack is shared with another project) and
uses only series the collector keeps (infra/alloy/config.alloy); tests/test_dashboard.py checks it.
Colors are the MyOnlineRetail palette (brand/): teal = read/action, amber = write/region,
red = below the business goal.

Run: python infra/grafana/build_dashboard.py  (writes infra/grafana/dashboards/retail-copilot.json)
"""

import json
from pathlib import Path

OUTPUT = Path(__file__).resolve().parent / "dashboards" / "retail-copilot.json"
DATASOURCE = {"type": "prometheus", "uid": "${DS_PROMETHEUS}"}
PROJECT = 'project="retail-copilot"'
SOURCE = f'{PROJECT},source=~"$source"'  # business series: the source variable at the top
TEAL, AMBER, MUTED, TEXT, RED, GREEN = "#2DD4BF", "#F5B544", "#9AA4B2", "#E6EAF0", "#F87171", "#4ADE80"
CONVERSION_GOAL = 0.08  # the business case: conversion from 4% to 8%
GRID_WIDTH = 24
STAT_HEIGHT = 5
WIDE_HEIGHT = 9


def query(expr: str, legend: str = "", ref: str = "A", instant: bool = False) -> dict:
    target = {"datasource": DATASOURCE, "expr": expr, "legendFormat": legend, "refId": ref, "range": not instant}
    if instant:
        target |= {"instant": True, "format": "table"}
    return target


def funnel_count(step: str, labels: str = SOURCE, by: str = "") -> str:
    grouping = f" by ({by})" if by else ""
    return f'sum{grouping}(increase(retail_funnel_steps_total{{{labels},step="{step}"}}[$__range]))'


def total(metric: str, labels: str = SOURCE) -> str:
    return f"sum(increase({metric}{{{labels}}}[$__range]))"


class Layout:
    """Places panels left to right in rows of 24 columns, the Grafana grid."""

    def __init__(self):
        self.panels: list[dict] = []
        self.x = 0
        self.y = 0
        self.row_height = 0

    def row(self, title: str) -> None:
        self.new_line()
        self.panels.append(
            {
                "id": self.next_id(),
                "type": "row",
                "title": title,
                "collapsed": False,
                "panels": [],
                **self.place(GRID_WIDTH, 1),
            }
        )
        self.new_line()

    def add(self, panel: dict, width: int, height: int) -> None:
        if self.x + width > GRID_WIDTH:
            self.new_line()
        panel["id"] = self.next_id()
        panel["gridPos"] = self.place(width, height)["gridPos"]
        self.panels.append(panel)

    def next_id(self) -> int:
        return len(self.panels) + 1

    def place(self, width: int, height: int) -> dict:
        position = {"gridPos": {"x": self.x, "y": self.y, "w": width, "h": height}}
        self.x += width
        self.row_height = max(self.row_height, height)
        return position

    def new_line(self) -> None:
        if self.x:
            self.y += self.row_height
        self.x, self.row_height = 0, 0


def panel(kind: str, title: str, description: str, targets: list[dict], defaults: dict, options: dict) -> dict:
    return {
        "type": kind,
        "title": title,
        "description": description,
        "datasource": DATASOURCE,
        "targets": targets,
        "fieldConfig": {"defaults": defaults, "overrides": []},
        "options": options,
    }


def fixed(color: str) -> dict:
    return {"mode": "fixed", "fixedColor": color}


def stat(title: str, description: str, targets: list[dict], unit: str, color: str = TEAL, decimals: int = 1) -> dict:
    defaults = {"unit": unit, "decimals": decimals, "color": fixed(color)}
    options = {
        "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
        "graphMode": "none",  # no line without an axis (UX review, 17/12)
        "colorMode": "value",
        "textMode": "value_and_name" if len(targets) > 1 else "value",
        "text": {"titleSize": 16, "valueSize": 44},
        "justifyMode": "center",
    }
    return panel("stat", title, description, targets, defaults, options)


def below_goal(stat_panel: dict, goal: float) -> dict:
    """Red below the goal, green from it on."""
    stat_panel["fieldConfig"]["defaults"]["color"] = {"mode": "thresholds"}
    stat_panel["fieldConfig"]["defaults"]["thresholds"] = {
        "mode": "absolute",
        "steps": [{"color": RED, "value": None}, {"color": GREEN, "value": goal}],
    }
    return stat_panel


def bars(title: str, description: str, targets: list[dict], unit: str, color: str, decimals: int = 1) -> dict:
    defaults = {"unit": unit, "decimals": decimals, "color": fixed(color), "min": 0}
    options = {
        "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
        "orientation": "horizontal",
        "displayMode": "basic",
        "showUnfilled": True,
        "valueMode": "text",
        "namePlacement": "left",
        "text": {"titleSize": 15, "valueSize": 15},
    }
    return panel("bargauge", title, description, targets, defaults, options)


def log_bars(title: str, description: str, target: dict, unit: str) -> dict:
    """Horizontal bars on a log scale: one slow node (the answer) must not flatten the others."""
    defaults = {
        "unit": unit,
        "decimals": 1,
        "color": fixed(TEAL),
        "custom": {"scaleDistribution": {"type": "log", "log": 10}, "fillOpacity": 90, "lineWidth": 0},
    }
    options = {
        "orientation": "horizontal",
        "showValue": "always",
        "legend": {"showLegend": False},
        "xTickLabelRotation": 0,
        "text": {"valueSize": 15},
    }
    bar_chart = panel("barchart", title, description, [target], defaults, options)
    bar_chart["transformations"] = [{"id": "sortBy", "options": {"sort": [{"field": "Value", "desc": True}]}}]
    hide_value_axis = {"id": "custom.axisPlacement", "value": "hidden"}  # log ticks overlap; each bar shows its value
    bar_chart["fieldConfig"]["overrides"] = [{"matcher": {"id": "byType", "options": "number"}, "properties": [hide_value_axis]}]
    return bar_chart


def series(title: str, description: str, targets: list[dict], unit: str, colors: dict[str, str]) -> dict:
    defaults = {
        "unit": unit,
        "min": 0,
        "custom": {"lineWidth": 2, "fillOpacity": 0, "axisPlacement": "left", "showPoints": "never"},
    }
    options = {"legend": {"displayMode": "list", "placement": "bottom"}, "tooltip": {"mode": "multi"}}
    time_series = panel("timeseries", title, description, targets, defaults, options)
    time_series["fieldConfig"]["overrides"] = [
        {"matcher": {"id": "byName", "options": name}, "properties": [{"id": "color", "value": fixed(color)}]}
        for name, color in colors.items()
    ]
    return time_series


def business_row(layout: Layout) -> None:
    layout.row("1 · Negócio — tráfego sintético rotulado + compra ao vivo")
    viewed, cart, placed = (funnel_count(s) for s in ("product_viewed", "add_to_cart", "order_placed"))
    conversion = below_goal(
        stat(
            "Conversão · sintético + ao vivo",
            "Pedidos ÷ visitantes (viu produto). Meta do caso: 8%.",
            [query(f"{placed} / {viewed}")],
            "percentunit",
        ),
        CONVERSION_GOAL,
    )
    stats = [
        conversion,
        stat(
            "Abandono de carrinho · sintético + ao vivo",
            "1 − pedidos ÷ carrinhos.",
            [query(f"1 - {placed} / {cart}")],
            "percentunit",
            TEXT,
            0,
        ),
        stat(
            "Ticket médio · sintético + ao vivo",
            "Receita em USD ÷ pedidos no período.",
            [query(f"{total('retail_revenue_usd_total')} / {total('retail_orders_total')}")],
            "currencyUSD",
            TEAL,
            0,
        ),
        stat(
            "Receita por visitante · sintético + ao vivo",
            "Receita em USD ÷ visitantes.",
            [query(f"{total('retail_revenue_usd_total')} / {viewed}")],
            "currencyUSD",
            TEAL,
            2,
        ),
        stat(
            "Clientes que voltam · sintético",
            "Pedidos de quem já comprou antes ÷ pedidos (só tráfego sintético).",
            [
                query(
                    f"{total('retail_orders_total', PROJECT + ',source="synthetic",customer_type="returning"')}"
                    f" / {total('retail_orders_total', PROJECT + ',source="synthetic"')}"
                )
            ],
            "percentunit",
            TEAL,
            0,
        ),
        stat(
            "Compras · ao vivo (palco)",
            "Pedidos feitos no celular durante a demo (escrita no Atlas).",
            [query(total("retail_orders_total", PROJECT + ',source="live"') + " or vector(0)")],
            "none",
            AMBER,
            0,
        ),
    ]
    for item in stats:
        layout.add(item, 4, STAT_HEIGHT)
    steps = [
        ("product_viewed", "Viu produto"),
        ("add_to_cart", "Carrinho"),
        ("checkout_started", "Checkout"),
        ("buy_tapped", "Tocou Comprar"),
        ("order_placed", "Pedido"),
    ]
    funnel_targets = [
        query(f"{funnel_count(step)} / {viewed}", label, chr(65 + n)) for n, (step, label) in enumerate(steps)
    ]
    layout.add(
        bars("Funil · % dos visitantes", "Cada etapa ÷ visitantes no período.", funnel_targets, "percentunit", TEAL),
        12,
        WIDE_HEIGHT,
    )
    region = f"{funnel_count('order_placed', by='region')} / {funnel_count('product_viewed', by='region')}"
    layout.add(
        bars(
            "Conversão por região · sintético + ao vivo",
            "Pedidos ÷ visitantes, por região.",
            [query(region, "{{region}}")],
            "percentunit",
            AMBER,
        ),
        12,
        WIDE_HEIGHT,
    )


def agent_row(layout: Layout) -> None:
    layout.row("2 · Agente — medido em cada pergunta (mesmo dado de agent_traces)")
    turns = f"retail_agent_turns_total{{{PROJECT}}}"
    duration = f"retail_agent_turn_duration_seconds_bucket{{{PROJECT}}}"
    stats = [
        stat(
            "Perguntas / min",
            "Ritmo de perguntas ao agente.",
            [query(f"sum(rate({turns}[$__rate_interval])) * 60")],
            "none",
            TEAL,
            1,
        ),
        stat(
            "Tempo por pergunta",
            "Do início do grafo à resposta.",
            [
                query(f"histogram_quantile(0.95, sum by (le) (increase({duration}[$__range])))", "p95"),
                query(f"histogram_quantile(0.50, sum by (le) (increase({duration}[$__range])))", "p50", "B"),
            ],
            "s",
        ),
        stat(
            "«Não encontrei»",
            "Perguntas sem fonte acima do piso ou sem pedido, ÷ perguntas.",
            [
                query(
                    f"({total('retail_agent_turns_total', PROJECT + ',outcome="not_found"')} or vector(0)) / "
                    f"{total('retail_agent_turns_total', PROJECT)}"
                )
            ],
            "percentunit",
            TEXT,
            0,
        ),
        stat(
            "Tokens / min",
            "Entrada + saída, todas as chamadas ao LLM.",
            [query(f"sum(rate(retail_agent_llm_tokens_total{{{PROJECT}}}[$__rate_interval])) * 60")],
            "none",
            TEAL,
            0,
        ),
        stat(
            "Custo LLM estimado",
            "Pelo preço configurado por milhão de tokens, no período.",
            [query(total("retail_agent_llm_cost_usd_total", PROJECT))],
            "currencyUSD",
            TEAL,
            2,
        ),
        memory_stat(),
    ]
    for item in stats:
        layout.add(item, 4, STAT_HEIGHT)
    node_time = (
        f"1000 * sum by (node) (increase(retail_agent_node_duration_seconds_sum{{{PROJECT}}}[$__range]))"
        f" / (sum by (node) (increase(retail_agent_node_duration_seconds_count{{{PROJECT}}}[$__range])) > 0)"
    )
    layout.add(
        log_bars(
            "Tempo médio por nó (escala log)",
            "Média no período, em ms.",
            query(node_time, "{{node}}", instant=True),
            "ms",
        ),
        12,
        WIDE_HEIGHT,
    )
    layout.add(
        bars(
            "Perguntas por rota (contagem)",
            "Perguntas no período, por rota do grafo.",
            [query(f"sum by (route) (increase({turns}[$__range]))", "{{route}}")],
            "none",
            TEAL,
            0,
        ),
        12,
        WIDE_HEIGHT,
    )


def memory_stat() -> dict:
    ops = f'retail_agent_memory_ops_total{{{PROJECT},op="%s"}}'
    memory = stat(
        "Memória · leituras / escritas",
        "Leituras e escritas em agent_memories no período.",
        [
            query(f"sum(increase({ops % 'read'}[$__range]))", "leituras"),
            query(f"sum(increase({ops % 'write'}[$__range])) or vector(0)", "escritas", "B"),
        ],
        "none",
        TEAL,
        0,
    )
    memory["fieldConfig"]["overrides"] = [
        {"matcher": {"id": "byName", "options": "escritas"}, "properties": [{"id": "color", "value": fixed(AMBER)}]}
    ]
    return memory


def atlas_row(layout: Layout) -> None:
    layout.row("3 · Plataforma Atlas — M10, 3 nós, exporter MongoDB como metrics_ro")
    layout.add(member_states(), 9, STAT_HEIGHT)
    layout.add(
        stat(
            "Eleições no período",
            "Trocas de termo do replica set (cada eleição soma 1).",
            [query(f"max(changes(mongodb_rs_term{{{PROJECT}}}[$__range]))")],
            "none",
            TEXT,
            0,
        ),
        3,
        STAT_HEIGHT,
    )
    optime = f'mongodb_rs_members_optimeDate{{{PROJECT},member_state="%s"}}'
    stats = [
        stat(
            "Atraso de replicação (3 min)",
            "optime do primário − o do secundário mais atrasado, o menor dos últimos 3 min: "
            "picos de 10 s de um só ponto vêm da escrita de controle do cluster parado, não de atraso.",
            [query(f"min_over_time(((max({optime % 'PRIMARY'}) - min({optime % 'SECONDARY'})) / 1000)[3m:1m])")],
            "s",
        ),
        stat(
            "Janela do oplog",
            "Tempo coberto pelo oplog: entrada mais nova − mais antiga.",
            [
                query(
                    f"abs(max(mongodb_mongod_replset_oplog_head_timestamp{{{PROJECT}}})"
                    f" - max(mongodb_mongod_replset_oplog_tail_timestamp{{{PROJECT}}}))"
                )
            ],
            "s",
            TEAL,
            0,
        ),
        stat(
            "Conexões",
            "Conexões abertas no primário (M10: até 1.500).",
            [query(f'max(mongodb_ss_connections{{{PROJECT},conn_type="current"}})')],
            "none",
            TEAL,
            0,
        ),
    ]
    for item in stats:
        layout.add(item, 4, STAT_HEIGHT)
    ops = f'mongodb_ss_opcounters{{{PROJECT},legacy_op_type=~"%s"}}'
    layout.add(
        series(
            "Operações por segundo",
            "Leituras = query + getmore; escritas = insert + update + delete.",
            [
                query(f"sum(rate({ops % 'query|getmore'}[$__rate_interval]))", "leituras"),
                query(f"sum(rate({ops % 'insert|update|delete'}[$__rate_interval]))", "escritas", "B"),
            ],
            "ops",
            {"leituras": TEAL, "escritas": AMBER},
        ),
        12,
        WIDE_HEIGHT,
    )
    latency = (
        f'sum(rate(mongodb_ss_opLatencies_latency{{{PROJECT},op_type="%s"}}[$__rate_interval]))'
        f' / sum(rate(mongodb_ss_opLatencies_ops{{{PROJECT},op_type="%s"}}[$__rate_interval])) / 1000'
    )
    layout.add(
        series(
            "Latência média por operação (ms)",
            "Tempo no servidor por operação (µs do MongoDB ÷ 1000).",
            [
                query(latency % ("reads", "reads"), "leituras"),
                query(latency % ("writes", "writes"), "escritas", "B"),
                query(latency % ("commands", "commands"), "comandos", "C"),
            ],
            "ms",
            {"leituras": TEAL, "escritas": AMBER, "comandos": MUTED},
        ),
        12,
        WIDE_HEIGHT,
    )


def health_row(layout: Layout) -> None:
    layout.row("0 · Componentes agora — qual parte está fora do ar")
    layout.add(component_states(), 24, STAT_HEIGHT)


def component_states() -> dict:
    """1 = no ar, 0 = fora. A API fora não publica nada: o próprio scrape diz (up do job retail-api)."""
    states = stat(
        "Componentes (agora)",
        "retail_component_up: Atlas, agente, LLM e Voyage vistos pela API (motivo no log e em /api/health); "
        "api = a coleta da própria API respondeu (up do job retail-api).",
        [
            query(f"max by (component) (retail_component_up{{{PROJECT}}})", "{{component}}"),
            query(f'max(up{{{PROJECT},job="retail-api"}})', "api", "B"),
        ],
        "none",
        TEXT,
        0,
    )
    states["fieldConfig"]["defaults"]["mappings"] = [
        {"type": "value", "options": {"1": {"text": "NO AR", "color": GREEN}, "0": {"text": "FORA", "color": RED}}}
    ]
    states["options"] |= {
        "textMode": "value_and_name",
        "colorMode": "background",
        "text": {"titleSize": 13, "valueSize": 22},
    }
    return states


def member_states() -> dict:
    states = stat(
        "Nós e primário (agora)",
        "Estado de cada nó do replica set (nome curto do host do Atlas).",
        [query(f"max by (member_idx) (mongodb_rs_members_state{{{PROJECT}}})", "{{member_idx}}")],
        "none",
        TEXT,
        0,
    )
    states["fieldConfig"]["defaults"]["mappings"] = [
        {
            "type": "value",
            "options": {
                "1": {"text": "PRIMARY", "color": TEAL},
                "2": {"text": "SECONDARY", "color": TEXT},
                "7": {"text": "ARBITER", "color": MUTED},
                "8": {"text": "DOWN", "color": RED},
            },
        }
    ]
    states["fieldConfig"]["defaults"]["color"] = {"mode": "fixed", "fixedColor": TEXT}
    short_host = {"regex": r"atlas-[a-z0-9]+-(shard-\d+-\d+)\..*", "renamePattern": "$1"}
    states["transformations"] = [{"id": "renameByRegex", "options": short_host}]
    states["options"] |= {
        "textMode": "value_and_name",
        "colorMode": "background",
        "text": {"titleSize": 13, "valueSize": 22},
    }
    return states


def source_variable() -> dict:
    return {
        "name": "source",
        "label": "source",
        "type": "custom",
        "query": "synthetic,live",
        "multi": True,
        "includeAll": True,
        "allValue": "synthetic|live",
        "current": {"text": "All", "value": "$__all"},
    }


def dashboard() -> dict:
    layout = Layout()
    health_row(layout)
    business_row(layout)
    agent_row(layout)
    atlas_row(layout)
    return {
        "__inputs": [
            {
                "name": "DS_PROMETHEUS",
                "label": "Prometheus (Grafana Cloud)",
                "type": "datasource",
                "pluginId": "prometheus",
                "pluginName": "Prometheus",
            }
        ],
        "__requires": [
            {"type": "grafana", "id": "grafana", "name": "Grafana", "version": "10.0.0"},
            {"type": "datasource", "id": "prometheus", "name": "Prometheus", "version": "1.0.0"},
        ],
        "title": "Retail Operations Copilot · Observabilidade",
        "uid": "retail-copilot-dif02",
        "description": "Três faixas (DIF-02): negócio, agente, Atlas. Catálogo em docs/metrics.md. Gerado por "
        "infra/grafana/build_dashboard.py; edite o gerador, não a tela.",
        "tags": ["retail-copilot", "dif-02"],
        "editable": True,
        "graphTooltip": 1,
        "refresh": "1m",
        "schemaVersion": 39,
        "time": {"from": "now-15m", "to": "now"},
        "timezone": "America/Sao_Paulo",
        "templating": {"list": [source_variable()]},
        "panels": layout.panels,
        "version": 1,
    }


def main() -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(dashboard(), ensure_ascii=False, indent=2) + "\n")
    print(f"wrote {OUTPUT}")


if __name__ == "__main__":
    main()
