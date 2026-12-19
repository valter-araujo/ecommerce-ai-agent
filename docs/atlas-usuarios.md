# Usuários e papéis do Atlas

Um usuário por função, cada um só com o que precisa (menor privilégio). Crie em
**Atlas → Database Access**; os papéis por coleção ficam em **Custom Roles**. Banco: `retail_demo`.
As descrições ficam em inglês porque são as mesmas do Atlas.

| User | Description | Senha (arquivo em `secrets/`) | Papel |
|---|---|---|---|
| `copilot_app` | API runtime: reads the knowledge base and keeps the agent's short and long-term memory | `mongodb_copilot_app_password` | custom `copilotAppRole` |
| `retail_ro` | Read-only retail lookups: resolves the session's customer, orders and shipments; follows orders and stock live (change streams); reads the catalog for the store window | `mongodb_retail_ro_password` | custom `retailReadRole` |
| `checkout_app` | Live purchase only (DIF-10): takes one unit of stock and writes the order in one transaction, appends shopper steps | `mongodb_checkout_app_password` | custom `checkoutAppRole` |
| `demo_reset` | Projector's Reset demo button only (TRG-08): removes live-demo orders, shipments and shopper steps, puts stock back to the seed, puts the rehearsal order back at placed | `mongodb_demo_reset_password` | custom `demoResetRole` |
| `metrics_ro` | Grafana Alloy only (Grafana Cloud): replica set status and oplog window; never used by the API | `mongodb_metrics_ro_password` | prontos `clusterMonitor` em `admin` + `read` em `local` |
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

O `metrics_ro` não está em `access.py`: o `make check` só confere que ele conecta e lê o estado do
replica set e a janela do oplog ([`metrics.md`](metrics.md)).

Estado:

- **Medido (relatado, não rodado nesta revisão):** `make check` 42/42 no M10 em 19/12/2026, madrugada, antes da publicação da `e6d8a7e` na VPS.
- **Diferença conhecida:** no Atlas, `checkoutAppRole` (find, insert, remove) e `demoResetRole` (remove) já têm direitos na coleção `favorites` desde 19/12; `access.py` só ganha essas linhas quando a lista de favoritos entrar na `main`.
