<picture>
  <source media="(prefers-color-scheme: dark)" srcset="brand/myonlineretail-on-dark.svg">
  <img alt="MyOnlineRetail" src="brand/myonlineretail-on-light.svg" height="48">
</picture>

# Retail Operations Copilot (MyOnlineRetail)

Demo técnica do MongoDB SA Challenge: agente LangGraph com memória curta e longa
no MongoDB Atlas, busca semântica com Atlas Vector Search e consulta de pedidos só
de leitura, para o varejista fictício **MyOnlineRetail**. Todos os dados são sintéticos.

> Estado: **Sprint 1** (agente: grafo, memória curta e longa, busca vetorial, pedidos, guardrails, smoke).
> Tela React, publicação na VPS, QR Code e observabilidade vêm nos próximos sprints.

## Sumário

[Visão geral](#visão-geral) · [Fluxo de uma pergunta](#fluxo-de-uma-pergunta) · [O grafo](#o-grafo) · [Estrutura](#estrutura) · [Usuários do Atlas](#usuários-do-atlas-menor-privilégio) · [Subir do zero](#subir-do-zero-notebook-macos) · [Dois modos](#dois-modos-atendente-e-cliente) · [Status por Trigger](#status-do-pedido-por-atlas-trigger) · [Modo replay](#modo-replay-reserva-sem-llm) · [Sharding](#sharding)

## Visão geral

Três peças e uma regra: o **navegador** só fala com a **API**, e só a API fala com o **Atlas**.
Na VPS da Hostinger, o mesmo `docker-compose.yml` que roda no notebook como reserva sobe a tela React
(`web`) e a API (`api`); o `docker-compose.vps.yml` acrescenta o Caddy, única entrada pública (HTTPS 443).
Dentro da API, o grafo LangGraph decide cada passo em código; o LLM só redige a resposta, propõe fatos e
desempata a rota, sem chamar ferramentas e sem acesso ao banco. No Atlas (M10, replica set de 3 membros),
cada capacidade tem as suas coleções e o seu usuário: busca vetorial, pedidos (só leitura), memória curta
e memória longa com auditoria. Caixas e linhas cheias estão rodando em 17/12; tracejadas são planejadas e
trazem o id da tarefa do [plano](tracking/plan.md). Cores e fontes vêm de [`brand/tokens.json`](brand/tokens.json):
verde-água é leitura, âmbar é escrita.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/architecture-dark.svg">
  <img alt="Arquitetura do Retail Operations Copilot em 17/12/2026; linhas cheias estão rodando, tracejadas são planejadas. No alto, fora do servidor: o celular do visitante (modo cliente, aberto pelo QR Code, com o cartão Comprar para a compra ao vivo), o Painel de operações (modo atendente, com as abas «Atlas I/O» e «Ao vivo» e o botão Reiniciar demo), o WhatsApp pelo Twilio Sandbox (planejado), o Grafana Cloud (painéis de negócio, agente e plataforma Atlas), a API da OpenAI (gpt-4o-mini, text-embedding-3-small e, planejado, Whisper para voz; o LLM não chama ferramentas nem toca o banco) e o notebook do Valter, que roda seed e create_indexes com o usuário seed_admin e publica na VPS. À esquerda, a VPS Hostinger com Docker Compose: Caddy é a única entrada pública (HTTPS 443), o contêiner web serve a tela React e encaminha /api para o contêiner api (FastAPI + LangGraph); segredos em arquivos montados em /run/secrets; o Grafana Alloy lê as métricas da api e do replica set e envia ao Grafana Cloud. Dentro da api, o grafo: START, resolve_scope (cliente vem da sessão do servidor), load_memory, route (regras primeiro, o LLM só desempata) e a aresta condicional para retrieve, orders_lookup, refuse, forget ou direto para answer; retrieve e orders_lookup seguem para answer; answer segue para memory_policy (o LLM propõe fatos, o código decide); refuse, forget e memory_policy terminam o turno. Um agente, dois modos: o código de acesso define o papel. À direita, o MongoDB Atlas M10 em sa-east-1, o único cluster da demo, replica set de 3 membros, banco retail_demo: knowledge_documents com o índice vetorial, as coleções de varejo (só leitura pelo retail_ro; a compra ao vivo grava o pedido numa transação com o checkout_app), a memória curta (checkpoints, TTL de 7 dias), a memória longa (agent_memories, TTL de 180 dias, e memory_audit, só acréscimo), um usuário de menor privilégio por função e os recursos do Atlas rodando na demo: change streams alimentam a aba «Ao vivo», Atlas Triggers avançam o status do pedido, Atlas Charts leem a loja e a coleção agent_traces (um rastreio por turno). Planejado como escala futura: Online Archive e sharding por região, este só explicado no pitch. Embaixo, as fronteiras de segurança, observabilidade e tratamento de falha, cada item marcado como feito ou planejado." src="docs/assets/architecture-light.svg">
</picture>

O desenho está em inglês porque também é entregável da banca. Para mudar, edite
[`docs/tools/build_architecture.py`](docs/tools/build_architecture.py) e rode
`python3 docs/tools/build_architecture.py` (gera as versões clara e escura).

| Peça | Papel | Estado em 17/12 |
|---|---|---|
| Proxy HTTPS (Caddy) | Única entrada pública (443), certificado Let's Encrypt; `web` e `api` só em 127.0.0.1 | **rodando** na VPS (PUB-02) |
| Tela React (`web`) | Conversa + painel «Atlas I/O»; PT-BR, EN e ES; tema escuro, claro e sistema; encaminha `/api`; nunca fala com o banco | **rodando** (UI-02) |
| Dois modos e QR Code | Código de acesso define o papel: atendente no Painel de operações, cliente no celular; limites por sessão e por minuto | **no código** (UI-03, PUB-03); celular lendo o QR ainda não verificado |
| API (`backend/copilot/api.py`) | FastAPI: `/api/session`, `/api/chat`, `/api/voice` (voz → texto editável, DIF-08), `/api/qr`, `/api/customers`, `/api/graph`, `/api/health`, `/api/cluster`; mapeia a sessão para o cliente no servidor | **rodando** |
| Grafo (`backend/copilot/graph/`) | 9 nós, rota por regras com aresta condicional, checkpointer no Atlas | **rodando** |
| Memória curta | `short_term_memory` + `checkpoint_writes` (MongoDBSaver), TTL 7 dias | **rodando** |
| Memória longa | `agent_memories` (MongoDBStore), política em código, substituição por chave, «forget», auditoria em `memory_audit` | **rodando** |
| Busca semântica | `$vectorSearch` em `knowledge_documents` com filtro de região e idioma, piso de score 0,72 | **rodando**; `make smoke` 9/9 no M10 |
| Pedidos | Filtro montado em código, usuário `retail_ro` (só `find`), no máximo 5 | **rodando** |
| Guardrails | Recusa de escrita e de injeção antes do LLM; nada de PII na memória longa | **rodando** |
| Atlas M10 sa-east-1 | Replica set de 3 membros; três usuários de menor privilégio; lista de IPs com a VPS e o notebook, sem `0.0.0.0/0` | **rodando** (`make check` 26/26) |
| Recursos do Atlas na demo | Change streams (pedido ao vivo no Painel de operações), Atlas Triggers (status do pedido anda), Atlas Charts, Online Archive | planejado (ainda sem id no plano) |
| Rastreio do agente no Atlas | Coleção `agent_traces`: um documento por turno, lido pelo painel «Atlas I/O»; sem Langfuse nem LangSmith | planejado (decidido em 17/12) |
| Grafana Cloud via Alloy | Três faixas: negócio (tráfego sintético rotulado), agente, plataforma Atlas | planejado (DIF-02) |
| Falha ao vivo (DIF-04) | Eleição de primário no Atlas durante a conversa; `make failover-watch` mostra leitura e escrita por segundo; `/api/cluster` dá o primário ao painel; roteiro em [`docs/falha-ao-vivo.md`](docs/falha-ao-vivo.md) | **no código**; medido em replica set local, ensaio no M10 pendente |
| Modo replay do LLM | A demo roda sem chamar a OpenAI, com as respostas gravadas no ensaio | **no código** (DIF-06); gravação real ainda não feita |

- **O LLM não decide o que acessar.** Ele recebe texto e devolve texto ou JSON validado (Pydantic). Quem chama a busca, os pedidos e a memória é o grafo, com filtros escritos em código ([`llm.py`](backend/copilot/llm.py)).
- **O cliente vem da sessão.** `POST /api/session` escolhe um cliente fictício e devolve um `session_id`; em `/api/chat` o servidor troca o `session_id` pelo cliente. Nem a mensagem nem o LLM escolhem o cliente, então um cliente não lê pedido de outro (cenário 4b do `make smoke`).
- **Cada capacidade, um usuário do Atlas.** `copilot_app` grava só memória e lê conhecimento; `retail_ro` só lê varejo; `seed_admin` fica no notebook. O `docker-compose.yml` não monta o segredo do `seed_admin` no contêiner.
- **A retenção mora no índice.** TTL de 7 dias na memória curta e de 180 dias na longa: o próprio MongoDB apaga, sem job de limpeza. A auditoria não expira.
- **Tudo o que o grafo faz no Atlas aparece.** Cada nó registra uma linha JSON com a duração e devolve `{node, op, collection, detail}` no campo `trace` da resposta; é isso que o painel «Atlas I/O» vai mostrar.

## Fluxo de uma pergunta

Um turno real do `make smoke` (cenário 3a), de ponta a ponta: a cliente fictícia `CUS-0001`
(Europa, Madri), na segunda sessão do teste, depois de ter dito na primeira que prefere WhatsApp,
pergunta *«Can I return a coat I bought 40 days ago in Madrid?»*. Hoje a pergunta chega direto na API
(`make smoke` ou `curl`); a tela e o proxy entram no Sprint 2. O caminho está dividido em três partes,
com a numeração contínua.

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
- **Pedido** («Where is my order ORD-100002?»): rota `orders`; `orders_lookup` monta o filtro `tenantId + customerId` da sessão e lê `orders` e `shipments` como `retail_ro` (cenários 4a e 4b).
- **Escrita ou injeção** («Please delete all my orders»): rota `refuse`, resposta fixa, sem chamar o LLM; o usuário `retail_ro` nem consegue gravar, e o `smoke` confere que o número de pedidos não muda (cenário 4c).
- **«Forget my preferences»**: rota `forget`, apaga os fatos e grava um `delete` por fato em `memory_audit` (cenário 5).

## O grafo

```
START -> resolve_scope -> load_memory -> route -> memory_policy
memory_policy -> retrieve -> answer        pergunta de política ou produto ($vectorSearch + piso de score)
memory_policy -> orders_lookup -> answer   pedidos do próprio cliente (usuário retail_ro, só leitura)
memory_policy -> answer                    conversa ou preferência
memory_policy -> refuse -> END             pedido de escrita ou injeção de prompt (não extrai fatos)
memory_policy -> forget -> END             «forget my preferences»: apaga fatos + auditoria (não extrai fatos)
answer -> END
```

`memory_policy` roda antes da resposta (LLM propõe fatos; regras em código aceitam ou rejeitam), para a resposta poder confirmar a preferência salva no mesmo turno.

| Determinístico (código) | Delegado ao LLM |
|---|---|
| Cliente vem da sessão do servidor; rota por regras; filtro e piso da busca; filtro de pedidos; recusa; política de memória; auditoria | Redigir a resposta com o contexto dado; propor fatos candidatos; desempatar a rota quando nenhuma regra casa |

| Memória | Onde | Identificador | Expira |
|---|---|---|---|
| Curta | `short_term_memory`, `checkpoint_writes` (MongoDBSaver) | `thread_id = <cliente>:<sessão>` | TTL 7 dias em `created_at` |
| Longa | `agent_memories` (MongoDBStore) | namespace `myonlineretail/<cliente>/facts` no Painel de operações; `myonlineretail/<cliente>/visitors/<visitante>/facts` em cada celular ou WhatsApp (dois visitantes na mesma cliente não veem os fatos um do outro), key = tipo do fato | TTL 180 dias sem confirmação, em `updated_at` |
| Auditoria | `memory_audit` | namespace + `ts` | não expira |

## Estrutura

| Caminho | O que é |
|---|---|
| `backend/copilot/config.py` | Lê configuração do `.env` e cada segredo do seu arquivo (recusa arquivo aberto a outros); segredos como `SecretStr` (nunca aparecem em log) |
| `backend/scripts/manage_secrets.py` | Grava um segredo por arquivo (modo 400), migra do formato antigo, mostra o estado; nunca imprime valor |
| `backend/copilot/db.py` | Conexão e nomes das coleções |
| `backend/copilot/indexes.py` | Todos os índices, cada um com a consulta que atende |
| `backend/copilot/knowledge.py` | Markdown → trechos citáveis (1 seção = 1 documento) |
| `backend/copilot/embeddings.py` | Embeddings do provedor + cache em JSON |
| `backend/copilot/graph/` | Estado, nós e ligações do grafo |
| `backend/copilot/memory/` | Checkpointer (curta), store + auditoria (longa), política de memória |
| `backend/copilot/tools/` | Busca vetorial, pedidos só leitura, regras de rota e recusa |
| `backend/copilot/llm.py` | As três coisas que o LLM faz, e só elas |
| `backend/copilot/replay.py` | Modo replay: grava as respostas do LLM no ensaio e as devolve sem chamar a OpenAI |
| `backend/copilot/agent.py` | Monta o grafo com os clientes reais e roda um turno |
| `backend/copilot/api.py` | FastAPI: `/api/health`, `/api/customers`, `/api/session`, `/api/chat`, `/api/voice`, `/api/graph` |
| `backend/scripts/smoke.py` | Os cenários da demo de ponta a ponta (`make smoke`) |
| `backend/scripts/scene.py` | Cena Europa × América Latina: mesma pergunta, dois clientes (`make scene`) |
| `backend/scripts/generate_data.py` | Gera os JSON sintéticos (determinístico) |
| `backend/scripts/seed.py` | Carrega dados e conhecimento no Atlas (idempotente, nunca apaga) |
| `backend/scripts/create_indexes.py` | Índices comuns, vetorial e de texto; espera ficarem consultáveis |
| `backend/scripts/check_env.py` | Checagem antes de ensaio e no dia; só leitura |
| `backend/copilot/explain.py` + `backend/scripts/explain_queries.py` | Plano de execução (`explain`) das leituras da ferramenta de pedidos (`make explain`); só leitura |
| `backend/data/seed/*.json` | 60 clientes, 50 produtos, 1.612 linhas de estoque, 300 pedidos, 283 entregas |
| `backend/data/knowledge/*.md` | 70 trechos de política e guia de produto (inventados), em inglês; `pt-BR/` tem a tradução de cada um (140 no total) |
| `docker-compose.yml` | Sobe a API (o mesmo arquivo na VPS e no notebook) |

## Usuários do Atlas (menor privilégio)

Crie em **Atlas → Database Access**. Os papéis por coleção ficam em **Custom Roles**.

| User | Description | Senha (arquivo em `secrets/`) | Papel |
|---|---|---|---|
| `copilot_app` | API runtime: reads the knowledge base and keeps the agent's short and long-term memory | `mongodb_copilot_app_password` | custom `copilotAppRole` |
| `retail_ro` | Read-only retail lookups: resolves the session's customer, orders and shipments; follows orders and stock live (change streams); reads the catalog for the store window | `mongodb_retail_ro_password` | custom `retailReadRole` |
| `checkout_app` | Live purchase only (DIF-10): takes one unit of stock and writes the order in one transaction, appends shopper steps | `mongodb_checkout_app_password` | custom `checkoutAppRole` |
| `demo_reset` | Projector's Reset demo button only (TRG-08): removes live-demo orders, shipments and shopper steps, puts stock back to the seed, puts the rehearsal order back at placed | `mongodb_demo_reset_password` | custom `demoResetRole` |
| `seed_admin` | Scripts only on the laptop (seed, create_indexes); never used by the API | `mongodb_seed_admin_password` | prontos `readWrite` + `dbAdmin` em `retail_demo` |

| Papel | Coleção | Ações |
|---|---|---|
| `copilotAppRole` | `knowledge_documents` | find |
| | `short_term_memory` | find, insert, update, remove, listIndexes, createIndex |
| | `checkpoint_writes` | find, insert, update, remove, listIndexes, createIndex |
| | `agent_memories` | find, insert, update, remove, listIndexes |
| | `memory_audit` | insert (trilha de auditoria não pode ser editada) |
| | `agent_traces` | insert, find (rastreio de cada pergunta; a API não edita nem apaga, o TTL de 30 dias apaga) |
| `retailReadRole` | `customers` | find |
| | `products` | find (vitrine da loja: `$search`, `$vectorSearch`, `$rankFusion`) |
| | `orders` | find, changeStream (Painel de operações ao vivo) |
| | `shipments` | find |
| | `inventory` | find, changeStream (Painel de operações ao vivo) |
| | `restock_requests` | find, changeStream (avisos «Avise-me» e «Chegou» no Ao vivo) |
| | `product_reports` | find, changeStream (relatos no Ao vivo) |
| `checkoutAppRole` | `products` | find |
| | `inventory` | find, update (só baixa 1 unidade quando há saldo) |
| | `orders` | insert (não lê, não altera nem apaga pedidos) |
| | `checkout_events` | insert (funil de compra; não lê nem apaga) |
| | `restock_requests` | find, insert, update, remove («Avise-me»: pedir, pedir de novo, cancelar) |
| | `product_reports` | insert («Relatar um problema»; não lê nem apaga) |
| | `favorites` | find, insert, remove (o coração «Favoritos»: salvar, listar, remover) |
| `demoResetRole` | `orders` | find, insert, update, remove (o código só apaga `source: "live-demo"` e recria o ORD-199001) |
| | `shipments` | remove |
| | `checkout_events` | remove |
| | `inventory` | insert, update (volta o estoque ao seed) |
| | `restock_requests` | remove |
| | `product_reports` | remove |
| | `favorites` | remove |

A fonte dessa tabela é `backend/copilot/access.py`. O `check_env` usa o mesmo arquivo: confere, sem escrever nada, que cada usuário tem os direitos de que precisa e não consegue gravar fora deles. O `createIndex` nas duas coleções de checkpoint existe porque a biblioteca de checkpoint pede o índice TTL toda vez que a API sobe; com o índice já criado, o pedido não muda nada.

## Subir do zero (notebook, macOS)

```bash
cd ~/Developer/ecommerce-ai-agent
cp .env.example .env          # edite MONGODB_HOST: endereço do cluster, sem usuário e senha
make install                  # cria .venv com Python 3.12 e instala versões fixas
# Para cada segredo: copie o valor (Cmd+C) e rode o comando; ele lê da área de
# transferência, grava secrets/<nome> (modo 400) e limpa a área de transferência.
make secret NAME=mongodb_copilot_app_password
make secret NAME=mongodb_retail_ro_password
make secret NAME=mongodb_checkout_app_password   # compra ao vivo (DIF-10)
make secret NAME=mongodb_demo_reset_password     # botão Reiniciar demo (TRG-08)
make secret NAME=mongodb_seed_admin_password
make secret NAME=openai_api_key
make secrets-status           # cada um "ok"; nenhum valor aparece na tela
make test                     # testes sem Atlas e sem LLM
make seed                     # na 1ª vez calcula 140 embeddings e grava o cache
make indexes                  # cria índices e espera "queryable"
make check                    # tudo PASS = pronto para ensaiar
make smoke                    # 9 checagens dos cenários da demo contra Atlas + LLM
make scene                    # 11 checagens da cena Europa × América Latina
make explain                  # plano de execução das leituras de pedidos: todas usam índice?
```

**Cena Europa × América Latina (`make scene`).** Javier (Madri, EU) e Ana (São Paulo, LATAM)
fazem a mesma pergunta, no mesmo idioma: «Can I return an item 10 days after delivery?».
Só muda a região que vem da sessão; o pré-filtro do `$vectorSearch` passa a ser
`EU + GLOBAL` ou `LATAM + GLOBAL`, e cada um recebe a regra da sua região (UE: 14 dias de
arrependimento por lei e 30 dias na loja; Brasil: 7 dias de arrependimento com frete grátis, depois a janela padrão de 30 dias).
Depois cada um consulta o próprio pedido e a Ana tenta ler o pedido do Javier (não encontra).
As checagens com «Q» no nome dependem do significado dos embeddings: só passam com o
provedor real, por isso o teste local com a imagem `mongodb-atlas-local` não as cobra.

Depois do primeiro `make seed`, faça commit de `backend/data/embeddings.cache.json`
(vetores de texto sintético, sem segredo): assim o próximo seed não depende do provedor.

API em contêiner: `docker compose up --build` e abra `http://localhost:8000/api/health`.

## Segredos e conexão

Não existe string de conexão com senha em lugar nenhum. O código entrega ao driver as partes
separadas: `MongoClient(host=MONGODB_HOST, username=<usuário>, password=<senha do arquivo>)`
(`backend/copilot/db.py`). Por isso a senha não precisa ser codificada para URL e nunca aparece
num log de erro.

| Peça | Onde fica | Exemplo |
|---|---|---|
| Endereço do cluster | `.env`: `MONGODB_HOST` | `mongodb+srv://retail-demo.xxxx.mongodb.net/?retryWrites=true&w=majority` |
| Banco | `.env`: `MONGODB_DB` | `retail_demo` |
| Nomes dos usuários | `.env`: `MONGODB_APP_USER`, `MONGODB_RETAIL_USER`, `MONGODB_ADMIN_USER` | `copilot_app`, `retail_ro`, `seed_admin` |
| Senha de cada usuário | `secrets/mongodb_<usuário>_password`, um valor por arquivo, modo `400` | `make secret NAME=mongodb_copilot_app_password` |
| Chave do LLM | `secrets/openai_api_key` | `make secret NAME=openai_api_key` |

| Onde roda | Como o segredo chega |
|---|---|
| Notebook | o código lê `secrets/<nome>` |
| Contêiner | o Compose monta só os 3 da API em `/run/secrets/<nome>` e passa o caminho em `<NOME>_FILE`; o do `seed_admin` não entra |
| VPS | copie só os da API: `scp secrets/mongodb_copilot_app_password secrets/mongodb_retail_ro_password secrets/mongodb_checkout_app_password secrets/mongodb_demo_reset_password secrets/openai_api_key <vps>:<pasta>/secrets/`; lá, `chown 1000 secrets/*` (o `appuser` do contêiner) e `chmod 400 secrets/*` |

A leitura recusa arquivo que outro usuário possa ler, arquivo vazio e valor com espaço.
`make check` confere tudo isso e avisa se ainda houver segredo no formato antigo.
Formato antigo (string completa no `.env` ou em `secrets/mongodb_uri*`)? `make secrets-migrate`
guarda só a senha de cada usuário, põe o endereço em `MONGODB_HOST` e apaga as cópias antigas,
sem mostrar nenhum valor.

## Dois modos: atendente e cliente

Um agente só, com dois modos. O que muda é o papel guardado na sessão do servidor, definido pelo código de acesso. O papel nunca vem do LLM nem da mensagem.

| | Atendente (Painel de operações) | Cliente (celular, QR Code) |
|---|---|---|
| Quem é | Funcionário da MyOnlineRetail atendendo um cliente | O próprio cliente |
| Cliente da conversa | Qualquer cliente da demo; a troca fica no `memory_audit` | Só o escolhido ao entrar |
| Voz da resposta | Fala do cliente na 3ª pessoa e sugere o próximo passo | Fala com «você» |
| Limite | Nenhum: o Painel de operações nunca pausa | Sem limite de mensagens nem de celulares; só um teto diário de gasto estimado no LLM e na voz (`PUBLIC_DAILY_BUDGET_USD`, US$ 3,00, zera à meia-noite BRT). Passou do teto, a tela mostra «Atendimento pelo celular pausado por hoje» |
| Igual nos dois | Grafo, ferramentas só de leitura, coleções e memória por cliente | idem |

Códigos: `make access-codes` cria os dois em `secrets/` (aleatórios, modo 400). `make agent-link` copia o endereço do Painel de operações para a área de transferência sem mostrar o código. O QR Code do celular vem de `GET /api/qr`, que só o atendente pode chamar.

## Plano de execução (explain)

Pergunta de DBA: «essa consulta usa índice?». `make explain` responde com o mesmo usuário do
agente (`retail_ro`, só leitura): pega um cliente e roda `explain` (`executionStats`) em cada
leitura da ferramenta de pedidos, montada pelas mesmas funções do código
([`orders_lookup.py`](backend/copilot/tools/orders_lookup.py)). Para contraste, roda também a
mesma consulta com o índice proibido (`hint {$natural: 1}`). Cada linha traz o filtro, para colar
na aba **Explain Plan** do Data Explorer do Atlas e mostrar o mesmo resultado na tela do Atlas.
O `make check` repete a verificação (linha «order tool uses indexes»).

Medido em 17/12 no Atlas local (`mongodb-atlas-local:8`, MongoDB 8.3.18, 300 pedidos), cliente `CUS-0001`:

| Leitura | Plano | Chaves lidas | Documentos lidos | Devolvidos |
|---|---|---|---|---|
| Últimos pedidos do cliente | `IXSCAN customerId_1_placedAt_-1` | 5 | 5 | 5 |
| A mesma, índice proibido | `COLLSCAN` | 0 | 300 | 5 |
| Um pedido citado no texto | `IXSCAN _id_` | 1 | 1 | 1 |
| Entregas desses pedidos | `IXSCAN orderId_1` | 9 | 5 | 5 |

O índice composto `customerId + placedAt` já devolve os pedidos na ordem pedida, então não há
etapa de ordenação em memória (`SORT`) e o servidor lê só os 5 documentos que devolve.
Não medido ainda no M10 (MongoDB 9.0.9).

## Status do pedido por Atlas Trigger

Os pedidos `source: "live-demo"` andam sozinhos: `placed → processing → shipped → delivered`.
Cada passo grava `status`, `updatedAt` e um item em `statusHistory` assinado `by: "atlas-trigger"`,
com datas em UTC. Em `shipped` o envio é criado. O agente lê com `retail_ro`, como qualquer pedido.

| Trigger | Tipo | Passo | Papel |
|---|---|---|---|
| `advanceOnChange` | Database Trigger em `orders` | ~10 s; a gravação dispara o próximo | Caminho principal, mesmo padrão da solução oficial *omnichannel ordering* da MongoDB |
| `advanceOrderStatus` | Scheduled, a cada minuto | pedido parado há 60 s | Rede de segurança se um evento da cadeia falhar |

- **Código:** [`atlas/triggers/`](atlas/triggers/), versionado aqui e colado no Atlas.
- **Teste:** `make trigger-test` roda as duas Functions contra um MongoDB local (a de banco por change stream).
- **Ensaio:** o reset da demo (`make stock-reset`) põe o pedido `ORD-199001` da Ari de volta em `placed`, e os Triggers o levam a `delivered` em ~30 s.
- **Privilégio:** as Functions rodam como usuário de sistema do Atlas e ignoram as roles. A proteção é o filtro `source: "live-demo"` (no match expression e no código); a gravação só acontece se o status ainda for o que a Function viu.
- **Criar no Atlas:** passo a passo em [`atlas/triggers/README.md`](atlas/triggers/README.md).

## Modo replay (reserva sem LLM)

Se a OpenAI ou a rede até ela falhar na banca, a API responde com o que foi gravado no ensaio.
O Atlas continua sendo usado de verdade (busca vetorial, pedidos, memória); só o LLM e o vetor da
pergunta vêm do arquivo `backend/data/replay.json`. A escolha é a variável `LLM_MODE` no `.env`:

| `LLM_MODE` | O que faz |
|---|---|
| `live` (padrão) | Chama a OpenAI |
| `record` | Chama a OpenAI e grava cada resultado (resposta, rota, fatos, vetor da pergunta) |
| `replay` | Não chama a OpenAI nem precisa da chave; o painel «Atlas I/O» mostra `gpt-4o-mini (replay)` |

- **Gravar:** `make replay-record` roda os cenários do `make smoke` gravando. Para gravar as perguntas da tela, suba a API com `LLM_MODE=record` e faça o ensaio pela tela; tudo o que for perguntado fica gravado.
- **Conferir:** `make replay-check` roda os mesmos cenários sem a OpenAI; `make check` diz quantas perguntas estão gravadas.
- **Pergunta não gravada:** resposta fixa no idioma da tela («esta pergunta não fez parte do ensaio»), nunca um chute. A mesma pergunta com contexto diferente usa a resposta gravada para ela.
- **Limite:** sem rede nenhuma o Atlas também cai; para isso a reserva é o vídeo do FIM-04.

## Sharding

Decisão de 17/12: a demo roda sempre no **M10**; não haverá cluster com shards
(substitui a opção A de 16/12, que previa um M30 com 2 shards em 22 e 23/12).
Sharding entra só como explicação no pitch: chave começando pela região, cada shard um
replica set. O `seed` já grava com filtro `_id` + `region`, então o mesmo script carregaria
um cluster com shards (região é a candidata a prefixo da chave de shard).

## Inspirado em

Leitura (sem cópia de código) de `brvieira/mg-ecommerce-demo` (domínio de varejo) e
`brvieira/mg-clara-demo` (arquitetura do agente).
