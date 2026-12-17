# Sprint plan: Retail Operations Copilot

> Approved by Valter on Dec 16, 13:31 BRT.
> The panel reads only the two tables below. Rules: task id in **bold**; first cell = sprint
> (0 to 4, D = dry run, X = demo); dates as dd/mm (BRT); owner = `agent`, `Valter` or `agent + Valter`.
> To drop a task, delete its row (writing "moved" inside the row does not drop it).
> Dec 16: UI-03 added (Valter, 17:41 BRT, "one agent, two modes") and DIF-07 added (Valter, 18:03 BRT, "Twilio Sandbox in Sprint 3"); DIF-08 added (Valter, 18:19 BRT, "voz: Whisper na nuvem via OpenAI").
> Dec 16: DIF-09 added (Valter, 21:36 BRT, "colocar o trace no Atlas e construir o Atlas I/O aí para mostrar").
> Dec 16: DIF-10 added (Valter, 22:59 BRT, design card "Aprovo como proposto"; screen preview approved 23:03 BRT, "Vamos fazer a primeira versão, MVP").
> Dec 16: TRG-01 added (Valter, 21:37 BRT, "pode abrir as 3"; design approved 23:07 BRT).
> Dec 17: TRG-02 added (Valter, 00:42 BRT, decision card "Trocar para Database Trigger").
> Dec 17: TRG-08 added (Valter, 11:07 BRT, "isso deveria fazer parte do botao de reset da demo"; preview approved, "prévia aprovada, usuário A").

## Sprints

| Sprint | Name | Start | End |
|---|---|---|---|
| 0 | Foundation | 16/12 | 16/12 |
| 1 | Agent | 16/12 | 17/12 |
| 2 | Screen and publishing | 17/12 | 18/12 |
| D | Dry run | 18/12 | 18/12 |
| 3 | Differentiators | 19/12 | 20/12 |
| 4 | Wrap-up | 21/12 | 22/12 |
| X | Demo | 23/12 | 23/12 |

## Tasks

