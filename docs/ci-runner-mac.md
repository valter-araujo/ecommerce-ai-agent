# CI com runner no Mac (versão mínima)

Plano escrito em 17/12/2026. **Nada disto está instalado.** O Valter liga com a frase «CI: runner simples no Mac»; até lá o workflow existe, mas todos os jobs ficam *skipped* (sem custo).

Marcas: **[M]** medido, **[I]** inferido (não executado), **[S]** suposição minha.

## O que é

| Peça | Onde | O que faz |
|---|---|---|
| `.github/workflows/ci.yml` | repositório | 2 jobs: `backend` (make install, make lint, make test, testes contra Atlas local, replay check) e `frontend` (npm ci, tsc --noEmit, vitest) |
| variável `CI_RUNNER` | GitHub → Settings → Secrets and variables → Actions → Variables | rótulo do runner (`retail-mac`). Vazia ou apagada = **jobs pulados** |
| `.github/scripts/atlas-local.sh` | repositório | sobe `mongodb/mongodb-atlas-local:9` numa porta escolhida pelo Docker e apaga no fim (`if: always()`) |
| `.github/scripts/mac-runner/loop.sh` | roda na conta do Valter (tmux) | pede ao GitHub **um runner efêmero JIT por job**; sem token de registro |
| `.github/scripts/mac-runner/run-one-job.sh` | `/usr/local/libexec/retail-ci-run-one-job` (dono root) | roda **um** job como o usuário `ci-runner` e sai |
| usuário macOS `ci-runner` | Mac | conta Padrão (sem admin, sem Apple ID): o código do PR roda aqui, não na conta do Valter |

Por que nunca gasta minutos pagos: todo job pede `runs-on: [self-hosted, <CI_RUNNER>]`, então nunca cai num runner hospedado; e com `CI_RUNNER` vazia o job é pulado antes de pedir runner [I: comportamento documentado do GitHub, conferir no 1º run]. A tarifa de US$ 0,002/min para runner próprio anunciada em 16/12/2025 foi adiada e não está em vigor (fontes secundárias lidas em 17/12/2026; página de cobrança do GitHub não lida por mim) [I].

## Regras de segurança (versão mínima da seção 7 do handoff)

| Regra | Como fica aqui |
|---|---|
| Repositório privado | `private: true` [M, 17/12] |
| Sem PR de fork | o workflow só roda PR cujo `head.repo` é este repositório; em GitHub → Settings → Actions → General → «Fork pull request workflows in private repositories», deixe **desmarcado** |
| Usuário macOS dedicado | `ci-runner`, conta Padrão |
| Runner efêmero | JIT: um runner por job, removido pelo GitHub ao fim; `_work` apagado antes de cada job |
| Token só na linha de comando | não há token de registro: o `gh` já logado do Valter pede o JIT; o JIT (uso único) passa por stdin ao `ci-runner`. Nada vai para arquivo, commit ou chat |
| Sem segredos no CI | o workflow não lê nenhum secret, não tem chave OpenAI e não fala com o M10 |
| Nunca credenciais do Ravis | nada aqui usa `ravis_*`, VM ou runners do Ravis |

## Passo a passo (30 a 45 min [S]; só depois da frase do Valter)

**1. Usuário `ci-runner`.** Ajustes do Sistema → Usuários e Grupos → Adicionar Usuário → tipo **Padrão**, nome `ci-runner`, sem Apple ID. Faça login nele uma vez e saia (cria a pasta `/Users/ci-runner`).

**2. Ferramentas (na conta do Valter, que é admin do Homebrew).**

```bash
cd ~/Developer/ecommerce-ai-agent && brew install python@3.12 node@22 colima docker jq tmux
```

**3. Pacote do runner no `ci-runner`** (versão e SHA-256 lidos agora da release; nada copiado do handoff):

```bash
cd ~/Developer/ecommerce-ai-agent && RV=$(gh api repos/actions/runner/releases/latest --jq .tag_name | sed 's/^v//') && SHA=$(gh api repos/actions/runner/releases/latest --jq .body | sed -n 's/.*<!-- BEGIN SHA osx-arm64 -->\([0-9a-f]\{64\}\)<!-- END SHA osx-arm64 -->.*/\1/p') && echo "runner $RV sha256 $SHA" && sudo -H -u ci-runner bash -c "mkdir -p ~/actions-runner && cd ~/actions-runner && curl -fsSL -o runner.tgz https://github.com/actions/runner/releases/download/v$RV/actions-runner-osx-arm64-$RV.tar.gz && echo '$SHA  runner.tgz' | shasum -a 256 -c - && tar xzf runner.tgz && rm runner.tgz"
```

Se `SHA` sair vazio, pare: o formato das notas da release mudou [I: marcador `osx-arm64` deduzido do `linux-arm64` que o Ravis lê].

**4. Script de um job (dono root) e regra do sudo** (o Valter pode rodar só esse script como `ci-runner`, sem senha):

