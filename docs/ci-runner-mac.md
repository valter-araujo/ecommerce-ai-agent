# CI com runner no Mac (VM Lima própria)

Atualizado em 17/12/2026, depois da escolha do Valter: «VM Lima própria (padrão Ravis)». Sem usuário novo no macOS e sem sudo no Mac. A VM se chama `retail-ci` e é **separada** da VM do Ravis (`ravis-ci`), que não é tocada.

Marcas: **[M]** medido, **[I]** inferido (não executado), **[S]** suposição.

## O que é

| Peça | Onde | O que faz |
|---|---|---|
| `.github/workflows/ci.yml` | repositório | `backend` (make install, make lint, make test, testes contra Atlas local 9, replay sem OpenAI) e `frontend` (npm ci, tsc --noEmit, vitest) |
| variável `CI_RUNNER` | GitHub → Settings → Secrets and variables → Actions → Variables | rótulo do runner: `retail-ci`. Vazia ou apagada = **jobs pulados** |
| VM `retail-ci` | Lima no Mac (Ubuntu 24.04 arm64, 2 vCPU, 4 GB, disco 30 GB) | onde o job roda. Sem pastas compartilhadas, sem portas para o Mac, sem agente SSH |
| `.github/scripts/runner-vm/create-vm.sh` | Mac, conta do Valter | cria, liga e provisiona a VM (lê a versão e o SHA-256 do runner na release, na hora) |
| `.github/scripts/runner-vm/vm/` | dentro da VM | `provision.sh` (Python 3.12, Node 22 com SHA-256, Docker, usuário `runner` sem sudo), guarda de rede, unit de um job, limpeza |
| `.github/scripts/runner-vm/loop.sh` | Mac, conta do Valter, num tmux | pede ao GitHub **um runner efêmero JIT por job** e entrega à VM |
| `.github/scripts/atlas-local.sh` | job | sobe `mongodb/mongodb-atlas-local:9` numa porta escolhida pelo Docker e apaga no fim |

Por que nunca gasta minutos pagos: todo job pede `runs-on: [self-hosted, <CI_RUNNER>]`, então nunca cai num runner hospedado; com `CI_RUNNER` vazia os jobs saem *skipped* [M: PR 81, 17/12]. A tarifa de US$ 0,002/min para runner próprio anunciada em 16/12/2025 foi adiada e não está em vigor [I: fontes de terceiros, lidas em 17/12].

## Isolamento

| Regra | Como fica |
|---|---|
| Código do PR fora da conta do Valter | o job roda como `runner` dentro da VM, que não vê arquivos do Mac (`--mount-none`) |
| Sem acesso ao Mac nem à rede local | guarda nftables na VM: bloqueia o Mac (gateway do Lima, exceto DNS) e faixas privadas, para a VM e para os containers; internet pública liberada |
| Sem credencial na VM | o `gh` logado fica no Mac. A VM só recebe um config JIT de uso único, em tmpfs, apagado antes do job começar |
| Runner efêmero | um runner por job; o GitHub remove ao fim; depois de cada job a VM apaga containers, volumes, `_work` e os arquivos do runner |
| Sem PR de fork | o workflow só roda PR cujo `head.repo` é este repositório (repo privado [M]) |
| Sem segredos no CI | o workflow não lê secret, não tem chave OpenAI e não fala com o M10 |
| Nada do Ravis | VM, laço, rótulo, tmux e arquivos têm nomes `retail-ci`; nenhuma chave ou runner do Ravis é usado |

## Montar (sem sudo; eu rodo no Mac por Remote Control, o Valter só aprova)

**1. Criar e provisionar a VM** (uns 5 a 10 min [S]):

```bash
cd ~/Developer/ecommerce-ai-agent && .github/scripts/runner-vm/create-vm.sh
```

**2. Ligar o laço** (o `caffeinate` impede o Mac de dormir enquanto o laço roda):

```bash
cd ~/Developer/ecommerce-ai-agent && tmux new -d -s retail-ci 'caffeinate -ims .github/scripts/runner-vm/loop.sh'
```

**3. Ligar o CI e provar com um run na main:**

```bash
cd ~/Developer/ecommerce-ai-agent && gh variable set CI_RUNNER --body retail-ci && gh workflow run ci.yml --ref main && sleep 30 && gh api repos/valter-araujo/ecommerce-ai-agent/actions/runners --jq '.runners[] | "\(.name) \(.status) busy=\(.busy)"'
```

## Desligar (obrigatório no ensaio de 18/12 e na demo de 23/12)

Apaga a variável, para o laço e desliga a VM (devolve 4 GB de RAM ao Mac):

```bash
cd ~/Developer/ecommerce-ai-agent && gh variable delete CI_RUNNER; tmux kill-session -t =retail-ci; limactl stop retail-ci
```

Ligar de novo: passos 2 e 3 (o laço liga a VM sozinho). Não marque o CI como *required* na proteção da main: com o Mac fechado os PRs travariam.

Remover tudo: o comando de desligar e depois `limactl delete -f retail-ci`.

## Diagnóstico (só leitura)

```bash
cd ~/Developer/ecommerce-ai-agent && limactl list && tmux ls && limactl shell retail-ci -- systemctl status retail-runner.service --no-pager | head -5 && limactl shell retail-ci -- free -m
```

## Riscos

| Risco | Efeito | Mitigação |
|---|---|---|
| RAM do Mac (16 GB) | VM do Ravis (6 GB) + `retail-ci` (4 GB) + Docker Desktop não cabem juntos sob carga | `limactl stop retail-ci` quando não usar; nunca nos dias de ensaio e demo |
| Mac dormindo, fechado ou em deslocamento | jobs ficam na fila; o GitHub cancela depois de 24 h [I] | `caffeinate -ims`; desligar a variável ao sair |
| Um runner só | jobs em série (backend e depois frontend) | `concurrency` cancela runs velhos de PR |
| Laço morto com `kill -9` | runner não usado fica *offline* no GitHub até expirar | parar com Ctrl-C ou `tmux kill-session -t =retail-ci` |
| Primeiro job lento | pull da imagem Atlas local e caches de pip/npm frios | a imagem fica na VM (a limpeza não apaga imagens) |
| Atlas local ≠ M10 | testes não provam o cluster real | `make check`, `make smoke`, `make replay-check` no M10 continuam manuais |
| Internet pública aberta na VM | um job poderia mandar dados para fora | a VM não tem segredos nem arquivos do Mac |

## Medido × inferido

| Item | Estado |
|---|---|
| `provision.sh` num Ubuntu 24.04 (container x86 na nuvem, 17/12): saiu 0 em 43 s, segunda vez 3 s (idempotente); Python 3.12.3, Node v22.24.0 (SHA-256 conferido), Docker 29.1.3, runner 2.339.1 com SHA-256 conferido; `nft -c` aceita a guarda | [M] |
| Passos do CI na nuvem (PR 81): make test 151 ok; Atlas local 18 ok; replay 1 ok; frontend 16 ok; `actionlint` sem erros | [M] |
| Sem `CI_RUNNER`, os 2 jobs saem *skipped* | [M] |
| Imagem `mongodb/mongodb-atlas-local:9` tem `linux/arm64` | [M] |
| Mac: macOS 27.4, arm64, 16 GB, 10 núcleos; Lima já instalado (usado pelo Ravis) | [M, 17/12] |
| `limactl create` com estas opções, systemd na VM, guarda ativa, laço JIT de ponta a ponta | [I] até o primeiro run no Mac |
