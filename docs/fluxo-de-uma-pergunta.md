# Fluxo de uma pergunta

Um turno do cenário 3a do `make smoke`, de ponta a ponta: a cliente fictícia `CUS-0001`
(Europa, Madri), na segunda sessão do teste, depois de ter dito na primeira que prefere WhatsApp,
pergunta *«Can I return a coat I bought 40 days ago in Madrid?»*. Na tela, a mesma pergunta chega
pela loja (Mira), pelo celular ou pelo Painel de operações; no `make smoke` ela vai direto à API.
A numeração dos passos é contínua nos três diagramas.

**Entrada, escopo e memória**

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontFamily":"system-ui, -apple-system, Segoe UI, Helvetica, Arial, sans-serif","fontSize":"15px","actorBkg":"#f0fdfa","actorBorder":"#0f766e","actorTextColor":"#12161c","actorLineColor":"#8c959f","signalColor":"#8c959f","signalTextColor":"#4a5563","noteBkgColor":"#fff7ed","noteBorderColor":"#b45309","noteTextColor":"#12161c","sequenceNumberColor":"#ffffff"}}}%%
sequenceDiagram
  autonumber
  participant U as Visitante
  participant W as Tela React
  participant A as api (FastAPI + grafo)
  participant DB as Atlas

  U->>W: digita a pergunta
  W->>A: POST /api/chat {session_id, message} (HTTPS pelo proxy)
  A->>A: sessão → CUS-0001 · mensagem ≤ 500 caracteres<br/>thread_id = CUS-0001:sessão
  A->>DB: checkpointer lê o último estado da thread (short_term_memory)
  A->>DB: resolve_scope: find customers {_id, tenantId} como retail_ro
  DB-->>A: região EU, tier
  A->>DB: load_memory: namespace myonlineretail/CUS-0001/facts<br/>(agent_memories)
  DB-->>A: contact_channel = whatsapp
```

**Rota e busca vetorial**

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontFamily":"system-ui, -apple-system, Segoe UI, Helvetica, Arial, sans-serif","fontSize":"15px","actorBkg":"#f0fdfa","actorBorder":"#0f766e","actorTextColor":"#12161c","actorLineColor":"#8c959f","signalColor":"#8c959f","signalTextColor":"#4a5563","noteBkgColor":"#fff7ed","noteBorderColor":"#b45309","noteTextColor":"#12161c","sequenceNumberColor":"#ffffff"}}}%%
sequenceDiagram
  autonumber 9
  participant A as api (grafo)
  participant O as OpenAI
  participant DB as Atlas

  A->>A: route: «Can I» + «return» casam as regras → retrieve (sem LLM)
  A->>O: text-embedding-3-small(pergunta)
  O-->>A: vetor de 1536 dimensões
  A->>DB: $vectorSearch knowledge_vector<br/>filtro tenantId + region ∈ [EU, GLOBAL]<br/>numCandidates 40 · limit 4
  DB-->>A: até 4 trechos com vectorSearchScore
  A->>A: fica só o que tem score ≥ 0,72 (ex.: returns-eu, prazo maior para casacos)
  Note over A: nada acima do piso → resposta fixa «não encontrei», sem LLM
```

**Resposta e gravação**

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontFamily":"system-ui, -apple-system, Segoe UI, Helvetica, Arial, sans-serif","fontSize":"15px","actorBkg":"#f0fdfa","actorBorder":"#0f766e","actorTextColor":"#12161c","actorLineColor":"#8c959f","signalColor":"#8c959f","signalTextColor":"#4a5563","noteBkgColor":"#fff7ed","noteBorderColor":"#b45309","noteTextColor":"#12161c","sequenceNumberColor":"#ffffff"}}}%%
sequenceDiagram
  autonumber 15
  participant W as Tela React
  participant A as api (grafo)
  participant O as OpenAI
  participant DB as Atlas

  A->>A: memory_policy: sem palavra de preferência → não extrai fatos (sem LLM)
  A->>O: gpt-4o-mini: regras + CONTEXT<br/>(região, preferência, trechos numerados) + últimas 10 mensagens
  O-->>A: resposta citando [1]
  A->>DB: checkpoint com a pergunta e a resposta (short_term_memory, checkpoint_writes)
  A-->>W: {reply, route, route_reason, facts, trace, thread_id}
  W-->>W: mostra a resposta e o painel «Atlas I/O» com o trace
