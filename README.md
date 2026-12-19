<picture>
  <source media="(prefers-color-scheme: dark)" srcset="brand/myonlineretail-on-dark.svg">
  <img alt="MyOnlineRetail" src="brand/myonlineretail-on-light.svg" height="48">
</picture>

# Retail Operations Copilot (MyOnlineRetail)

Loja on-line da varejista fictícia **MyOnlineRetail** com um agente LangGraph que usa o MongoDB Atlas
para tudo: busca por palavras e por sentido (Atlas Search e Atlas Vector Search), memória curta e longa
do agente, pedidos e estoque ao vivo. Todos os dados são sintéticos.

[Estado](#estado-em-19122026) · [Telas](#telas) · [Loja](#a-loja) · [Arquitetura](#arquitetura) · [Agente](#o-agente) · [Atlas](#mongodb-atlas) · [Segredos](#segredos) · [Comandos](#comandos) · [VPS](#publicação-na-vps) · [Testes](#testes) · [Documentação](#documentação)

## Estado em 19/12/2026

Marcas: **[M]** medido · **[I]** inferido do código, não executado · **[N]** não verificado.

| O quê | Estado | Como se sabe |
|---|---|---|
| Versão no ar | `51c73e2` (= `main`) no domínio público da demo, `/api/health` ok, MongoDB ok, `llm_mode` live, voz ligada | [M] `GET /api/version` e `/api/health`, 19/12 05:20 UTC |
| Testes do back-end | 450 passam, 38 pulados (os que pedem Atlas local ou LLM) | [M] `make test` num contêiner limpo, 19/12 |
| Atlas | Um cluster **M10** (`retail-demo`, AWS sa-east-1, MongoDB 9.0.9, replica set de 3 membros); não haverá M30 nem shards | [M] `make check` 42/42 em 19/12 (relatado) |
| Cenários do agente | `make smoke` 9/9 no M10 | [M] relatado em 17/12; não rodado de novo nesta revisão |
| Loja `/loja` | Busca Exata, Inteligente e Combinada; Mira; WhatsApp simulado; carrinho e compra ao vivo; Minha conta | [M] no ar; [N] outros celulares além de um iPhone |
| Painel de operações | Conversa do atendente, «Atlas I/O», aba «Ao vivo» (change streams), QR Code, Reiniciar demo | [M] no ar |
| Grafana Cloud | Três faixas (negócio, agente, plataforma Atlas) pelo Grafana Alloy na VPS | [M] 204 séries em 17/12; [N] hoje |
| WhatsApp real (Meta Cloud API) | Código pronto, **desligado** (faltam número e segredos da Meta) | [I] [`docs/whatsapp.md`](docs/whatsapp.md) |
| Modo replay | 6 respostas gravadas em 17/12 | [M] contado no arquivo; [N] cobertura das perguntas da loja |
| Diagrama de arquitetura | Desenho de 17/12: não mostra a loja nem o WhatsApp simulado e ainda cita o Twilio | [M] lido no gerador; atualização pendente |
| Favoritos (coração) | Fora da `main` (branch `t/favoritos`); papéis do Atlas já ajustados | [M] `git` e [`docs/atlas-usuarios.md`](docs/atlas-usuarios.md) |

## Telas

Todas saem do mesmo front-end React (`frontend/`), falam só com a API e abrem com um código de acesso,
que sai da barra de endereço na primeira visita e fica guardado no navegador.

| Endereço | Quem usa | O que mostra |
|---|---|---|
| `/loja` | Cliente | Vitrine, busca, produto, carrinho, Mira, WhatsApp simulado, Minha conta |
| `/` com o código de cliente | Celular (QR Code) | Escolhe um cliente fictício e conversa com o agente |
| `/?mode=agent` com o código de atendente | Painel de operações (projetor) | Atendente servindo um cliente, «Atlas I/O», «Ao vivo», grafo, QR Code, Reiniciar demo |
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
| Minha conta | Uma tela por seção; «Meus pedidos» e «Devoluções e Pedidos» são a mesma; as preferências que a Mira guardou podem ser apagadas (fica na auditoria) | `agent_memories`, `memory_audit` |

**Por que «Mira».** O nome vem do verbo *mirar*: apontar para o que o cliente quis dizer, mesmo quando
ele não usa as palavras exatas do catálogo. É o que a busca por sentido faz.

Preços por região e moeda: [`docs/precos-por-regiao.md`](docs/precos-por-regiao.md).

## Arquitetura

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/architecture-dark.svg">
  <img alt="Arquitetura do Retail Operations Copilot em 17/12/2026: navegador, VPS com Caddy, web e api (FastAPI + LangGraph), Grafana Alloy, OpenAI e o MongoDB Atlas M10 com as coleções de busca, varejo, memória curta, memória longa e rastreio. Linhas cheias estão rodando; tracejadas são planejadas." src="docs/assets/architecture-light.svg">
</picture>

Desenho de 17/12, em inglês; gerado por
[`docs/tools/build_architecture.py`](docs/tools/build_architecture.py). Cheio = rodando, tracejado = planejado.

Três regras:

- **O navegador só fala com a API, e só a API fala com o Atlas.** Na VPS, o Caddy é a única entrada pública (HTTPS 443); `web` e `api` ficam em 127.0.0.1.
- **O LLM não decide o que acessar.** O grafo chama a busca, os pedidos e a memória com filtros escritos em código; o LLM só redige a resposta, propõe fatos e desempata a rota ([`llm.py`](backend/copilot/llm.py)).
- **O cliente vem da sessão do servidor.** Nem a mensagem nem o LLM escolhem o cliente; um cliente não lê pedido de outro (cenário 4b do `make smoke`).

**Mapa de capacidades do e-commerce:** reservado em [`docs/arquitetura/`](docs/arquitetura/), aguardando aprovação.

## O agente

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
Sharding fica só na explicação: chave começando pela região, cada shard um replica set; o `seed` já grava
por `_id + region`.

| Usuário | Para quê |
|---|---|
| `copilot_app` | API: lê a base de conhecimento, grava memória e rastreio |
| `retail_ro` | API: só lê clientes, produtos, pedidos, entregas e estoque (inclusive por change streams) |
| `checkout_app` | API: compra ao vivo, Avise-me e relatos |
| `demo_reset` | API: botão Reiniciar demo |
| `metrics_ro` | Grafana Alloy: estado do replica set e janela do oplog |
| `seed_admin` | Só scripts no notebook (`seed`, `indexes`); nunca vai para a VPS |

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
| `make test` | Back-end sem Atlas e sem LLM (grafo, regras, papéis, loja, preços, diagrama, documentação) | [M] 450 passam, 38 pulados, 19/12 |
| `make web-test` | Tipos e testes da tela | [N] não rodado nesta revisão |
| `make lint` | Formato e regras (ruff) | [N] não rodado nesta revisão |
| `make smoke`, `make scene`, `make check` | Contra o Atlas real e o LLM | [M] relatados (ver [Estado](#estado-em-19122026)) |

Os testes pulados precisam de `LOCAL_ATLAS_URI` (imagem `mongodb/mongodb-atlas-local`) e rodam no CI do Mac
([`docs/ci-runner-mac.md`](docs/ci-runner-mac.md)).

## Documentação

| Arquivo | Assunto |
|---|---|
| [`docs/fluxo-de-uma-pergunta.md`](docs/fluxo-de-uma-pergunta.md) | Uma pergunta de ponta a ponta, com o que é lido e gravado |
| [`docs/atlas-usuarios.md`](docs/atlas-usuarios.md) | Usuários, papéis e ações por coleção |
| [`docs/arquitetura/`](docs/arquitetura/) | Mapa de capacidades do e-commerce (aguardando aprovação) |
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

## Inspirado em

Leitura (sem cópia de código) de `brvieira/mg-ecommerce-demo` (domínio de varejo) e
`brvieira/mg-clara-demo` (arquitetura do agente).
