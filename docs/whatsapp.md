# Canal WhatsApp pela Meta Cloud API (DIF-07)

> **Estado em 18/12/2026: código pronto, canal desligado até existirem o Phone number ID e os três segredos da Meta.** Decisão do Valter (18/12, «pode construir o WhatsApp pela Meta»): número de **teste** da Meta no lugar do Twilio. O histórico do Twilio está no fim.

Um agente, dois canais: a mensagem do WhatsApp passa pelo **mesmo grafo**, com os mesmos guardrails, a mesma memória no Atlas e o mesmo rastreio em `agent_traces`. No WhatsApp a pessoa é sempre **cliente** (nunca atendente).

## Caminho de uma mensagem

| Passo | Onde | O que acontece |
|---|---|---|
| 0 | Meta → `GET /api/whatsapp/webhook` | Uma vez, ao salvar a URL: a Meta manda `hub.verify_token`; se for o nosso, devolvemos `hub.challenge` |
| 1 | Celular → Meta | A pessoa (um dos até 5 números cadastrados) manda texto ao número de teste |
| 2 | Meta → `POST /api/whatsapp/webhook` | JSON assinado (`X-Hub-Signature-256` = HMAC-SHA256 do corpo com o App Secret), via HTTPS na VPS (Caddy → nginx → api) |
| 3 | API | Confere a assinatura sobre o corpo cru; sem assinatura válida = 403 e nada roda |
| 4 | API | Lê `entry[].changes[].value.messages[]` (um POST pode trazer vários), ignora status de entrega e repetições do mesmo id `wamid` (a Meta reenvia por até 7 dias) e responde 200 na hora |
| 5 | Segundo plano | Teto diário de gasto dos visitantes (`copilot/spend.py`), pergunta até 500 caracteres, `Agent.ask(..., role=customer)` |
| 6 | API → Graph API | `POST https://graph.facebook.com/v26.0/<phone number id>/messages`, texto até 1.500 caracteres, nunca duas mensagens à mesma pessoa em menos de 6 s (erro 131056 da Meta), até `WHATSAPP_REPLY_BUDGET` respostas por processo |

## Privacidade e escolhas

| Tema | Como ficou |
|---|---|
| Telefone | Nunca gravado. A sessão é `whatsapp-<HMAC-SHA256 do wa_id>`, com o App Secret como chave |
| Idioma | Pelo código do país do número: 55 → pt-BR; 52, 34, 54, 56, 57, 51 → es; demais → en |
| Cliente fictício | O cliente da demo do mesmo país (55 → Brasil, 52 → México, 34 → Espanha, 1 → EUA, 65 → Singapura); senão o cliente do palco `CUS-0001` |
| Mídia (áudio, foto) | Resposta fixa pedindo texto, sem chamar o LLM |
| Falha do agente | Resposta fixa «indisponível», a mensagem não conta no teto de gasto |
| Custo | Número de teste grátis, sem cartão; resposta sem modelo dentro da janela de 24 h é grátis |

## Configuração

| O quê | Onde fica | Segredo? |
|---|---|---|
| `META_PHONE_NUMBER_ID` | `.env` | Não |
| `META_GRAPH_VERSION` (padrão `v26.0`) | `.env`, só se a Meta aposentar a versão | Não |
| `meta_app_secret` | `secrets/`, `make secret` | Sim |
| `meta_whatsapp_token` (token de System user) | `secrets/`, `make secret` | Sim |
| `meta_webhook_verify_token` | `secrets/`, `make whatsapp-verify-token` (aleatório) | Sim |

Sem qualquer um deles, a API sobe igual, o log diz o que falta e o webhook responde 503. O `deploy/vps.sh` copia os três segredos quando existem e só então inclui `docker-compose.whatsapp.yml`.

## Roteiro do Valter (uns 15 min)

