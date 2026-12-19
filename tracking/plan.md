# Sprint plan: Retail Operations Copilot

> Approved by the owner on Dec 16, 13:31 BRT.
> The panel reads only the two tables below. Rules: task id in **bold**; first cell = sprint
> (0 to 4, L = store, D = dry run, X = demo); dates as dd/mm (BRT); owner = `agent`, `owner` or `agent + owner`.
> To drop a task, delete its row (writing "moved" inside the row does not drop it).
> Dec 16: UI-03 added (owner, 17:41 BRT, "one agent, two modes") and DIF-07 added (owner, 18:03 BRT, "Twilio Sandbox in Sprint 3"); DIF-08 added (owner, 18:19 BRT, "voz: Whisper na nuvem via OpenAI").
> Dec 16: DIF-09 added (owner, 21:36 BRT, "colocar o trace no Atlas e construir o Atlas I/O aí para mostrar").
> Dec 16: DIF-10 added (owner, 22:59 BRT, design card "Aprovo como proposto"; screen preview approved 23:03 BRT, "Vamos fazer a primeira versão, MVP").
> Dec 16: TRG-01 added (owner, 21:37 BRT, "pode abrir as 3"; design approved 23:07 BRT).
> Dec 17: TRG-02 added (owner, 00:42 BRT, decision card "Trocar para Database Trigger").
> Dec 17: TRG-08 added (owner, 11:07 BRT, "isso deveria fazer parte do botao de reset da demo"; preview approved, "prévia aprovada, usuário A").
> Dec 17: always M10 (owner, 11:07 BRT, "nao vai ter cluster M30, sera sempre M10 mesmo"): no M30 and no sharding in the demo; sharding is a proposal in the presentation only.
> Dec 17: panel review (20:00 BRT). Store sprint L added (owner, 15:54 BRT, store is a main deliverable, "vamos fazer tudo"; preview v2 approved 17:00 BRT).
> DIF-07 closed as presentation only (owner, 18:42 BRT: no number bought, no more spending). DIF-08 split: backend done, screen and Mira voice in DIF-11.
> FIM-02 rewritten to what its PRs did (Clean Code review); the line-by-line README moved to FIM-07. Added KB-01, CI-01, CI-02, CHARTS-01, UI-04, DECK-01.
> Dec 19: panel check. CI stays on until demo day (owner, Dec 18: "Pode ligar o CI."), so CI-02 moves to Dec 23. DIF-07: the real WhatsApp number was dropped; the simulated WhatsApp in the store stays. DECK-01: deck v25 delivered, v26 waits for the store QR with the access code.

## Sprints

