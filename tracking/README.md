# Painel de sprints

Como rodar, da pasta do projeto:

```
./tracking/panel.sh            # imprime o quadro e grava tracking/panel.html
./tracking/panel.sh --watch    # recalcula a cada 60 s (--every N muda, mínimo 30)
./tracking/panel.sh --offline  # não chama o GitHub; usa a última leitura boa
open tracking/panel.html       # a página se recarrega sozinha a cada 60 s
```

Precisa só de Python 3.12+ e do `gh` autenticado. Não lê o `.env`.

**Ligar a VPS** (uma vez, no notebook; o arquivo fica fora do Git):

```
echo '{"vps_ssh": "deploy@<IP da VPS>"}' > tracking/.panel-local.json
```

O painel roda um único comando de leitura por SSH (`nproc`, `/proc/loadavg`, `free`, `df`, `docker ps`, `docker stats`).
Não muda nada na VPS. O SSH precisa entrar sem pedir senha (chave já configurada). Desde 16/12 o root não entra
por SSH na VPS: use o usuário `deploy`.

**Now e Today**: cada PR aparece no caminho real até produção, Branch → PR → Tests → Merge → Mac → VPS → Atlas.
Tests fica «not connected» (não há CI; a thread roda os testes antes do merge), Mac é medido pelo `git` desta pasta
(o commit do merge já está no HEAD?), VPS é medida pelo commit que os containers da VPS rodam (rótulo
`com.myonlineretail.commit`, lido pelo mesmo SSH só leitura) e Atlas fica «not connected».
Now mostra PRs abertos e merges da última hora ou que ainda não chegaram ao Mac; Today mostra tudo do dia, com as
notas DONE e DECIDED.

**Ligar o Usage (Limits)**: o painel lê o mesmo arquivo do seu outro painel, que já é atualizado a cada 15 min.
No notebook, na pasta do projeto, ponha no `tracking/.panel-local.json` (junto com a VPS):

```
{"vps_ssh": "deploy@<IP da VPS>", "usage_file": "~/Developer/ravis-wt/.claude-usage.json"}
```

Sem `usage_file`, o próprio painel roda `claude -p "/usage"` em segundo plano a cada 15 min
(`python3 -m tracking.panel.usage`). O CLI responde com o próprio login: não chama modelo e nenhum token passa pelo painel.

**Agents**: lidos das branches `claude/*` e `t/*` no GitHub. working = push nos últimos 15 min; waits for review = PR aberto;
quiet = push nas últimas 2 h, nada depois. Para cada thread o painel mostra o que está fazendo (título do PR, senão o último commit),
o CI da última execução da branch e a hora do push. As threads que estão trabalhando aparecem já na linha; a tabela completa fica em
«Show details». Sessões do Claude neste Mac nesta pasta vêm de `claude agents --json`. A lista de threads do projeto na nuvem não é
legível do Mac: uma thread que pensa sem fazer push não aparece. O consumo pago do GitHub Actions segue «not connected».

**CI runner** (Machines): a VM Lima `retail-ci`, a sessão tmux `retail-ci` e a variável `CI_RUNNER` do GitHub, lidas só para leitura
(`limactl list`, `tmux has-session`, `gh api`). «on» só com as três ligadas. Mostra a última execução e, enquanto ligado, o lembrete
de desligar até 18/12 08:00 BRT (antes do dry run) com o comando para desligar.

| Arquivo | O que é |
|---|---|
| `plan.md` | tabela de sprints e de tarefas (id em **negrito**) |
| `notes.txt` | `YOU` (com WHERE e SAY), `NEXT`, `HOLD`, `DONE`, `DECIDED` |
| `checklist.md` | checklist da demo, `- [ ]` / `- [x]` |

Um PR liga a uma tarefa só pelo nome: título `ID: ...`, título terminando em `(ID)` ou `(ID1, ID2)`,
ou branch `t/<id>`. PR que não nomeia tarefa vira **extra**. Testes: `python3 -m unittest tracking.panel.tests.test_panel`.
