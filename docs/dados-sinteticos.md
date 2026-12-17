# Dados sintéticos da loja

Tudo é inventado e determinístico: `make data` gera os mesmos arquivos em `backend/data/seed/`,
e `make seed` carrega no Atlas (upsert por `_id`; remove o que o gerador não tem mais, nunca o que
tem `source: "live-demo"`). Números são plausíveis para uma loja de moda on-line, não medidos.

## Coleções e campos para o Atlas Charts

| Coleção | Documentos | Campos úteis |
|---|---|---|
| `customers` | 260 | `region`, `country`, `tier`, `createdAt`; nome inventado do país do cliente |
| `products` | 50 | `category`, `variants[].price` e `variants[].unitCost` (preço base e custo em USD; o preço de cada região sai de `copilot/pricing.py`, ver [precos-por-regiao.md](precos-por-regiao.md)) |
| `inventory` | 1.612 | `onHand`, `reserved` (nunca maior que `onHand`), `warehouse`, `region` |
| `orders` | 300 | `placedAt`, `status`, `region`, `coupon`, `totals.{subtotal,discount,shipping,tax,total,currency,totalUsd}`, `items[].{category,unitPrice,unitCost,qty}` (na moeda do pedido), `return.{reason,refundAmount,refundAmountUsd,currency,at}` |
| `shipments` | 282 | `eta`, `deliveredAt`, `onTime` (null enquanto em trânsito), `carrier` |
| `checkout_events` | 9.554 | `type` (`product_viewed` → `add_to_cart` → `checkout_started` → `buy_tapped` → `order_placed`, ou `sold_out`), `channel`, `utmSource`, `sessionId`, `value`, `currency`, `valueUsd`, `at`, `source` |
| `reviews` | 123 | `productId`, `category`, `rating` (1 a 5), `at`; sem texto |
| `marketing_spend` | 1.408 | `date`, `region`, `channel`, `amount`, `currency`, `amountUsd` |
| `channel_daily` | 2.073 | `date`, `region`, `channel`, `sessions`, `orders`, `revenueUsd`, `spendUsd`, `newCustomers` (ROAS e CAC num gráfico; gerado pelo `make seed`, sem as compras ao vivo) |
| `fx_rates` | 356 | `date`, `currency`, `usdPerUnit` (USD = 1) |

Os valores em dólar usam a cotação de `fx_rates` do mesmo dia (o Atlas Charts não faz `$lookup` na consulta do gráfico). A compra ao vivo usa as cotações de referência de `copilot/pricing.py`.

## O que os números dizem (medido nos arquivos, 17/12)

- Recompra: 183 clientes compraram, 31,1% com mais de um pedido; 77 nunca compraram.
- Funil: 7.500 sessões, 12,1% põem no carrinho, 6,1% iniciam checkout, 4,0% compram.
- Entrega: 11% chegam depois do `eta`; prometido US/EU 4 dias, LATAM 7, APAC 6.
- Cupons em 30% dos pedidos (`WELCOME10`, `PLUS20`, `XMAS15`).
- Mídia paga: 15% da receita da região, +30% em dezembro; canais iguais aos de `checkout_events`.
- Câmbio: passeio aleatório pequeno a partir de EUR 1,08, BRL 0,185, SGD 0,75 dólar (não é cotação real).

## O que não muda

Os clientes do roteiro (`CUS-0001` Javier Ortega, `CUS-0002` Marcus Tan, `CUS-0003` Ethan Carter,
`CUS-0004` Diego Ramírez, `CUS-0020` Ana Souza) mantêm os mesmos pedidos, datas, status e entregas
(`ORD-100001`, `ORD-100002`, `ORD-100006`, `ORD-100023`, `ORD-100064`, `ORD-100248`, `ORD-100260`).
Cada enriquecimento usa o próprio gerador aleatório, então os produtos e o estoque continuam iguais.
