# Plano de sprints: Retail Operations Copilot

> Aprovado por Valter em 16/12 13:31 BRT («plano de sprint aprovados»).
> O painel lê só a tabela abaixo. Regras: id em **negrito**; 1ª célula = sprint (0 a 4, D = dry run, X = demo);
> «Prazo» em dd/mm (BRT); «Dono» = `agente`, `Valter` ou `agente + Valter`.
> Para tirar uma tarefa, apague a linha (escrever «movida» dentro dela não tira).

## Sprints

| Sprint | Nome | Início | Fim |
|---|---|---|---|
| 0 | Base | 16/12 | 16/12 |
| 1 | Agente | 16/12 | 17/12 |
| 2 | Tela e publicação | 17/12 | 18/12 |
| D | Dry run | 18/12 | 18/12 |
| 3 | Diferenciais | 19/12 | 20/12 |
| 4 | Fechamento | 21/12 | 22/12 |
| X | Demo | 23/12 | 23/12 |

## Tarefas

| Sprint | Tarefa | Entrega | Depende de | Dono | Prazo |
|---|---|---|---|---|---|
| 0 | **BASE-01** esqueleto do repositório, `.env.example` e `Makefile` | `make install` roda | — | agente | 16/12 |
| 0 | **BASE-02** dados sintéticos e `seed` idempotente | `make seed` grava as coleções | BASE-01 | agente | 16/12 |
| 0 | **BASE-03** `create_indexes` (vetorial, texto, TTL) | índices Ready no Atlas | BASE-02 | agente | 16/12 |
| 0 | **BASE-04** `check_env` | `make check` passa | BASE-01 | agente | 16/12 |
| 0 | **BASE-05** API em contêiner (`docker-compose.yml`) | `make api` responde | BASE-01 | agente | 16/12 |
| 0 | **ATLAS-01** cluster M10, usuários `copilot_app`, `orders_ro`, `seed_admin` e lista de IPs | conexão do notebook ok | — | Valter | 16/12 |
| 0 | **ATLAS-02** rodar `make install seed indexes check` no notebook | saída do `make check` colada no chat | ATLAS-01, BASE-04 | Valter | 16/12 |
| 0 | **LLM-01** chave do LLM com limite de gasto, só no `.env` | `check_env` passa | — | Valter | 16/12 |
| 1 | **AGT-01** grafo LangGraph com checkpointer (memória curta) | conversa lembra o turno anterior | BASE-01 | agente | 17/12 |
| 1 | **AGT-02** memória longa com política e auditoria | preferência gravada e auditada | AGT-01 | agente | 17/12 |
| 1 | **AGT-03** busca semântica com Atlas Vector Search | resposta cita trechos da base | BASE-03 | agente | 17/12 |
| 1 | **AGT-04** ferramenta de pedidos só leitura (`orders_ro`) | consulta de pedido responde; escrita recusada | ATLAS-01 | agente | 17/12 |
| 1 | **AGT-05** guardrails | pedido fora do escopo recusado | AGT-01 | agente | 17/12 |
| 1 | **AGT-06** `smoke` dos 4 cenários contra o M10 | `make smoke` verde | AGT-01, AGT-02, AGT-03, AGT-04, AGT-05, ATLAS-02 | agente | 17/12 |
| 2 | **UI-01** prévia da tela com revisão de UX | ok do Valter registrado | — | agente + Valter | 17/12 |
| 2 | **UI-02** tela React para celular com painel «Atlas I/O» | os 4 cenários rodam na tela | UI-01, AGT-06 | agente | 18/12 |
| 2 | **PUB-01** VPS Hostinger pronta, IP e domínio informados | IP e domínio no chat (IP informado 16/12) | — | Valter | 17/12 |
| 2 | **PUB-02** Docker na VPS com HTTPS | página abre por HTTPS | PUB-01, UI-02 | agente | 18/12 |
| 2 | **PUB-03** QR Code com proteções (código de acesso, limites, sessão por visitante) | celular abre e roda os 4 cenários | PUB-02 | agente | 18/12 |
| D | **DRY-01** dry run com pessoas da MongoDB | lista de ajustes anotada | AGT-06, UI-02 | Valter | 18/12 |
| 3 | **DIF-01** ajustes do dry run | itens da lista fechados | DRY-01 | agente | 20/12 |
| 3 | **DIF-02** Grafana Cloud em três faixas, com tráfego sintético | painel do Grafana no ar | AGT-06 | agente | 20/12 |
| 3 | **DIF-03** cena Europa × América Latina | cena roda nos dois clientes | AGT-06 | agente | 20/12 |
| 3 | **DIF-04** falha ao vivo (eleição de primário) | app continua respondendo | AGT-06 | agente | 20/12 |
| 3 | **DIF-05** plano de execução (`explain`) no Atlas | consulta usa índice | AGT-04 | agente | 20/12 |
| 3 | **DIF-06** modo replay do LLM | demo roda sem chamar o LLM | AGT-06 | agente | 20/12 |
| 4 | **FIM-01** diagrama da arquitetura | diagrama no repositório | AGT-06 | agente | 21/12 |
| 4 | **FIM-02** README linha a linha | README revisado pelo Valter | AGT-06 | agente | 21/12 |
| 4 | **FIM-03** folha de objeções | arquivo curto no repositório | — | agente | 21/12 |
| 4 | **FIM-04** vídeo e capturas do plano B | arquivos em `fallback/` | DIF-01 | agente + Valter | 21/12 |
| 4 | **FIM-05** cluster M30 com 2 shards para o passeio no Atlas | shards visíveis no Atlas | — | Valter | 22/12 |
| 4 | **FIM-06** ensaio do zero cronometrado e congelamento | ensaio completo sem mudança depois | FIM-02, FIM-04 | Valter | 22/12 |
| X | **DEMO-01** demo ao vivo, 23/12 às 14h BRT | — | FIM-06 | Valter | 23/12 |
