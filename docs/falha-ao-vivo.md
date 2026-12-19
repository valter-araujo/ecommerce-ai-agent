# Falha ao vivo: eleição de primário (DIF-04)

Mensagem da cena: **o Atlas troca o primário no meio da conversa e o agente continua respondendo.**
Ninguém mexe no código nem na tela; quem cuida da troca é o driver (leituras e escritas repetidas
automaticamente) e o replica set de 3 nós do M10.

## O que o código faz

| Peça | Onde | O que garante |
|---|---|---|
| Leituras e escritas repetidas | `backend/copilot/db.py` (`retryWrites`, `retryReads`) | Uma operação que pega o primário caindo é repetida uma vez no novo primário |
| Espera por um primário | `SERVER_SELECTION_TIMEOUT_MS = 15000` em `db.py` | A operação espera a eleição terminar em vez de falhar |
| Primário atual e trocas | `backend/copilot/cluster.py` (`PrimaryWatch`) | Ouve os eventos do próprio driver; não faz consulta extra ao Atlas |
| `/api/cluster` | `backend/copilot/api.py` | Só o modo atendente: primário agora e últimas trocas (para o painel, quando a tela tiver a prévia aprovada) |
| Turno perdido | `api.py` (`ConnectionFailure` → 503 + `Retry-After: 5`) | Se a eleição passar de 15 s, a tela pede para reenviar e a mensagem não conta no limite do visitante |
| `make failover-watch` | `backend/scripts/failover_watch.py` | A cada segundo, com o usuário da API (`copilot_app`): 1 leitura em `knowledge_documents` e 1 inserção em `memory_audit` (`op: "resilience_probe"`); mostra primário, latências, falhas e o resumo |

## Medido (17/12, replica set local de 3 nós, MongoDB 8.0, mesmas opções do driver)

| Teste | Eleição | Leituras perdidas | Escritas perdidas | Pior latência |
|---|---|---|---|---|
| Parada limpa do primário (`docker stop`, como o «Restart Primary» do Atlas) | menos de 1 s | 0 de 25 | 0 de 25 | 15 ms |
| Queda brusca (`docker kill`), espera de 8 s | ~10 s | **1** | 0 | 944 ms |
| Queda brusca (`docker kill`), espera de 15 s (valor atual) | ~10 s | 0 de 30 | 0 de 30 | 9.067 ms (a leitura esperou a eleição) |

## Medido no M10 (17/12, `retail-demo`, sa-east-1, MongoDB 9.0.9)

Clique em **Restart Primary** às 20:08:30 BRT (o Atlas recusou antes, durante um snapshot de backup).
Eleição às 20:10:18-19 BRT, cerca de **1 min 50 s depois do clique**: primário saiu de `shard-00-01`
para `shard-00-02`. Nenhum tick pegou o cluster sem primário.

| Monitor | Ticks | Leituras perdidas | Escritas perdidas | Efeito visível |
|---|---|---|---|---|
| 1 (600 s) | 600 | 0 | 0 | leitura de 96 ms no segundo da troca (normal: 8 ms) |
| 2 (paralelo) | 151 | 0 | 0 | leitura de 71 ms no segundo da troca |

Depois da troca o cluster voltou sem faixa azul e com «Alert System Status: All Good».

**Não verificado:** um turno completo do agente (com LLM) durante a eleição.

## Roteiro no palco (cerca de 4 minutos)

**10 minutos antes:** abrir Atlas → Clusters e conferir que NÃO há a faixa azul «We are deploying your
changes». Com mudança ou snapshot de backup em andamento o Atlas recusa o teste com «The operation
cannot begin while cluster is working or has activity pending» (visto no ensaio de 17/12, durante
um snapshot). O snapshot diário (Backup → Backup Policy) deve ficar longe das 14h BRT do dia 23.

Pré-requisitos do Atlas ([Test Primary Failover](https://www.mongodb.com/docs/atlas/tutorial/test-resilience/test-primary-failover/)):
cluster M10 ou maior, sem mudança pendente, todos os nós saudáveis, atraso de replicação abaixo de 10 s.
Papel exigido: Project Owner ou Project Cluster Manager.

| # | Quem | Onde | O quê | Fala |
|---|---|---|---|---|
| 1 | Apresentador | Terminal do notebook, ao lado da tela | `cd ~/Developer/ecommerce-ai-agent && make failover-watch` (5 min, cobre os ~2 min entre o clique e a eleição) | «Isto é a API falando com o Atlas: uma leitura e uma escrita por segundo, e quem é o primário.» |
| 2 | Apresentador | Atlas → Database → Clusters → `retail-demo` → `...` → **Test Resilience** → aba **Primary Failover** → **Restart Primary** | Dispara a troca | «Agora eu derrubo o primário, de verdade, no cluster de produção da demo.» |
| 2b | Apresentador | — | Enquanto o Atlas agenda a troca (~2 min) | «O Atlas não derruba na hora: ele confere a saúde do cluster e só então desliga o primário. Enquanto isso, o driver já sabe quem são os 3 nós pelo registro SRV.» |
| 3 | Apresentador | Tela da demo (projetor) | Manda uma pergunta («Where is my order ORD-100001?») | «Enquanto o Atlas elege outro primário, o cliente continua conversando.» |
| 4 | — | Terminal | Linha `primary change … -> None`, depois `None -> <novo nó>` e o resumo `0 writes lost` | «Eleição em poucos segundos, nenhuma escrita perdida, e o código da aplicação não tem nada especial: é o driver com retryable writes.» |
| 5 | Apresentador | Terminal | `Ctrl-C` (ou espera os 180 s) | — |

Plano B: se o Atlas recusar o teste (cluster não saudável, mudança pendente), mostrar a gravação do
ensaio e o resumo medido acima. Não repetir o teste duas vezes seguidas no palco.

## Ensaio no M10 (precisa da autorização do dono do cluster)

O teste reinicia o primário do cluster `retail-demo` de verdade. Não roda sem a frase
**«pode rodar o failover no M10»**. Primeiro ensaio feito em 17/12 (resultado acima).
Um novo ensaio pede a mesma frase.
