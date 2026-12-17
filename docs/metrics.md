# Metrics catalogue (DIF-02)

Closed list of the Prometheus series the demo sends to Grafana Cloud. The collector (Grafana Alloy) keeps only
these names and labels; anything else is dropped before it leaves the VPS. No label carries a person: no customer
id, session id, IP or message text. Design and decisions: Grafana Cloud in three bands (business, agent, Atlas).

## Band 2 · Agent (measured)

Source: the `agent_traces` document of each question (`copilot/trace_store.py`), counted by `copilot/metrics.py`
right before it is written, so Grafana and Atlas Charts show the same numbers. The API serves them on its own port
(`METRICS_PORT`, default 9464) inside the Docker network; nginx and Caddy never route it.

| Series | Type | Labels (values) | Series, worst case |
|---|---|---|---|
| `retail_agent_turns_total` | counter | route (retrieve, orders, direct, refuse, forget), outcome (answered, not_found, refused, forgotten, error), mode (agent, customer), locale (en, pt-BR, es), source (live, replay, synthetic) | 5 × 5 × 2 × 3 × 3 = 450 (about 40 in practice) |
| `retail_agent_turn_duration_seconds` | histogram, 10 buckets | source | 3 × 13 = 39 |
| `retail_agent_node_duration_seconds` | histogram, 10 buckets | node (the 9 graph nodes) | 9 × 13 = 117 |
| `retail_agent_llm_tokens_total` | counter | direction (input, output), source | 6 |
| `retail_agent_llm_cost_usd_total` | counter | source | 3 |
| `retail_agent_memory_ops_total` | counter | op (read, write) | 2 |
| `retail_agent_build_info` | gauge, always 1 | version (commit) | 1 |

Any other label value is counted as `unknown`, so a new route or a bug never opens new series by itself.
«Não encontrei» = `outcome="not_found"`. Cost is an estimate from the configured price per million tokens.
