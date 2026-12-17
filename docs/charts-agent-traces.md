# Atlas Charts sobre `agent_traces` (DIF-09)

Cada pergunta ao agente grava um documento em `retail_demo.agent_traces`. Este guia monta 6 gráficos no Atlas Charts a partir dele. Quem cria os gráficos é o Valter, no Atlas; o repositório só deixa os dados prontos.

Os nomes dos menus vêm da documentação do Atlas Charts (lida em 17/12/2026), não de uma tela aberta. Se algum nome estiver diferente na tela, vale o que a tela mostra.

## Campos que os gráficos usam

| Campo | Tipo | O que é |
|---|---|---|
| `at` | data (UTC) | hora da pergunta |
| `locale` | texto | idioma da tela: `en`, `pt-BR`, `es` |
| `region` | texto | região do cliente: `EU`, `US`, `LATAM`, `APAC` |
| `role` | texto | `customer` ou `agent` |
| `route` | texto | `retrieve`, `orders`, `direct`, `refuse`, `forget` |
| `outcome` | texto | `answered`, `not_found`, `refused`, `forgotten`, `error` (o Charts agrupa texto, não sim/não) |
| `notFound` | sim/não | o mesmo que `outcome = not_found`, para filtros |
| `totalMs` | número | tempo total da pergunta, em ms |
| `steps` | vetor | uma linha por leitura, gravação ou decisão do agente (`node`, `op`, `collection`, `ms`); cada linha tem o próprio tempo |
| `nodes` | vetor | um item por nó executado: `node`, `ms` (tempo do nó inteiro). Use este para latência por nó |
| `llm.calls` | número | chamadas ao LLM na pergunta (resposta, desempate de rota, extração de fatos) |
| `llm.inputTokens`, `llm.outputTokens` | número | tokens somados de todas as chamadas que informam tokens |
| `llm.ms` | número | tempo somado das chamadas ao LLM |
| `llm.costUsd` | número | custo estimado (preço configurado × tokens) |
| `source` | texto | `live`, `replay` ou `synthetic` |

Não há texto de pergunta nem de resposta no documento.

## Antes dos gráficos (uma vez)

Depois que o PR do DIF-09 estiver na main e a pasta local atualizada:

```bash
cd ~/Developer/ecommerce-ai-agent && make indexes && make traces-synthetic
```

`make traces-synthetic` grava cerca de 1.500 perguntas fabricadas nos últimos 14 dias, todas com `source = synthetic`. Para apagar só elas: `cd ~/Developer/ecommerce-ai-agent && make traces-synthetic-clear`.

## Ligar o Charts à coleção

1. ONDE: Atlas, projeto `ecommerce-ai-agent`, aba **Charts** no topo. Na primeira vez o Charts pede para ser ativado no projeto.
2. ONDE: Charts → **Data Sources** → **Add Data Source**. ESCOLHA: cluster `retail-demo`, banco `retail_demo`, coleção `agent_traces`.
3. ONDE: Charts → **Dashboards** → **Add Dashboard**. NOME: `Agent traces`.
4. ONDE: no dashboard, **Add Dashboard Filter** → campo `source`. Assim um clique troca entre tráfego fabricado (`synthetic`) e real (`live`). Na banca, diga qual está ligado.

Para cada gráfico abaixo: no dashboard, **Add Chart**, fonte `agent_traces`, escolha o tipo e arraste os campos para os canais indicados.

## Os 6 gráficos

| # | Gráfico | Tipo | Canais | Pergunta que responde |
|---|---|---|---|---|
| 1 | Perguntas por hora do dia | Line | X: `at`, Binning **Hour**, **Periodic** ligado · Y: `_id`, **count** · Series: `locale` | Quando a loja mais usa o agente |
| 2 | Latência por nó | Bar (horizontal) | Y: `nodes.node` (em `nodes`, escolha **Unwind array**) · X: `nodes.ms`, **median**; segundo X: `nodes.ms`, **max** | Qual passo pesa no tempo de resposta |
| 3 | Rota por idioma | Stacked Column | X: `locale` · Y: `_id`, **count** · Series: `route` | O que cada idioma pergunta |
| 4 | «Não encontrei» por idioma | 100% Stacked Column | X: `locale` · Y: `_id`, **count** · Series: `outcome` | Onde a base de conhecimento falha |
| 5 | Custo por dia | Column | X: `at`, Binning **Date of the Month**, **Periodic** desligado · Y: `llm.costUsd`, **sum** | Quanto o LLM custa |
| 6 | Tempo total | Number | Value: `totalMs`, **median** | O número de topo para a banca |

Observações:

- Percentil 95 não existe nas opções de agregação do Charts (documentação lida em 17/12). Por isso o gráfico 2 usa mediana e máximo. A mediana do Charts é aproximada e exige MongoDB 7.0 ou mais novo; o cluster é 9.0.
- No gráfico 2, use `nodes`, não `steps`: em `steps`, um nó com duas leituras (`load_memory`, `forget`) aparece duas vezes com o mesmo tempo e seria contado em dobro. `Unwind array` transforma cada nó numa linha. Isso foi inferido da documentação, que não traz esse exemplo exato.
- Fuso: `at` está em UTC. Não conferi se o Charts permite mostrar no horário de Brasília. Se não permitir, as horas do gráfico 1 ficam 3 horas à frente.

## Números esperados com os dados fabricados

Medido em 17/12/2026 num Atlas local (`mongodb-atlas-local:8`) com os 1.500 documentos de `make traces-synthetic`. São faixas inventadas, não medições do agente real:

| Medida | Valor |
|---|---|
| `outcome` | answered 1.319 · not_found 58 · refused 93 · forgotten 30 |
| Mediana de `nodes.ms` | answer 1.348 · retrieve 101 · orders_lookup 24 · load_memory 15 · resolve_scope 12 |
| Tamanho médio do documento | 1,5 KB |
| Custo somado | US$ 0,28 |