1. **Onde:** https://developers.facebook.com/apps → **Create app** → caso de uso **«Connect with customers through WhatsApp»** → escolher ou criar o portfólio de negócios. A Meta cria sozinha a conta WhatsApp de teste e o número de teste.
2. **Onde:** no app, **WhatsApp → API Setup** → campo **To** → **Manage phone number list** → adicionar o seu número; chega um código no seu WhatsApp; digitar o código. Depois **Send message** (modelo `hello_world`) e responder qualquer coisa pelo celular.
3. **Onde:** mesma tela, copiar o **Phone number ID** (não é segredo) e pôr no `.env`: `META_PHONE_NUMBER_ID=<número>`.
4. **Onde:** https://business.facebook.com/settings → **Users → System users** → **Add** (papel Admin) → **Assign assets**: o app (Manage app) e a conta WhatsApp (Manage WhatsApp Business accounts) → **Generate token**, validade **Never**, permissões `whatsapp_business_messaging` e `whatsapp_business_management` → copiar (Cmd+C) e gravar:
   ```bash
   cd ~/Developer/ecommerce-ai-agent && make secret NAME=meta_whatsapp_token
   ```
5. **Onde:** no app, **App settings → Basic → App secret → Show** → copiar e gravar:
   ```bash
   cd ~/Developer/ecommerce-ai-agent && make secret NAME=meta_app_secret
   ```
6. Criar o verify token (aleatório, gravado em `secrets/`, nunca aparece na tela):
   ```bash
   cd ~/Developer/ecommerce-ai-agent && make whatsapp-verify-token
   ```
   Avisar «segredos da Meta gravados». Eu publico na VPS (`make vps-secrets` e `make vps-deploy`).
7. Depois da publicação, copiar o mesmo token de novo (o comando mantém o que existe e só copia):
   ```bash
   cd ~/Developer/ecommerce-ai-agent && make whatsapp-verify-token
   ```
   **Onde:** no app, **WhatsApp → Configuration → Webhook → Edit**: Callback URL `https://retail-demo.logusconsultoria.com.br/api/whatsapp/webhook`, Verify token = Cmd+V → **Verify and save**. Em **Webhook fields**, assinar **messages**.
8. Mandar uma pergunta do seu celular para o número de teste.

**Banca:** até 5 destinatários no total (você + 4). Cada um entra pelo passo 2 com o próprio celular (código no WhatsApp dele). Fazer no começo da reunião ou pedir os números antes.

## Testes

`backend/tests/test_whatsapp.py` monta o JSON no formato da Meta, assina com HMAC-SHA256 e cobre: verificação GET (token certo, errado, modo errado), assinatura errada ou ausente, corpo que não é JSON, lote com várias mensagens, status de entrega, repetição, canal desligado, mídia, teto de gasto, falha do agente, pergunta longa, idioma e cliente pelo país, ritmo de 6 s por pessoa e orçamento de respostas, e o corpo enviado à Graph API. Nenhum teste chama a Meta de verdade.

## Não verificado

| Item | Por quê importa |
|---|---|
| Ponta a ponta real com o número de teste | Só depois do roteiro acima |
| Número brasileiro com ou sem o 9 | O `wa_id` que chega pode vir sem o 9; se o envio falhar com erro 131030 (número fora da lista), o log da API mostra e corrigimos o formato |
| Se o número de teste aceita mensagem de quem não está na lista | A doc diz «até 5 destinatários», não fala de entrada |
| Prazo de resposta do webhook | A doc não diz; respondemos 200 antes de rodar o agente |

## Fontes (lidas em 18/12/2026)

- Get started: https://developers.facebook.com/documentation/business-messaging/whatsapp/get-started (atualizada 04/11/2026)
- Número de teste, até 5 destinatários: https://developers.facebook.com/docs/whatsapp/cloud-api/get-started/
- Limites e ritmo por usuário: https://developers.facebook.com/documentation/business-messaging/whatsapp/about-the-platform (atualizada 04/08/2026)
- Webhook (GET, assinatura, TLS): https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/create-webhook-endpoint (atualizada 17/06/2026)
- Reenvio e duplicatas: https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/overview (atualizada 26/06/2026)
- Envio de texto: https://developers.facebook.com/documentation/business-messaging/whatsapp/messages/text-messages
- Preço: https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing

## Histórico: Twilio (16 e 17/12/2026)

O primeiro adaptador (PR 101) usava o Twilio Sandbox. Medido em 17/12: o webhook na VPS recebeu mensagens reais e a assinatura conferiu, mas o envio pela conta trial foi recusado (erro 21654, trial só envia modelos) e, depois do upgrade, o sandbox sumiu do console. O Valter trocou para a Meta em 18/12; o código da Twilio e a dependência `twilio` saíram neste PR.
