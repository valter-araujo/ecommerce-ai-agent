# Retail Operations Copilot (MyOnlineRetail)

Demo técnica do MongoDB SA Challenge: agente LangGraph com memória curta e longa
no MongoDB Atlas, busca semântica com Atlas Vector Search e consulta de pedidos só
de leitura, para o varejista fictício **MyOnlineRetail**. Todos os dados são sintéticos.

> Estado: **Sprint 1** (agente: grafo, memória curta e longa, busca vetorial, pedidos, guardrails, smoke).
> Tela React, publicação na VPS, QR Code e observabilidade vêm nos próximos sprints.

## O grafo

```
START -> resolve_scope -> load_memory -> route
route -> retrieve -> answer        pergunta de política ou produto ($vectorSearch + piso de score)
route -> orders_lookup -> answer   pedidos do próprio cliente (usuário orders_ro, só leitura)
route -> answer                    conversa ou preferência
route -> refuse -> END             pedido de escrita ou injeção de prompt
route -> forget -> END             «forget my preferences»: apaga fatos + auditoria
answer -> memory_policy -> END     LLM propõe fatos; regras em código aceitam ou rejeitam
```

| Determinístico (código) | Delegado ao LLM |
|---|---|
| Cliente vem da sessão do servidor; rota por regras; filtro e piso da busca; filtro de pedidos; recusa; política de memória; auditoria | Redigir a resposta com o contexto dado; propor fatos candidatos; desempatar a rota quando nenhuma regra casa |

| Memória | Onde | Identificador | Expira |
|---|---|---|---|
| Curta | `short_term_memory`, `checkpoint_writes` (MongoDBSaver) | `thread_id = <cliente>:<sessão>` | TTL 7 dias em `created_at` |
| Longa | `agent_memories` (MongoDBStore) | namespace `myonlineretail/<cliente>/facts`, key = tipo do fato | TTL 180 dias sem confirmação, em `updated_at` |
| Auditoria | `memory_audit` | namespace + `ts` | não expira |

## Arquitetura (alvo)

```
Navegador ──HTTPS──> proxy ──/──────> React (só tela)          [etapa da interface]
                           └─/api──> FastAPI + LangGraph ──> MongoDB Atlas
```

O front-end nunca fala com o banco. Só a API fala com o Atlas, com o usuário de menor privilégio.

## Estrutura

| Caminho | O que é |
|---|---|
| `backend/copilot/config.py` | Lê o `.env`; segredos como `SecretStr` (nunca aparecem em log) |
| `backend/copilot/db.py` | Conexão e nomes das coleções |
| `backend/copilot/indexes.py` | Todos os índices, cada um com a consulta que atende |
| `backend/copilot/knowledge.py` | Markdown → trechos citáveis (1 seção = 1 documento) |
| `backend/copilot/embeddings.py` | Embeddings do provedor + cache em JSON |
| `backend/copilot/graph/` | Estado, nós e ligações do grafo |
| `backend/copilot/memory/` | Checkpointer (curta), store + auditoria (longa), política de memória |
| `backend/copilot/tools/` | Busca vetorial, pedidos só leitura, regras de rota e recusa |
| `backend/copilot/llm.py` | As três coisas que o LLM faz, e só elas |
| `backend/copilot/agent.py` | Monta o grafo com os clientes reais e roda um turno |
| `backend/copilot/api.py` | FastAPI: `/api/health`, `/api/customers`, `/api/session`, `/api/chat`, `/api/graph` |
| `backend/scripts/smoke.py` | Os cenários da demo de ponta a ponta (`make smoke`) |
| `backend/scripts/generate_data.py` | Gera os JSON sintéticos (determinístico) |
| `backend/scripts/seed.py` | Carrega dados e conhecimento no Atlas (idempotente, nunca apaga) |
| `backend/scripts/create_indexes.py` | Índices comuns, vetorial e de texto; espera ficarem consultáveis |
| `backend/scripts/check_env.py` | Checagem antes de ensaio e no dia; só leitura |
| `backend/data/seed/*.json` | 60 clientes, 50 produtos, 1.612 linhas de estoque, 300 pedidos, 283 entregas |
| `backend/data/knowledge/*.md` | 28 trechos de política e guia de produto (inventados) |
| `docker-compose.yml` | Sobe a API (o mesmo arquivo na VPS e no notebook) |

## Usuários do Atlas (menor privilégio)

Crie em **Atlas → Database Access**. Os papéis por coleção ficam em **Custom Roles**.

| Usuário | Onde é usado | Permissões no banco `retail_demo` |
|---|---|---|
| `copilot_app` | API (`MONGODB_URI`) | `find` em `knowledge_documents`; `find`, `insert`, `update`, `remove`, `createIndex`, `listIndexes` nas coleções de memória (`short_term_memory`, `checkpoint_writes`, `agent_memories`, `memory_audit`) |
| `orders_ro` | Ferramenta de pedidos (`MONGODB_URI_ORDERS_RO`) | só `find` em `orders`, `shipments`, `customers`, `products`, `inventory` |
| `seed_admin` | Só scripts no notebook (`MONGODB_URI_ADMIN`) | papéis prontos `readWrite@retail_demo` e `dbAdmin@retail_demo` |

O `check_env` confere, sem escrever nada, que `copilot_app` e `orders_ro` não conseguem gravar dados de varejo.

## Subir do zero (notebook, macOS)

```bash
cd ~/Developer/ecommerce-ai-agent
cp .env.example .env          # preencha as variáveis no editor; nunca no chat
make install                  # cria .venv com Python 3.12 e instala versões fixas
make test                     # testes sem Atlas e sem LLM
make seed                     # na 1ª vez calcula 28 embeddings e grava o cache
make indexes                  # cria índices e espera "queryable"
make check                    # tudo PASS = pronto para ensaiar
make smoke                    # 9 checagens dos cenários da demo contra Atlas + LLM
```

Depois do primeiro `make seed`, faça commit de `backend/data/embeddings.cache.json`
(vetores de texto sintético, sem segredo): assim o próximo seed não depende do provedor.

API em contêiner: `docker compose up --build` e abra `http://localhost:8000/api/health`.

## Sharding

Decisão de 16/12 (opção A): o app roda no **M10** a semana toda; um segundo cluster
**M30 com 2 shards** existe só em 22 e 23/12 para o passeio no Atlas. O agente não depende dele.
O `seed` grava com filtro `_id` + `region`, então o mesmo script carrega também o cluster
com shards (região é a candidata a prefixo da chave de shard).

## Inspirado em

Leitura (sem cópia de código) de `brvieira/mg-ecommerce-demo` (domínio de varejo) e
`brvieira/mg-clara-demo` (arquitetura do agente).
