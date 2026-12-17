# Preços por região

Cada região vende na própria moeda, com preço de prateleira próprio. Antes desta mudança o catálogo tinha
um número só e cada região trocava o símbolo (o Casaco de Lã Alder custava 212,19 em USD, EUR, BRL e SGD).

## Regra (um ponto só: `backend/copilot/pricing.py`)

1. O catálogo guarda o **preço base em USD** (`variants[].price`, já terminado em ,99) e o custo em USD
   (`variants[].unitCost`).
2. O preço da região = base ÷ cotação de referência, arredondado ao **final de varejo** da moeda mais próximo.
3. Frete e limite de frete grátis são **por moeda**; o imposto é 10% em todas as regiões, mostrado à parte.
4. O pedido grava `unitPrice` e `unitCost` já na moeda do pedido; `totals.totalUsd` continua em dólar.

| Moeda | Região | USD por unidade | Final | Frete | Frete grátis a partir de |
|---|---|---|---|---|---|
| USD | US | 1,00 | ,99 | 6,95 | 100 |
| EUR | EU | 1,08 | ,99 | 6,95 | 100 |
| BRL | LATAM | 0,185 | ,90 | 37,90 | 500 |
| SGD | APAC | 0,75 | ,90 | 9,90 | 130 |

Premissas (17/12/2026):

- As cotações são **de referência, inventadas e plausíveis**, não dados de mercado; são as mesmas que já
  davam origem a `fx_rates` e a `totalUsd`. Não há fonte externa.
- USD e EUR: frete e limite iguais às políticas da base de conhecimento (`shipping-us.md`, `shipping-eu.md`),
  para a Mira e a loja dizerem o mesmo.
- BRL e SGD: frete e limite em USD convertidos e arredondados para um valor redondo da moeda.
- Conversão direta, sem ajuste de mercado (no Brasil o preço real costuma ser maior por imposto de importação).

## Exemplo (3 produtos)

| Produto | USD | EUR | BRL | SGD |
|---|---|---|---|---|
| Casaco de Lã Alder (PRD-0001) | 211,99 | 195,99 | 1.145,90 | 282,90 |
| Tênis de Trilha Ember (PRD-0002) | 85,99 | 79,99 | 464,90 | 114,90 |
| Suéter Merino Cedar (PRD-0003) | 70,99 | 65,99 | 383,90 | 94,90 |

Carrinho com 1 casaco em BRL: subtotal 1.145,90 + frete 0 (acima de 500) + impostos 114,59 = **1.260,49**.

## Onde a regra é usada

Vitrine e página do produto (`store.card_from`), filtro de preço máximo (convertido para a base em USD e
conferido pelo preço de prateleira), carrinho e checkout (`checkout.offer_from` → `order_of_items`), pedido
gravado no Atlas, aba «Ao vivo» (lê o pedido), pedidos sintéticos e funil (`scripts/generate_data.py`,
`scripts/synthetic_checkout.py`), `channel_daily` e Charts (via `totalUsd`, sem mudança de campos).

A loja (front) espelha só frete, limite e imposto em `frontend/src/store/pricing.ts`, para a prévia do
carrinho; o preço chega pronto do servidor. `frontend/src/store/pricing.golden.json` tem 3 produtos × 4 moedas
e os dois lados são testados contra ele (`backend/tests/test_pricing.py`, `frontend/src/store/pricing.test.ts`).

## Para mudar uma cotação ou um frete

Mude `CURRENCY_RULES` em `pricing.py` e `SHIPPING` em `pricing.ts`, rode `make data`, regenere o arquivo
golden e rode `make test` e `npm test`. Depois disso o Atlas só muda com `make seed`.
