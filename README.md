<picture>
  <source media="(prefers-color-scheme: dark)" srcset="brand/myonlineretail-on-dark.svg">
  <img alt="MyOnlineRetail" src="brand/myonlineretail-on-light.svg" height="48">
</picture>

# Retail Operations Copilot (MyOnlineRetail)

Loja on-line da varejista fictícia **MyOnlineRetail** com um agente LangGraph que usa o MongoDB Atlas
para tudo: busca por palavras e por sentido (Atlas Search e Atlas Vector Search), memória curta e longa
do agente, pedidos e estoque ao vivo. Todos os dados são sintéticos.

[Estado](#estado) · [Telas](#telas) · [Loja](#a-loja) · [Arquitetura](#arquitetura) · [Agente](#como-o-agente-decide) · [Atlas](#mongodb-atlas) · [Vector Search](#onde-o-atlas-vector-search-é-usado) · [Sharding](#arquitetura-sugerida-com-sharding-não-implementada) · [Segredos](#segredos) · [Comandos](#comandos) · [VPS](#publicação-na-vps) · [Testes](#testes) · [Documentação](#documentação)

## Estado

Marcas: **[M]** medido · **[I]** inferido do código · **[N]** não verificado.

| O quê | Estado |
|---|---|
| Loja, Mira, WhatsApp simulado, Painel de operações | [M] no ar na VPS, `/api/health` ok |
| Atlas | [M] um cluster **M10** (AWS sa-east-1, MongoDB 9.0, replica set de 3 membros); `make check` 42/42 |
| Agente | [M] `make smoke` 9/9 no M10 |
| Testes | [M] `make test`: 467 passam, 38 pulados |
| Grafana Cloud | [M] três faixas (negócio, agente, plataforma Atlas) pelo Grafana Alloy |
| WhatsApp real | [I] código pronto, desligado ([`docs/whatsapp.md`](docs/whatsapp.md)) |
| Modo replay | [M] 6 respostas gravadas; [N] cobertura das perguntas da loja |
| Celulares reais (iPhone, Android) | [N] |
| Diagrama de arquitetura | Ainda não mostra a loja nem o WhatsApp simulado |

## Telas

Todas saem do mesmo front-end React (`frontend/`), falam só com a API e abrem com um código de acesso,
que sai da barra de endereço na primeira visita e fica guardado no navegador.

| Endereço | Quem usa | O que mostra |
|---|---|---|
| `/loja` | Cliente | Vitrine, busca, produto, carrinho, Mira, WhatsApp simulado, Minha conta |
| `/` com o código de cliente | Celular (QR Code) | Escolhe um cliente fictício e conversa com o agente |
| `/?mode=agent` com o código de atendente | Painel de operações (projetor) | Atendente servindo um cliente, «Atlas I/O», «Ao vivo», caminho da resposta, QR Code, Reiniciar demo |
| `/insights` | Atendente | Painéis do Atlas Charts (loja e rastreio do agente) dentro da moldura da marca |

Os links saem sem mostrar o código: `make store-link`, `make customer-link`, `make agent-link` (copiam
para a área de transferência). Idiomas pt-BR, en e es; tema escuro, claro ou do sistema. O visitante vê
a loja em inglês; um cliente que entra vê no idioma do seu país.

## A loja

| Peça | Como funciona | Atlas |
|---|---|---|
| Busca **Exata** | Acha as palavras digitadas, mesmo com um erro de digitação | `$search` (Atlas Search, `fuzzy maxEdits 1`) em `products` |
| Busca **Inteligente** | Entende o sentido: «casaco para chuva» acha jaqueta impermeável | `$vectorSearch` em `products` |
| Busca **Combinada** | Junta as duas listas e põe primeiro o que vai bem nas duas; a faixa diz quantos cada busca achou e quantos aparecem nas duas | `$rankFusion`; no «Modo demo: mostrar o porquê» também `$scoreFusion` (Combinar por Posição ou Nota) |
| Por que este resultado? | Só no modo demo (`?demo=1`): posição de cada produto em cada busca | `scoreDetails` |
| **Mira** | Assistente da loja: dúvidas de política, produto e pedido, com o mesmo agente do Painel de operações; microfone (voz vira texto editável) | memória curta e longa, `$vectorSearch` na base de conhecimento |
| WhatsApp simulado | Mesmo agente, resposta no formato do WhatsApp, numa moldura de celular; nada sai da tela | `agent_traces.channel = whatsapp_sim` |
| Compra | Baixa 1 unidade e grava o pedido numa transação; o pedido aparece no «Ao vivo» e anda sozinho por Atlas Triggers | `checkout_app`, change streams, Triggers |
| Avise-me e Relatar problema | Pedido de reposição e relato de defeito, também no «Ao vivo» | `restock_requests`, `product_reports` |
| Favoritos | O coração no produto; lista em «Minha conta» | `favorites` |
| Minha conta | Uma tela por seção; «Meus pedidos» e «Devoluções e Pedidos» são a mesma; as preferências que a Mira guardou podem ser apagadas (fica na auditoria) | `agent_memories`, `memory_audit` |

**Por que «Mira».** O nome vem do verbo *mirar*: apontar para o que o cliente quis dizer, mesmo quando
ele não usa as palavras exatas do catálogo. É o que a busca por sentido faz.

Preços por região e moeda: [`docs/precos-por-regiao.md`](docs/precos-por-regiao.md).

## Arquitetura

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/architecture-dark.svg">
  <img alt="Arquitetura do Retail Operations Copilot" src="docs/assets/architecture-light.svg">
</picture>

Desenho em inglês, gerado por
[`docs/tools/build_architecture.py`](docs/tools/build_architecture.py). Cheio = rodando, tracejado = planejado.

Três regras:

- **O navegador só fala com a API, e só a API fala com o Atlas.** Na VPS, o Caddy é a única entrada pública (HTTPS 443); `web` e `api` ficam em 127.0.0.1.
- **O LLM não decide o que acessar.** O agente chama a busca, os pedidos e a memória com filtros escritos em código; o LLM só redige a resposta, propõe fatos e desempata a rota ([`llm.py`](backend/copilot/llm.py)).
- **O cliente vem da sessão do servidor.** Nem a mensagem nem o LLM escolhem o cliente; um cliente não lê pedido de outro (cenário 4b do `make smoke`).

**Mapa funcional de capacidades:** os 13 domínios de um e-commerce e o que a demo cobre (10 capacidades inteiras e 18 em parte, de 74), em [`docs/arquitetura/`](docs/arquitetura/).

## Como o agente decide

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/agent-flow-dark.svg">
  <img alt="Como o agente decide: passos de uma pergunta" src="docs/assets/agent-flow-light.svg">
</picture>

Cada pergunta passa pelos mesmos passos. Só `route`, `memory_policy` e `answer` chamam o LLM (selo LLM);
o resto é código. A linha que anda mostra o caminho de uma pergunta sobre devolução.

`memory_policy` roda antes da resposta (LLM propõe fatos; regras em código aceitam ou rejeitam), para a resposta poder confirmar a preferência salva no mesmo turno.

| Determinístico (código) | Delegado ao LLM |
|---|---|
| Cliente vem da sessão do servidor; rota por regras; filtro e piso da busca; filtro de pedidos; recusa; política de memória; auditoria | Redigir a resposta com o contexto dado; propor fatos candidatos; desempatar a rota quando nenhuma regra casa |

### Memória curta e longa

Tudo no MongoDB Atlas, banco `retail_demo`, gravado pelo usuário `copilot_app`. Quem apaga o que expirou
é o próprio MongoDB, pelo índice TTL ([`indexes.py`](backend/copilot/indexes.py)); não há job de limpeza.

| Coleção | O que guarda | Quem escreve | Chave | TTL |
|---|---|---|---|---|
| `short_term_memory` | Estado da conversa (checkpoint) a cada passo | `langgraph-checkpoint-mongodb` 0.5.1 (`MongoDBSaver`) | `thread_id = <cliente>:<sessão>` | 7 dias, em `created_at` |
| `checkpoint_writes` | Gravações pendentes de cada checkpoint | `langgraph-checkpoint-mongodb` 0.5.1 | idem | 7 dias, em `created_at` |
| `agent_memories` | Fatos do cliente (tamanho, canal preferido…), um por tipo, e os últimos assuntos perguntados (`recent_topics`, memória episódica); cada fato, assunto e registro de `memory_audit` guarda o `channel` de onde veio (`web` = loja, `whatsapp_sim`, e depois `website`, `whatsapp`, `app`) | `langgraph-store-mongodb` 0.4.1 (`MongoDBStore`), depois da política em código | `myonlineretail/<cliente>/facts` no Painel de operações; `…/visitors/<visitante>/facts` na loja, no celular e no WhatsApp | 180 dias sem confirmação, em `updated_at` |
| `memory_audit` | Cada fato gravado, trocado ou esquecido | código do agente (só `insert`) | namespace + `ts` | não expira |
| `agent_traces` | Um rastreio por pergunta (nós, tempos, coleções) | código do agente (só `insert`) | `sessionId` + `at` | 30 dias, em `at` |

Os prazos vêm do `.env` (`SHORT_TERM_TTL_DAYS`, `LONG_TERM_TTL_DAYS`, `TRACE_TTL_DAYS`), com esses padrões em
[`config.py`](backend/copilot/config.py). Versões fixas em [`requirements.txt`](backend/requirements.txt).

Passo a passo de uma pergunta, com o que é lido e gravado no Atlas: [`docs/fluxo-de-uma-pergunta.md`](docs/fluxo-de-uma-pergunta.md).

**Dois modos, um agente.** O código de acesso define o papel na sessão do servidor. O **atendente**
(Painel de operações) serve qualquer cliente da demo, fala dele na 3ª pessoa e nunca pausa. O **cliente**
(loja, celular, WhatsApp) só vê a si mesmo; o único limite é um teto diário de gasto estimado no LLM e na
voz (`PUBLIC_DAILY_BUDGET_USD`, US$ 3,00, zera à meia-noite BRT).

**Memória por visitante.** Na loja, no celular e no WhatsApp, cada visitante tem os próprios fatos dentro
do cliente que escolheu (`myonlineretail/<cliente>/visitors/<visitante>/facts`): dois visitantes na mesma
cliente não veem as preferências um do outro. O Painel de operações usa `myonlineretail/<cliente>/facts`.

**Rastreio.** Cada pergunta grava um documento em `agent_traces` (nós, tempos, coleções, canal; TTL de
30 dias), lido pelo «Atlas I/O» e pelo Atlas Charts ([`docs/charts-agent-traces.md`](docs/charts-agent-traces.md)).

## MongoDB Atlas

Um cluster **M10** em AWS sa-east-1, banco `retail_demo`, lista de IPs só com a VPS e o notebook (sem `0.0.0.0/0`).
Sem shards; a proposta para escalar está em [Arquitetura sugerida com sharding](#arquitetura-sugerida-com-sharding-não-implementada).

| Usuário | Para quê |
|---|---|
| `copilot_app` | API: lê a base de conhecimento, grava memória e rastreio |
| `retail_ro` | API: só lê clientes, produtos, pedidos, entregas e estoque (inclusive por change streams) |
| `checkout_app` | API: compra ao vivo, Avise-me e relatos |
| `demo_reset` | API: botão Reiniciar demo |
| `metrics_ro` | Grafana Alloy: estado do replica set e janela do oplog |
| `seed_admin` | Só scripts no notebook (`seed`, `indexes`, `validation`) e `rs.conf()` no mongosh; nunca vai para a VPS |

Papéis por coleção e ação: [`docs/atlas-usuarios.md`](docs/atlas-usuarios.md). A fonte é
[`backend/copilot/access.py`](backend/copilot/access.py); o `make check` confere, sem gravar nada, que cada
usuário tem o que precisa e não consegue gravar fora disso.

| Recurso do Atlas | Onde aparece | Detalhe |
|---|---|---|
| Atlas Search e Vector Search, `$rankFusion`, `$scoreFusion` | Busca da loja, base de conhecimento | `backend/copilot/store.py`, `tools/semantic_search.py` |
| Índices TTL | Memória curta 7 dias, longa 180 dias, rastreio 30 dias | `backend/copilot/indexes.py` |
| Change streams | Aba «Ao vivo» do Painel de operações | `backend/copilot/live.py` |
| Atlas Triggers | Pedido ao vivo anda `placed → processing → shipped → delivered` | [`atlas/triggers/README.md`](atlas/triggers/README.md) |
| Atlas Charts | `/insights` | [`docs/charts-agent-traces.md`](docs/charts-agent-traces.md) |
| `explain` | «Essa consulta usa índice?» | [`docs/plano-de-execucao.md`](docs/plano-de-execucao.md) |
| Eleição de primário | Falha ao vivo durante a conversa | [`docs/falha-ao-vivo.md`](docs/falha-ao-vivo.md) |

## Onde o Atlas Vector Search é usado

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/vector-search-dark.svg">
  <img alt="Onde o Atlas Vector Search é usado" src="docs/assets/vector-search-light.svg">
</picture>

| Uso | Estágio | Coleção · índice | Código | Estado |
|---|---|---|---|---|
| Busca Inteligente | `$vectorSearch` | `products` · `products_vector` | `vector_stage` em [`store.py`](backend/copilot/store.py) | [M] no ar |
| Busca Combinada | `$rankFusion` (palavras + sentido); no modo demo, `$scoreFusion` | `products` · `products_text` + `products_vector` | `fusion_stage` em [`store.py`](backend/copilot/store.py) | [M] no ar |
| Produtos semelhantes | `$vectorSearch` com o vetor do próprio produto | `products` · `products_vector` | `similar_pipeline` em [`store.py`](backend/copilot/store.py) | [M] no ar |
| Base de conhecimento (Mira, WhatsApp simulado, Painel de operações) | `$vectorSearch`, filtro tenant + região + idioma, nota ≥ 0,72 | `knowledge_documents` · `knowledge_vector` | [`semantic_search.py`](backend/copilot/tools/semantic_search.py) | [M] `make smoke` |

Vetores: OpenAI `text-embedding-3-small`, 1536 dimensões, similaridade cosseno ([`indexes.py`](backend/copilot/indexes.py)).

## Arquitetura sugerida com sharding (não implementada)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/sharding-dark.svg">
  <img alt="Arquitetura sugerida com sharding, proposta e não implementada" src="docs/assets/sharding-light.svg">
</picture>

A demo roda num cluster M10 sem shards. Esta é a proposta para escalar, com base na documentação do Atlas.

| Item | Proposta | Base |
|---|---|---|
| Tipo de cluster | Global Cluster, uma zona por região (US, EU, LATAM, APAC) | [doc] Global Clusters exigem tier M30 ou maior |
| Chave de shard | `{ location: 1, customerId: 1 }`; `location` = código ISO do país do cliente | [doc] Global Writes: 1º campo `location`, não hash; 2º campo livre |
| Coleções com shard | `orders`, `checkout_events`, `agent_traces` | [proposta] crescem com o tráfego e têm `customerId` |
| Coleções sem shard | `products`, `knowledge_documents`, `customers`, `inventory`, `fx_rates` | [doc] ficam no primary shard |
| Search e Vector Search | Índice em cada shard; o mongos consulta todos e junta | [doc] consulta scatter-gather; com Global Writes não há Search Nodes dedicados |
| `seed` | Hoje grava com filtro `_id + region`; passaria a gravar `location` e a usar a chave completa | [I] não testado |

## Segredos

Nenhuma string de conexão com senha existe. O `.env` guarda só configuração (`MONGODB_HOST` sem usuário
nem senha, `MONGODB_DB`, nomes dos usuários, `LLM_MODE`, `PUBLIC_URL`); cada senha ou chave fica num
arquivo próprio em `secrets/` (modo 400, fora do Git), e o código entrega ao driver host, usuário e senha
separados ([`db.py`](backend/copilot/db.py)).

```bash
cd ~/Developer/ecommerce-ai-agent && make secret NAME=mongodb_copilot_app_password   # lê da área de transferência e a limpa
cd ~/Developer/ecommerce-ai-agent && make secrets-status                             # "ok" por segredo; nenhum valor aparece
```

No contêiner, o Compose monta os segredos da API em `/run/secrets` (o do `seed_admin` não entra). A leitura
recusa arquivo que outro usuário possa ler, arquivo vazio e valor com espaço.

## Comandos

Todos rodam da pasta do projeto: `cd ~/Developer/ecommerce-ai-agent && make <alvo>`. A descrição de cada alvo está no `Makefile`.

| Para | Alvos |
|---|---|
| Preparar | `install`, `secret NAME=…`, `secrets-status`, `secrets-migrate`, `access-codes` |
| Dados no Atlas (`seed_admin`) | `data`, `seed`, `indexes` |
| Conferir | `check` (usuários, dados, índices, LLM), `smoke` (cenários do agente), `scene` (Europa × América Latina), `explain`, `fusion-measure` |
| Rodar no notebook | `api` (porta 8000), `web` (porta 5173) |
| Demo ao vivo | `stock-reset`, `restock PRODUCT=… REGION=…`, `order-status`, `failover-watch`, `traces-synthetic` |
| Links e QR | `store-link`, `customer-link`, `agent-link`, `store-qr` |
| Reserva sem LLM | `replay-record`, `replay-check` ([`docs/modo-replay.md`](docs/modo-replay.md)) |
| Qualidade | `test`, `web-test`, `lint`, `fmt`, `trigger-test` |
| VPS | `vps-check`, `vps-secrets`, `vps-deploy`, `vps-status`, `vps-rollback TAG=…`, `vps-rotate-codes` |
| Grafana | `dashboard` (gera o JSON em `infra/grafana/`) |

Do zero, depois do `.env` e dos segredos: `make install seed indexes check smoke`.

## Publicação na VPS

VPS Hostinger com Docker Compose: `caddy` (HTTPS), `web` (tela) e `api` (agente), mais o coletor Grafana
Alloy e o gerador de tráfego sintético quando os segredos do Grafana existem. Tudo sai do Mac:
`make vps-deploy` envia o commit atual e marca as imagens com ele; `make vps-rollback TAG=<commit>` volta
sem construir nada. Passo a passo: [`docs/deploy-vps.md`](docs/deploy-vps.md).

## Testes

| Comando | O que cobre | Último resultado |
|---|---|---|
| `make test` | Back-end sem Atlas e sem LLM (agente, regras, papéis, loja, preços, diagrama, documentação) | [M] 467 passam, 38 pulados |
| `make web-test` | Tipos e testes da tela | [N] não rodado nesta revisão |
| `make lint` | Formato e regras (ruff) | [N] não rodado nesta revisão |
| `make smoke`, `make scene`, `make check` | Contra o Atlas real e o LLM | [M] relatados (ver [Estado](#estado)) |

Os testes pulados precisam de `LOCAL_ATLAS_URI` (imagem `mongodb/mongodb-atlas-local`) e rodam no CI do Mac
([`docs/ci-runner-mac.md`](docs/ci-runner-mac.md)).

## Documentação

| Arquivo | Assunto |
|---|---|
| [`docs/fluxo-de-uma-pergunta.md`](docs/fluxo-de-uma-pergunta.md) | Uma pergunta de ponta a ponta, com o que é lido e gravado |
| [`docs/atlas-usuarios.md`](docs/atlas-usuarios.md) | Usuários, papéis e ações por coleção |
| [`docs/arquitetura/`](docs/arquitetura/) | Mapa funcional de capacidades e cobertura da demo |
| [`docs/deploy-vps.md`](docs/deploy-vps.md) | Publicar, trocar códigos e voltar versão na VPS |
| [`docs/plano-de-execucao.md`](docs/plano-de-execucao.md) | `explain` das leituras de pedidos |
| [`docs/modo-replay.md`](docs/modo-replay.md) | Demo sem chamar a OpenAI |
| [`docs/falha-ao-vivo.md`](docs/falha-ao-vivo.md) | Eleição de primário no meio da conversa |
| [`docs/charts-agent-traces.md`](docs/charts-agent-traces.md) | Atlas Charts sobre `agent_traces` |
| [`docs/metrics.md`](docs/metrics.md) | Séries enviadas ao Grafana Cloud |
| [`docs/whatsapp.md`](docs/whatsapp.md) | WhatsApp real pela Meta Cloud API (desligado) |
| [`docs/precos-por-regiao.md`](docs/precos-por-regiao.md) | Preço por região e moeda |
| [`docs/dados-sinteticos.md`](docs/dados-sinteticos.md) | O que o gerador de dados cria |
| [`docs/ci-runner-mac.md`](docs/ci-runner-mac.md) | CI com runner no Mac |
| [`atlas/triggers/README.md`](atlas/triggers/README.md) | Atlas Triggers do status do pedido |
| [`brand/README.md`](brand/README.md) | Logo e cores |
