# Publicar na VPS

VPS Hostinger (endereço em `VPS_SSH` no `.env`, sem valor padrão), usuário `deploy` (chave `~/.ssh/retail_demo_vps`), ufw só com 22/80/443.
Domínio: `PUBLIC_HOST` no `.env` (registro A para a VPS). Sem as duas linhas, `deploy/vps.sh`, `make store-link` e `make store-qr` param com uma mensagem clara.
Tudo roda do Mac, na pasta do repositório, pelo script `deploy/vps.sh` (atalhos `make vps-*`).

## O que sobe

| Container | Imagem | Porta | Papel |
|---|---|---|---|
| `retail-copilot-caddy` | `caddy:2.10-alpine` (oficial, fixa) | 80, 443 públicas | HTTPS com Let's Encrypt; repassa para `web` |
| `retail-copilot-web` | `retail-copilot/web:<commit>` | 127.0.0.1:8080 | Tela React e `/api` para `api` |
| `retail-copilot-api` | `retail-copilot/api:<commit>` | 127.0.0.1:8000 | Agente; lê os segredos em `/run/secrets` |

Só o Caddy publica portas para fora. Uma porta publicada pelo Docker ignora o ufw, por isso `api` e `web` ficam presas a 127.0.0.1.

## Convenção de nomes

Tudo começa com `retail-copilot`, para nada se misturar com outros projetos no mesmo servidor.

| Peça | Nome |
|---|---|
| Projeto Compose | `retail-copilot` (campo `name` do `docker-compose.yml`) |
| Pasta na VPS | `~/retail-copilot` (usuário `deploy`) |
| Containers | `retail-copilot-api`, `retail-copilot-web`, `retail-copilot-caddy` |
| Imagens | `retail-copilot/<serviço>:<commit curto>`; `latest` é só apelido da última publicada |
| Rede | `retail-copilot-net` |
| Volumes | `retail-copilot-caddy-data` (certificados), `retail-copilot-caddy-config` |
| Rótulos | `com.myonlineretail.project`, `.service`, `.commit`, `.environment` (`vps` ou `local`) |
| Versão no ar | arquivo `~/retail-copilot/RELEASE`; histórico em `RELEASES.log` |

A tag é sempre o commit curto (`git rev-parse --short=7 HEAD`). Nenhum comando usa `latest` para subir.

## Passos

| # | Comando (no Mac) | O que faz |
|---|---|---|
| 1 | `make vps-check` | Só lê: usuário, containers, portas, redes, volumes da VPS |
| 2 | `make vps-secrets` | Copia `.env` e os 5 segredos da API (o `seed_admin` não vai); na VPS, dono uid 1000 e modo 400; troca `PUBLIC_URL`/`PUBLIC_HOST` pelo domínio |
| 3 | `make vps-deploy` | Envia o HEAD commitado (`git archive`, sem `secrets/`), constrói as imagens com a tag do commit e sobe |
| 4 | `make vps-status` | Containers do projeto, certificado e `/api/health` |

Cada comando começa com `cd ~/Developer/ecommerce-ai-agent &&`. Nenhuma senha passa pelo chat ou pela tela: os arquivos vão do Mac direto para a VPS por SSH.

## Trocar os códigos de acesso

Quando um código aparece numa captura de tela ou no chat:

```
cd ~/Developer/ecommerce-ai-agent && make vps-rotate-codes
cd ~/Developer/ecommerce-ai-agent && PUBLIC_URL=https://<domínio da demo> make agent-link
```

O primeiro gera os dois códigos novos no Mac, leva à VPS e recria só o `retail-copilot-api`. Links antigos e o QR antigo param de funcionar; o QR do projetor se atualiza ao recarregar a página. O segundo copia o link novo do projetor para o clipboard, sem mostrar.

## Voltar para a versão anterior

As imagens antigas ficam na VPS. Ver a anterior e voltar:

```
cd ~/Developer/ecommerce-ai-agent && ssh -i ~/.ssh/retail_demo_vps deploy@<ip da vps> cat retail-copilot/RELEASE.previous
cd ~/Developer/ecommerce-ai-agent && make vps-rollback TAG=<commit curto>
```

O rollback não constrói nada: só sobe os containers com a imagem daquela tag.

O IP da VPS já está na lista de acesso do Atlas.