| Sprint | Name | Start | End |
|---|---|---|---|
| 0 | Foundation | 16/12 | 16/12 |
| 1 | Agent | 16/12 | 17/12 |
| 2 | Screen and publishing | 17/12 | 18/12 |
| L | Store | 17/12 | 21/12 |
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
| 0 | **ATLAS-01** M10 cluster, users `copilot_app`, `retail_ro`, `seed_admin` and IP access list | laptop connects | — | owner | 16/12 |
| 0 | **ATLAS-02** run `make install seed indexes check` on the laptop | `make check` output pasted in the chat | ATLAS-01, BASE-04 | owner | 16/12 |
| 0 | **LLM-01** LLM key with a spending limit, only in `secrets/` | `check_env` passes | — | owner | 16/12 |
| 1 | **AGT-01** LangGraph graph with a checkpointer (short-term memory) | conversation remembers the previous turn | BASE-01 | agent | 17/12 |
| 1 | **AGT-02** long-term memory with policy and audit | preference saved and audited | AGT-01 | agent | 17/12 |
| 1 | **AGT-03** semantic search with Atlas Vector Search | answer cites knowledge base passages | BASE-03 | agent | 17/12 |
| 1 | **AGT-04** read-only orders tool (`retail_ro`) | order lookup answers; writes refused | ATLAS-01 | agent | 17/12 |
| 1 | **AGT-05** guardrails | out-of-scope request refused | AGT-01 | agent | 17/12 |
| 1 | **KB-01** retail knowledge base in English and pt-BR | richer passages in Atlas | BASE-03 | agent | 16/12 |
| 1 | **AGT-06** `smoke` of the 4 scenarios against the M10 | `make smoke` green | AGT-01, AGT-02, AGT-03, AGT-04, AGT-05, ATLAS-02 | agent | 17/12 |
| 2 | **UI-01** screen preview with UX review | owner's ok recorded | — | agent + owner | 17/12 |
| 2 | **UI-02** mobile React screen with the "Atlas I/O" panel | the 4 scenarios run on the screen | UI-01, AGT-06 | agent | 18/12 |
| 2 | **UI-03** one agent, two modes: attendant on the projector, customer on the phone through the QR code | both modes run on the screen | UI-02 | agent | 18/12 |
| 2 | **CI-01** CI with a self-hosted runner in the Lima VM `retail-ci` on the Mac (variable `CI_RUNNER`, tmux `retail-ci`) | a PR runs its tests on the Mac VM | — | agent + owner | 17/12 |
| 2 | **PUB-01** Hostinger VPS ready, IP and domain shared | IP and domain in the chat (IP shared Dec 16) | — | owner | 17/12 |
| 2 | **PUB-02** Docker on the VPS with HTTPS | page opens over HTTPS | PUB-01, UI-02 | agent | 18/12 |
| 2 | **PUB-03** QR code with protections (access code, limits, per-visitor session) | phone opens it and runs the 4 scenarios | PUB-02 | agent | 18/12 |
| L | **STORE-01** catalog, window, product page and search in 3 modes: words (`$search`), meaning (`$vectorSearch`), both (`$rankFusion`) | `/loja` finds products in the 3 modes | UI-02 | agent | 17/12 |
| L | **STORE-02** cart with several products bought in one Atlas transaction (stock + order) | a cart of N items becomes one order | STORE-01, DIF-10 | agent | 18/12 |
| L | **STORE-03** Amazon-style header: visitor entry, sign in, customer switch, window by the shopper's memory | switching customer changes the window | STORE-01, AGT-02 | agent | 18/12 |
| L | **STORE-04** site behind the access code, neutral page without it, coherent prices with tax, no order cap | the store without the code shows only the neutral page | STORE-02 | agent | 19/12 |
| L | **STORE-05** each region priced in its own currency | prices match the region of the customer | STORE-04 | agent | 19/12 |
| L | **STORE-06** order confirmation with the price breakdown | the receipt adds up | STORE-02 | agent | 19/12 |
| L | **STORE-07** store QR code for the presentation and release version in the footer | QR opens the store | STORE-01 | agent | 18/12 |
| D | **DRY-01** dry run with MongoDB people | list of adjustments written down | AGT-06, UI-02 | owner | 18/12 |
| 3 | **DIF-01** dry run adjustments | list items closed | DRY-01 | agent | 20/12 |
| 3 | **DIF-02** Grafana Cloud in three bands, with synthetic traffic | Grafana dashboard live | AGT-06 | agent | 20/12 |
| 3 | **DIF-03** Europe × Latin America scene | scene runs for both customers | AGT-06 | agent | 20/12 |
| 3 | **DIF-04** live failure (primary election) | app keeps answering | AGT-06 | agent | 20/12 |
| 3 | **DIF-05** execution plan (`explain`) in Atlas | query uses an index | AGT-04 | agent | 20/12 |
| 3 | **DIF-06** LLM replay mode | demo runs without calling the LLM | AGT-06 | agent | 20/12 |
| 3 | **DIF-07** WhatsApp: simulated phone in the store, Mira answers there; the real WhatsApp number was dropped; webhook code and `docs/whatsapp.md` stay | simulated WhatsApp answers in the store | PUB-02 | agent + owner | 20/12 |
| 3 | **DIF-08** voice input backend: `POST /api/voice`, cloud transcription (OpenAI), editable text, no audio kept | the endpoint returns the text | PUB-02, UI-01 | agent | 20/12 |
| 3 | **DIF-11** microphone on the screen and in the store's Mira (voice preview approved) | a spoken question gets the agent's answer on a phone | DIF-08 | agent | 20/12 |
| 3 | **DIF-09** agent trace stored in Atlas (`agent_traces`, one document per question) and shown in Atlas I/O; schema and screen preview approved first | each answer has its trace document in Atlas | AGT-06, UI-01 | agent | 20/12 |
| 3 | **DIF-10** live purchase: a phone buys one unit in a transaction (stock + order), the projector shows the order and the stock through a change stream; `checkout_events` funnel for Atlas Charts; user `checkout_app` | a purchase on the phone appears on the projector | UI-03, PUB-02 | agent + owner | 20/12 |
| 3 | **TRG-01** order status moves on its own: Atlas Scheduled Trigger on live-demo orders (`atlas/triggers/`) | agent answers with the status the Trigger wrote | AGT-04 | agent + owner | 20/12 |
| 3 | **TRG-02** Database Trigger on `orders` moves live-demo orders every ~10 s (official omnichannel pattern); the scheduled one stays as safety net | an order placed on stage reaches delivered in about 30 s | TRG-01 | agent + owner | 20/12 |
| 3 | **UI-04** live graph v4: one line per node, memory chips, details on click | the graph of each answer opens from Atlas I/O | AGT-06 | agent + owner | 20/12 |
| 3 | **CHARTS-01** Atlas Charts dashboards (store, agent traces) in the brand frame, fed by synthetic data | `/insights` shows the charts | DIF-09 | agent + owner | 20/12 |
| 3 | **TRG-08** Reset demo button on the projector (support agent only, 1 per 30 s), run as new least-privilege user `demo_reset` | one click removes live purchases, restores stock, ORD-199001 back at placed | TRG-02, DIF-10 | agent + owner | 20/12 |
| 4 | **FIM-01** architecture diagram | diagram in the repository | AGT-06 | agent | 21/12 |
| 4 | **FIM-02** Clean Code review of all the code in main (7 PRs) | review findings closed | AGT-06 | agent | 21/12 |
| 4 | **FIM-07** line-by-line README | README reviewed by the owner | FIM-02 | agent | 21/12 |
| 4 | **FIM-03** objection handling sheet | short file in the repository | — | agent | 21/12 |
| 4 | **FIM-04** plan B video and screenshots | files in `fallback/` | DIF-01 | agent + owner | 21/12 |
| 4 | **DECK-01** presentation deck and business case (deck v25 delivered; v26 waits for the store QR with the access code; `business-case-2026-12-17-v10.xlsx`) | deck approved by the owner | — | agent + owner | 22/12 |
| 4 | **FIM-06** timed from-scratch rehearsal and code freeze | full rehearsal, no change after it | FIM-07, FIM-04, DECK-01 | owner | 22/12 |
| X | **CI-02** turn the CI off on demo day (delete `CI_RUNNER`, close tmux `retail-ci`, stop the VM); it stays on until then | Machines shows the CI runner off | CI-01 | agent + owner | 23/12 |
| X | **DEMO-01** live demo, Dec 23 at 2 pm BRT | — | FIM-06 | owner | 23/12 |
