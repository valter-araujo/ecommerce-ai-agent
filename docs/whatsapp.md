# Canal WhatsApp pelo Twilio Sandbox (DIF-07)

Um agente, dois canais: a mensagem do WhatsApp passa pelo **mesmo grafo**, com os mesmos guardrails, a mesma memória no Atlas e o mesmo rastreio em `agent_traces`. No WhatsApp a pessoa é sempre **cliente** (nunca atendente).

## Caminho de uma mensagem

| Passo | Onde | O que acontece |
|---|---|---|
| 1 | Celular → Twilio | A pessoa manda texto ao número do sandbox (`+1 415 523 8886`) |
| 2 | Twilio → `POST /api/whatsapp/webhook` | Formulário assinado (`X-Twilio-Signature`), via HTTPS na VPS (Caddy → nginx → api) |
| 3 | API | Confere a assinatura com a URL pública exata; sem assinatura válida = 403 e nada roda |
| 4 | API | Ignora repetição do mesmo `MessageSid` (a Twilio pode reenviar) e responde na hora com TwiML vazio |
| 5 | Segundo plano | Limites da tela (20 mensagens por sessão, 6 por minuto), pergunta até 500 caracteres, `Agent.ask(..., role=customer)` |
| 6 | API → Twilio | Resposta em texto simples (até 1.500 caracteres), no máximo 1 envio a cada 3 s, até `WHATSAPP_REPLY_BUDGET` respostas por processo |

## Privacidade e escolhas

| Tema | Como ficou |
|---|---|
| Telefone | Nunca gravado. A sessão é `whatsapp-<HMAC-SHA256 do WaId>`, com o Auth Token como chave |
| Idioma | Pelo código do país do número: 55 → pt-BR; 52, 34, 54, 56, 57, 51 → es; demais → en |
| Cliente fictício | O cliente da demo do mesmo país (55 → Brasil, 52 → México, 34 → Espanha, 1 → EUA, 65 → Singapura); senão o cliente do palco `CUS-0001` |
| Mídia (áudio, foto) | Resposta fixa pedindo texto, sem chamar o LLM |
| Falha do agente | Resposta fixa «indisponível», a mensagem não conta no limite |
| Crédito do trial | 100 mensagens grátis no total; o orçamento padrão de 60 respostas deixa folga para testes |

## Ligar o canal

1. **Onde:** Twilio Console → Account Info. Copiar o **Account SID** (não é segredo) e pôr no `.env`: `TWILIO_ACCOUNT_SID=AC...`
2. **Onde:** mesma tela, **Auth Token** → copiar (Cmd+C) e gravar:
   ```bash
   cd ~/Developer/ecommerce-ai-agent && make secret NAME=twilio_auth_token
   ```
3. Publicar (`make vps-secrets` e `make vps-deploy`). O `deploy/vps.sh` só inclui `docker-compose.whatsapp.yml` quando o token existe na VPS; sem ele, o resto da demo sobe igual e o webhook responde 503.
4. **Onde:** Twilio Console → Messaging → Try it out → Send a WhatsApp message → aba **Sandbox settings** → campo **When a message comes in**: `https://retail-demo.logusconsultoria.com.br/api/whatsapp/webhook`, método `POST` → Save.
5. Cada pessoa manda `join <código do sandbox>` ao número do sandbox (vale 3 dias) e depois a pergunta.

A URL do passo 4 tem que ser idêntica a `PUBLIC_URL` + `/api/whatsapp/webhook`: a assinatura é calculada sobre ela.

## Testes

`backend/tests/test_whatsapp.py` assina requisições com o `RequestValidator` da própria Twilio e cobre: assinatura errada ou ausente, repetição, canal desligado, mídia, limite por minuto, falha do agente, pergunta longa, idioma e cliente pelo país, ritmo de 3 s e orçamento de respostas. Nenhum teste chama a Twilio de verdade.