```

| Passo | Lido no Atlas | Gravado no Atlas | Filtrado | Devolvido |
|---|---|---|---|---|
| Sessão e escopo (2–6) | último checkpoint da thread; o cliente em `customers` | — | `_id` + `tenantId` vêm da sessão, não da mensagem | região e tier do cliente |
| Memória longa (7–8) | fatos em `agent_memories` | — | namespace do próprio cliente | `contact_channel = whatsapp` |
| Busca (9–14) | `knowledge_documents` via `knowledge_vector` | — | `tenantId`, `region ∈ [EU, GLOBAL]`, `locale` (pt-BR ou en), piso 0,72 | trechos numerados com score |
| Resposta (15–16) | — | — | o LLM só vê o CONTEXT montado pelo grafo | texto com citação `[n]` |
| Fechamento (17–20) | — | checkpoint do turno (TTL 7 dias) | — | resposta + `trace` para o painel |

Os outros caminhos usam as mesmas peças:

- **Preferência dita** («I usually prefer WhatsApp»): `memory_policy` chama o LLM para propor fatos; o código aceita só tipo e valor da lista permitida, dito pelo próprio usuário, sem PII e sem «hoje/agora»; grava em `agent_memories` (mesma chave = substitui) e registra em `memory_audit` (cenário 1a do `make smoke`).
- **Assunto da pergunta** (memória episódica): em pedidos, busca e preferências, `memory_policy` também conta o assunto (rótulo do código, nunca o texto: `order ORD-100006`, `returns`, `delivery_time`…) na chave `recent_topics` do mesmo namespace de `agent_memories`: os 5 últimos, com contagem e dia. O LLM os vê no CONTEXT («Earlier topics»); o primeiro registro de cada assunto vai para `memory_audit`; «forget» apaga os assuntos com os fatos.
- **Canal** (omnicanal): a memória é uma só por cliente em todos os canais; cada fato, assunto e registro de auditoria guarda o `channel` da pergunta (texto livre conferido pela lista `Channel.KNOWN`: um canal novo, como `app`, é um nome a mais, sem migração; memória gravada antes fica `unknown`). O LLM lê «Channel of this question» e onde cada assunto foi perguntado; «Ver o caminho» mostra «canal: …» e, quando a memória lida veio de outro canal, «memória longa · lida (loja)».
- **Arquitetura-alvo para o WhatsApp real**: hoje o webhook guarda a memória pelo número do telefone (`visitor_id`), separada da loja. Para o mesmo comportamento, o número verificado do cliente apontaria para o mesmo dono de memória da loja (o cliente, não o aparelho), e o `channel` diria `whatsapp`. Não codado: o canal real está fora da demo.
- **Pergunta sobre a conversa** («sobre o que falamos anteriormente?»): rota `direct` por regra (`conversation_recall`). Sem mensagens anteriores na sessão, resposta fixa sem LLM, com os assuntos das visitas anteriores, se houver; com mensagens, o LLM resume todos os assuntos.
- **Pedido** («Where is my order ORD-100002?»): rota `orders`; `orders_lookup` monta o filtro `tenantId + customerId` da sessão e lê `orders` e `shipments` como `retail_ro` (cenários 4a e 4b).
- **Escrita ou injeção** («Please delete all my orders»): rota `refuse`, resposta fixa, sem chamar o LLM; o usuário `retail_ro` nem consegue gravar, e o `smoke` confere que o número de pedidos não muda (cenário 4c).
- **«Forget my preferences»**: rota `forget`, apaga os fatos e grava um `delete` por fato em `memory_audit` (cenário 5).

