# Painel de sprints

Como rodar, da pasta do projeto:

```
./tracking/panel.sh            # imprime o quadro e grava tracking/panel.html
./tracking/panel.sh --watch    # recalcula a cada 30 s
./tracking/panel.sh --offline  # não chama o GitHub; usa a última leitura boa
open tracking/panel.html       # a página se recarrega sozinha a cada 60 s
```

Precisa só de Python 3.12+ e do `gh` autenticado. Não lê o `.env`.

**Ligar a VPS** (uma vez, no notebook; o arquivo fica fora do Git):

```
echo '{"vps_ssh": "root@189.11.188.159"}' > tracking/.panel-local.json
```

O painel roda um único comando de leitura por SSH (`nproc`, `/proc/loadavg`, `free`, `df`, `docker ps`, `docker stats`).
Não muda nada na VPS. O SSH precisa entrar sem pedir senha (chave já configurada).

**Fontes ainda não ligadas** (aparecem como «not connected»): Agents (`.panel-cache/agents.json`),
Limits (`.panel-cache/usage.json`) e o consumo pago do GitHub Actions. O formato dos dois arquivos está em `panel/sources.py`.

| Arquivo | O que é |
|---|---|
| `plan.md` | tabela de sprints e de tarefas (id em **negrito**) |
| `notes.txt` | `YOU` (com WHERE e SAY), `NEXT`, `HOLD`, `DONE`, `DECIDED` |
| `checklist.md` | checklist da demo, `- [ ]` / `- [x]` |

Um PR liga a uma tarefa só pelo nome: título `ID: ...`, título terminando em `(ID)` ou `(ID1, ID2)`,
ou branch `t/<id>`. PR que não nomeia tarefa vira **extra**. Testes: `python3 -m unittest tracking.panel.tests.test_panel`.