| Sprint | Task | Deliverable | Depends on | Owner | Due |
|---|---|---|---|---|---|
| 0 | **BASE-01** repository skeleton, `.env.example` and `Makefile` | `make install` runs | — | agent | 16/12 |
| 0 | **BASE-02** synthetic data and idempotent `seed` | `make seed` writes the collections | BASE-01 | agent | 16/12 |
| 0 | **BASE-03** `create_indexes` (vector, text, TTL) | indexes Ready in Atlas | BASE-02 | agent | 16/12 |
| 0 | **BASE-04** `check_env` | `make check` passes | BASE-01 | agent | 16/12 |
| 0 | **BASE-05** API in a container (`docker-compose.yml`) | `make api` answers | BASE-01 | agent | 16/12 |
| 0 | **ATLAS-01** M10 cluster, users `copilot_app`, `retail_ro`, `seed_admin` and IP access list | laptop connects | — | Valter | 16/12 |
| 0 | **ATLAS-02** run `make install seed indexes check` on the laptop | `make check` output pasted in the chat | ATLAS-01, BASE-04 | Valter | 16/12 |
| 0 | **LLM-01** LLM key with a spending limit, only in `secrets/` | `check_env` passes | — | Valter | 16/12 |
| 1 | **AGT-01** LangGraph graph with a checkpointer (short-term memory) | conversation remembers the previous turn | BASE-01 | agent | 17/12 |
| 1 | **AGT-02** long-term memory with policy and audit | preference saved and audited | AGT-01 | agent | 17/12 |
| 1 | **AGT-03** semantic search with Atlas Vector Search | answer cites knowledge base passages | BASE-03 | agent | 17/12 |
| 1 | **AGT-04** read-only orders tool (`retail_ro`) | order lookup answers; writes refused | ATLAS-01 | agent | 17/12 |
| 1 | **AGT-05** guardrails | out-of-scope request refused | AGT-01 | agent | 17/12 |
| 1 | **AGT-06** `smoke` of the 4 scenarios against the M10 | `make smoke` green | AGT-01, AGT-02, AGT-03, AGT-04, AGT-05, ATLAS-02 | agent | 17/12 |
| 2 | **UI-01** screen preview with UX review | Valter's ok recorded | — | agent + Valter | 17/12 |
| 2 | **UI-02** mobile React screen with the "Atlas I/O" panel | the 4 scenarios run on the screen | UI-01, AGT-06 | agent | 18/12 |
| 2 | **UI-03** one agent, two modes: attendant on the projector, customer on the phone through the QR code | both modes run on the screen | UI-02 | agent | 18/12 |
| 2 | **PUB-01** Hostinger VPS ready, IP and domain shared | IP and domain in the chat (IP shared Dec 16) | — | Valter | 17/12 |
| 2 | **PUB-02** Docker on the VPS with HTTPS | page opens over HTTPS | PUB-01, UI-02 | agent | 18/12 |
| 2 | **PUB-03** QR code with protections (access code, limits, per-visitor session) | phone opens it and runs the 4 scenarios | PUB-02 | agent | 18/12 |
| D | **DRY-01** dry run with MongoDB people | list of adjustments written down | AGT-06, UI-02 | Valter | 18/12 |
| 3 | **DIF-01** dry run adjustments | list items closed | DRY-01 | agent | 20/12 |
| 3 | **DIF-02** Grafana Cloud in three bands, with synthetic traffic | Grafana dashboard live | AGT-06 | agent | 20/12 |
| 3 | **DIF-03** Europe × Latin America scene | scene runs for both customers | AGT-06 | agent | 20/12 |
| 3 | **DIF-04** live failure (primary election) | app keeps answering | AGT-06 | agent | 20/12 |
| 3 | **DIF-05** execution plan (`explain`) in Atlas | query uses an index | AGT-04 | agent | 20/12 |
| 3 | **DIF-06** LLM replay mode | demo runs without calling the LLM | AGT-06 | agent | 20/12 |
| 3 | **DIF-07** WhatsApp channel through the Twilio Sandbox (research: `pesquisa/whatsapp-canal.md` in the project files) | a WhatsApp message gets the agent's answer | PUB-02 | agent + Valter | 20/12 |
| 3 | **DIF-08** voice input with cloud Whisper (OpenAI); microphone button only after its preview is approved | a spoken question gets the agent's answer | PUB-02, UI-01 | agent | 20/12 |
| 3 | **DIF-09** agent trace stored in Atlas (`agent_traces`, one document per question) and shown in Atlas I/O; schema and screen preview approved first | each answer has its trace document in Atlas | AGT-06, UI-01 | agent | 20/12 |
| 3 | **DIF-10** live purchase: a phone buys one unit in a transaction (stock + order), the projector shows the order and the stock through a change stream; `checkout_events` funnel for Atlas Charts; user `checkout_app` | a purchase on the phone appears on the projector | UI-03, PUB-02 | agent + Valter | 20/12 |
| 3 | **TRG-01** order status moves on its own: Atlas Scheduled Trigger on live-demo orders (`atlas/triggers/`) | agent answers with the status the Trigger wrote | AGT-04 | agent + Valter | 20/12 |
| 3 | **TRG-02** Database Trigger on `orders` moves live-demo orders every ~10 s (official omnichannel pattern); the scheduled one stays as safety net | an order placed on stage reaches delivered in about 30 s | TRG-01 | agent + Valter | 20/12 |
| 3 | **TRG-08** Reset demo button on the projector (support agent only, 1 per 30 s), run as new least-privilege user `demo_reset` | one click removes live purchases, restores stock, ORD-199001 back at placed | TRG-02, DIF-10 | agent + Valter | 20/12 |
| 4 | **FIM-01** architecture diagram | diagram in the repository | AGT-06 | agent | 21/12 |
| 4 | **FIM-02** line-by-line README | README reviewed by Valter | AGT-06 | agent | 21/12 |
| 4 | **FIM-03** objection handling sheet | short file in the repository | — | agent | 21/12 |
| 4 | **FIM-04** plan B video and screenshots | files in `fallback/` | DIF-01 | agent + Valter | 21/12 |
| 4 | **FIM-05** M30 cluster with 2 shards for the Atlas tour | shards visible in Atlas | — | Valter | 22/12 |
| 4 | **FIM-06** timed from-scratch rehearsal and code freeze | full rehearsal, no change after it | FIM-02, FIM-04 | Valter | 22/12 |
| X | **DEMO-01** live demo, Dec 23 at 2 pm BRT | — | FIM-06 | Valter | 23/12 |