```bash
cd ~/Developer/ecommerce-ai-agent && sudo install -d -o root -g wheel -m 755 /usr/local/libexec && sudo install -o root -g wheel -m 755 .github/scripts/mac-runner/run-one-job.sh /usr/local/libexec/retail-ci-run-one-job && echo "$(whoami) ALL=(ci-runner) NOPASSWD: /usr/local/libexec/retail-ci-run-one-job" | sudo tee /etc/sudoers.d/retail-ci >/dev/null && sudo chmod 440 /etc/sudoers.d/retail-ci && sudo visudo -c
```

**5. Docker do `ci-runner` (Colima, 2 CPU e 4 GB).** O `run-one-job` liga sozinho se estiver parado; este passo só confirma:

```bash
cd ~/Developer/ecommerce-ai-agent && sudo -H -u ci-runner /opt/homebrew/bin/colima start --cpu 2 --memory 4 --disk 30 && sudo -H -u ci-runner /opt/homebrew/bin/docker run --rm hello-world
```

**6. Fechar a pasta do Valter para o `ci-runner`** (o job roda com o código do PR; contas Padrão estão no grupo `staff`):

```bash
cd ~/Developer/ecommerce-ai-agent && chmod 700 ~/Developer && ls -ld ~ ~/Developer ~/Developer/ecommerce-ai-agent/secrets
```

**7. Ligar o laço e a variável.**

```bash
cd ~/Developer/ecommerce-ai-agent && tmux new -d -s retail-ci 'caffeinate -ims .github/scripts/mac-runner/loop.sh' && gh variable set CI_RUNNER --body retail-mac
```

**8. Provar.** Disparar o CI na main e ver o runner:

```bash
cd ~/Developer/ecommerce-ai-agent && gh workflow run ci.yml --ref main && sleep 20 && gh api repos/valter-araujo/ecommerce-ai-agent/actions/runners --jq '.runners[] | "\(.name) \(.status) busy=\(.busy)"'
```

## Desligar (a qualquer hora; obrigatório no dry run de 18/12 e na demo de 23/12)

```bash
cd ~/Developer/ecommerce-ai-agent && gh variable delete CI_RUNNER && tmux kill-session -t =retail-ci
```

Com a variável apagada, PRs mostram os jobs como *skipped*. Não marque o CI como *required* na proteção da main: com o Mac fechado os PRs travariam.

Remover tudo: o comando acima, depois `sudo rm /etc/sudoers.d/retail-ci /usr/local/libexec/retail-ci-run-one-job` e, se quiser, apagar o usuário `ci-runner` em Ajustes do Sistema.

## Riscos

| Risco | Efeito | Mitigação |
|---|---|---|
| Código do PR roda no Mac | lê o que o `ci-runner` lê | conta Padrão, `~/Developer` em 700, sem fork, só Valter e as threads escrevem no repo |
| JIT aparece no `ps` durante o job | outro usuário local veria um config de uso único, já consumido | aceito; só o Valter usa o Mac |
| Mac dormindo, fechado ou em deslocamento | jobs ficam na fila; o GitHub cancela após 24 h [I] | `caffeinate -ims`; desligar a variável quando sair |
| CPU/RAM da demo | Colima + Atlas local disputam com a demo | desligar CI no dry run e no dia 23 |
| Um runner só | jobs em série (backend depois frontend) | `concurrency` cancela runs velhos de PR |
| Laço morto com `kill -9` | runner não usado fica *offline* no GitHub até expirar | parar com Ctrl-C ou `tmux kill-session` |
| Primeiro job lento | pull da imagem Atlas local (~1 GB [I]) e pip/npm frios | caches ficam na home do `ci-runner` |
| Atlas local ≠ M10 | testes não provam o cluster real | `make check`, `make smoke`, `make replay-check` no M10 continuam manuais |

## Medido × inferido

| Item | Estado |
|---|---|
| Passos do CI rodados no container da nuvem (x86, Python 3.12, Node 22) em 17/12: make install 23 s; make lint ok; make test 151 passados, 19 pulados, 41 s; Atlas local 9 saudável em 17 s; testes locais 18 passados, 16 s; replay 1 passado, 12 s; frontend tsc ok + 16 testes, 6 s | [M] |
| `actionlint` 1.7.12 sem erros no `ci.yml` | [M] |
| `actions/checkout` v7.0.1 = `3d3c42e5…` (git ls-remote em 17/12) | [M] |
| Imagem `mongodb/mongodb-atlas-local:9` tem `linux/arm64` | [M, manifesto no Docker Hub] |
| Repositório privado | [M] |
| Tudo no Mac (Colima via `sudo -u`, PATH do Homebrew, laço JIT, marcador `osx-arm64`, tempo no M-series) | [I], nada executado |
| `runs-on` com expressão em lista e job pulado sem cobrança | [I] |
| Tarifa zero para runner próprio | [I], fontes de terceiros |
