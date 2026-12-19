# Plano de execução (explain)

Pergunta de DBA: «essa consulta usa índice?». `make explain` responde com o mesmo usuário do
agente (`retail_ro`, só leitura): pega um cliente e roda `explain` (`executionStats`) em cada
leitura da ferramenta de pedidos, montada pelas mesmas funções do código
([`orders_lookup.py`](../backend/copilot/tools/orders_lookup.py)). Para contraste, roda também a
mesma consulta com o índice proibido (`hint {$natural: 1}`). Cada linha traz o filtro, para colar
na aba **Explain Plan** do Data Explorer do Atlas e mostrar o mesmo resultado na tela do Atlas.
O `make check` repete a verificação (linha «order tool uses indexes»).

Medido em 17/12 no Atlas local (`mongodb-atlas-local:8`, MongoDB 8.3.18, 300 pedidos), cliente `CUS-0001`:

| Leitura | Plano | Chaves lidas | Documentos lidos | Devolvidos |
|---|---|---|---|---|
| Últimos pedidos do cliente | `IXSCAN customerId_1_placedAt_-1` | 5 | 5 | 5 |
| A mesma, índice proibido | `COLLSCAN` | 0 | 300 | 5 |
| Um pedido citado no texto | `IXSCAN _id_` | 1 | 1 | 1 |
| Entregas desses pedidos | `IXSCAN orderId_1` | 9 | 5 | 5 |

O índice composto `customerId + placedAt` já devolve os pedidos na ordem pedida, então não há
etapa de ordenação em memória (`SORT`) e o servidor lê só os 5 documentos que devolve.
Não medido ainda no M10 (MongoDB 9.0.9).
