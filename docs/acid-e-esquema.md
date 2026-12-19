# ACID e esquema no MongoDB

Duas garantias que quem vem do banco relacional costuma perguntar, provadas na própria loja.

| Garantia | Onde está | Como ver |
|---|---|---|
| Transação multi-documento (tudo ou nada) | `backend/copilot/checkout.py` e `cart.py`: estoque e pedido na mesma transação | `make acid-demo` |
| Esquema imposto pelo banco | `backend/copilot/validation.py`: `$jsonSchema` em `orders` | `make validation-demo` e a aba Validation do Atlas |
| Chave única | `backend/copilot/indexes.py`: `inventory` (sku, warehouse) `unique` | Atlas → `inventory` → Indexes |

## Esquema de `orders`

Todo pedido precisa de `tenantId`, `customerId`, `region`, `status`, `placedAt`, pelo menos 1 item,
`totals` (com `total` e `currency`) e `statusHistory`. O status é um destes:
`placed`, `processing`, `shipped`, `delivered`, `cancelled`, `return_requested`.
Campos fora da lista são aceitos: o esquema trava o essencial e deixa o resto flexível.

| Opção | Valor | Por quê |
|---|---|---|
| `validationLevel` | `moderate` | Confere inserções e alterações de pedidos válidos |
| `validationAction` | `error` (ou `warn` com `WARN=1`) | `error` recusa a escrita; `warn` só registra no log |

| Comando | Usuário | O que faz | Escreve? |
|---|---|---|---|
| `make validation-check` | `retail_ro` | Conta pedidos fora da regra com `find({$nor: [{$jsonSchema: …}]})` | Não |
| `make validation` | `seed_admin` | Liga a regra (`collMod`); para sem aplicar se algum pedido falhar | Só a regra |
| `make validation-demo` | `checkout_app` | Tenta gravar 3 pedidos inválidos e mostra cada regra quebrada | Não: transação sempre abortada |

No Atlas: Data Explorer → `retail_demo.orders` → aba **Validation** mostra a regra; **Insert Document**
com um pedido sem `customerId` devolve «Document failed validation».

## Tudo ou nada: `make acid-demo`

Um carrinho de 2 linhas em que a segunda pede 1 unidade a mais do que o armazém tem, rodando o
mesmo código do carrinho da loja (`CartCheckout.take_and_order`) como `checkout_app`.

| Momento | Estoque da linha 1 |
|---|---|
| Antes | N |
| Dentro da transação, depois da linha 1 | N − 1 |
| Linha 2 sem unidades → transação abortada | |
| Depois | N, e nenhum pedido gravado |

Opcional: `make acid-demo REGION=EU` (padrão `LATAM`).

## Testes

`backend/tests/test_validation.py` (sem banco) e `test_validation_local.py` (MongoDB local com
`LOCAL_ATLAS_URI`): os 300 pedidos do seed passam; compra, carrinho, pedido de ensaio e o passo do
Trigger de status continuam gravando com a regra ligada; um status desconhecido é recusado.
