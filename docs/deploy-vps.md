# Publicar na VPS (PUB-02)

VPS Hostinger `189.11.188.159`, usuário `deploy` (chave `~/.ssh/retail_demo_vps`), ufw só com 22/80/443.
Domínio: `retail-demo.logusconsultoria.com.br` (registro A para a VPS).

## O que sobe

| Serviço | Porta | Papel |
|---|---|---|
| `proxy` (Caddy) | 80, 443 públicas | HTTPS com Let's Encrypt; repassa para `web` |
| `web` (nginx) | 127.0.0.1:8080 | Tela React e `/api` para `api` |
| `api` (FastAPI) | 127.0.0.1:8000 | Agente; lê os segredos em `/run/secrets` |

Só o Caddy publica portas para fora. Uma porta publicada pelo Docker ignora o ufw, por isso `api` e `web` ficam presas a 127.0.0.1.

## Passos (só com a palavra do Valter)

1. No Mac, copiar a configuração e os segredos da API (o `seed_admin` não vai):
   `scp .env deploy@189.11.188.159:~/ecommerce-ai-agent/.env` e
   `scp secrets/{mongodb_copilot_app_password,mongodb_retail_ro_password,openai_api_key,access_code_agent,access_code_customer} deploy@189.11.188.159:~/ecommerce-ai-agent/secrets/`
2. Na VPS, no `.env`: `PUBLIC_HOST=retail-demo.logusconsultoria.com.br` e `PUBLIC_URL=https://retail-demo.logusconsultoria.com.br`.
3. Na VPS: `sudo chown 1000:1000 secrets/* && chmod 400 secrets/* && chmod 700 secrets` (o processo da API roda como uid 1000).
4. Na VPS: `docker compose -f docker-compose.yml -f docker-compose.vps.yml up -d --build`.
5. Conferir: `curl -sI https://retail-demo.logusconsultoria.com.br` (200 e certificado válido) e `curl -s https://retail-demo.logusconsultoria.com.br/api/health`.

O IP da VPS já está na lista de acesso do Atlas. Nenhuma senha passa pelo chat: os arquivos vão do Mac direto para a VPS por SSH.
