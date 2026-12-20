# Metrics catalogue

Closed list of the Prometheus series the demo sends to Grafana Cloud. The collector (Grafana Alloy) keeps only
these names and labels; anything else is dropped before it leaves the VPS. No label carries a person: no customer
id, session id, IP or message text. Design and decisions: Grafana Cloud in three bands (business, agent, Atlas).

## Band 1 · Business (synthetic traffic, labelled)

Sources, told apart by `source`:
- `synthetic`: `copilot/traffic.py`, service `traffic` (profile `metrics`) on the VPS. It plays visitors through the
  funnel with the seeded rates (12% cart, 6% checkout, 4% order; region mix US 40, EU 40, LATAM 10, APAC 10; 31%
  returning buyers) at `TRAFFIC_VISITORS_PER_MINUTE` (default 30). **Writes nothing to Atlas**; fabricated numbers with
  plausible rates, never measurements.
- `live`: the live purchase on the phone, from each `checkout_events` document the api writes (`copilot/checkout.py`).
  Live orders have `customer_type="demo"`.

| Series | Labels (values) | Series, worst case |
|---|---|---|
| `retail_funnel_steps_total` | source (synthetic, live), region (US, EU, LATAM, APAC), step (product_viewed, add_to_cart, checkout_started, buy_tapped, order_placed, sold_out) | 48 |
| `retail_orders_total` | source, region, customer_type (new, returning, demo) | 24 |
| `retail_revenue_usd_total` | source, region | 8 |

| KPI | PromQL idea (15-minute window) |
|---|---|
| Conversion | `sum(increase(retail_funnel_steps_total{step="order_placed"}[15m])) / sum(increase(retail_funnel_steps_total{step="product_viewed"}[15m]))` |
| Cart abandonment | `1 - order_placed / add_to_cart` (same form) |
| Average order value | `sum(increase(retail_revenue_usd_total[15m])) / sum(increase(retail_orders_total[15m]))` |
| Revenue per visitor | revenue / product_viewed |
| Returning share | `retail_orders_total{customer_type="returning"}` / all orders |

Measured through Alloy to a local receiver: 35 business series at 600 visitors per minute (all regions and steps
reached).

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

## Band 3 · Atlas platform (measured on a local replica set, not yet on the M10)

Source: the MongoDB exporter embedded in Grafana Alloy (`prometheus.exporter.mongodb`, Percona mongodb_exporter),
connected to the cluster as `metrics_ro` (roles `clusterMonitor` on admin and `read` on local, from the Percona
README). With `mongodb+srv` it follows the primary, also during a failover. Only `serverStatus`
(`enable_diagnostic_data`) and `replSetGetStatus` (`enable_replicaset_status`) are read: no per-collection or
per-index stats.

The raw output has about 16,600 lines (measured on mongod 8.0); the collector keeps 34 names, 60 series on a
one-node replica set. On the M10 (3 nodes) the per-member series triple: about 70 (inferred).

| Panel | Series (PromQL idea) |
|---|---|
| Primary and member state | `mongodb_rs_members_state{member_state}`, `mongodb_rs_members_health`, `mongodb_ss_repl_isWritablePrimary` |
| Elections | `mongodb_rs_term`, `mongodb_rs_members_electionDate`, `mongodb_ss_electionMetrics_*_called/_successful` |
| Replication lag | `max(mongodb_rs_members_optimeDate{member_state="PRIMARY"}) - on() group_right mongodb_rs_members_optimeDate{member_state="SECONDARY"}` (ms) |
| Oplog window | `mongodb_ss_oplog_latestOptime - mongodb_ss_oplog_earliestOptime` |
| Operations | `rate(mongodb_ss_opcounters[5m])` by `legacy_op_type` |
| Latency | `rate(mongodb_ss_opLatencies_latency[5m]) / rate(mongodb_ss_opLatencies_ops[5m])` by `op_type` (µs per op) |
| Connections, network, memory | `mongodb_ss_connections{conn_type}`, `mongodb_ss_network_bytes*`, `mongodb_ss_mem_resident` |

Labels kept: `job instance rs_nm rs_state member_idx member_state legacy_op_type op_type conn_type`. `member_idx` is the
host name of each Atlas node; no person.

## Components · which part is down

Source: `copilot/components.py`. The API keeps the state of each component it depends on and logs only the changes,
one line when it goes down (with the cause) and one when it is back (with how long it was out):

```
COMPONENT DOWN MongoDB Atlas (database): no answer in time: cluster paused, this server's IP not in the Atlas access list, or network down | driver: ...
COMPONENT UP MongoDB Atlas (database) again, 420 s after it was seen down
```

Atlas is pinged every 15 s on a background thread, so `GET /api/health` answers at once with `components` (state
`up`, `down`, `off` or `checking`, and the reason). A request that fails on Atlas or on the LLM also marks it down and
its 503 body carries `component`, which the store uses to say which part is out.

| Series | Type | Labels (values) | Series, worst case |
|---|---|---|---|
| `retail_component_up` | gauge, 1 up / 0 down or off | component (atlas, agent, llm, voyage) | 4 |
| `up{job="retail-api"}` | Prometheus' own, per scrape | none | 1 |

A process that is down cannot report itself: the API down shows as `up{job="retail-api"} == 0`. Alert idea (not yet
created in Grafana Cloud): `min(retail_component_up{project="retail-copilot"}) == 0 or max(up{project="retail-copilot",job="retail-api"}) == 0` for 2 minutes.

## Every series

The collector adds `project="retail-copilot"`: the Grafana Cloud stack is shared with another project, so every panel filters on
it. Measured end to end (agent with 4 turns + local replica set, through Alloy v1.22.0 to a remote-write
receiver): 107 series. Free plan: 10,000 active series, 14 days.
