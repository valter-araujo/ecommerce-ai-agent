# Modo replay (reserva sem LLM)

Se a OpenAI ou a rede até ela falhar durante uma apresentação, a API responde com o que foi gravado no ensaio.
O Atlas continua sendo usado de verdade (busca vetorial, pedidos, memória); só o LLM e o vetor da
pergunta vêm do arquivo `backend/data/replay.json`. A escolha é a variável `LLM_MODE` no `.env`:

| `LLM_MODE` | O que faz |
|---|---|
| `live` (padrão) | Chama a OpenAI |
| `record` | Chama a OpenAI e grava cada resultado (resposta, rota, fatos, vetor da pergunta) |
| `replay` | Não chama a OpenAI nem precisa da chave; o painel «Atlas I/O» mostra `gpt-4o-mini (replay)` |

- **Gravar:** `make replay-record` roda os cenários do `make smoke` gravando. Para gravar as perguntas da tela, suba a API com `LLM_MODE=record` e faça o ensaio pela tela; tudo o que for perguntado fica gravado.
- **Conferir:** `make replay-check` roda os mesmos cenários sem a OpenAI; `make check` diz quantas perguntas estão gravadas.
- **Pergunta não gravada:** resposta fixa no idioma da tela («esta pergunta não fez parte do ensaio»), nunca um chute. A mesma pergunta com contexto diferente usa a resposta gravada para ela.
- **Limite:** sem rede nenhuma o Atlas também cai; para isso a reserva é o vídeo gravado.

**Estado (contado no arquivo em 19/12/2026):** `backend/data/replay.json` na `main` tem 6 respostas,
2 vetores de pergunta e 2 extrações de fatos, gravados em 17/12. Não verificado: se cobre as perguntas
sugeridas da loja e do WhatsApp simulado; para cobrir, grave um ensaio pela tela com `LLM_MODE=record`.
