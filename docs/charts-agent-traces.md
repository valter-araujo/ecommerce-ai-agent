# Atlas Charts sobre `agent_traces` (DIF-09)

Cada pergunta ao agente grava um documento em `retail_demo.agent_traces`. Este guia monta 6 gráficos no Atlas Charts a partir dele. Os gráficos são criados à mão, no Atlas; o repositório só deixa os dados prontos.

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

Conferido na tela do Atlas em 17/12/2026: o Charts não fica mais numa aba no topo; ele se chama **Visualization** no menu lateral.

1. ONDE: Atlas, projeto `ecommerce-ai-agent`, menu lateral → **SERVICES** → **Visualization**. Na primeira vez ele mostra «Where would you like to start?»: escolha **Chart builder**.
2. ONDE: Visualization → **Project Dashboards** → **Add Dashboard**. NOME: `Agent traces`. (Um dashboard vazio «<nome>'s Dashboard» é criado sozinho na ativação e pode ser ignorado.)
3. ONDE: no dashboard, **Add Chart** → **Select Data Source** → aba **Project** → `retail-demo (Cluster)` → `retail_demo` → `agent_traces` → **Select**. Nos gráficos seguintes a fonte aparece na aba **Suggested**.
4. ONDE: no dashboard, ícone de funil → **Edit Filters** → arraste `source` para o painel e deixe marcado só `synthetic` → **Apply Filters**. Assim um clique troca entre tráfego fabricado (`synthetic`) e real (`live`). Na apresentação, diga qual está ligado.

Modo **NATURAL LANGUAGE** do construtor: funciona, mas no teste de 17/12 errou o gráfico 1 (fez barras por idioma e ignorou a hora). Se usar, confira sempre na aba **CLASSIC**. Ele envia ao Azure OpenAI o texto pedido, os nomes e tipos dos campos e valores de exemplo ([AI and Data Usage](https://www.mongodb.com/docs/charts/ai-and-data-usage-information/)).

Para cada gráfico abaixo: no dashboard, **Add Chart**, fonte `agent_traces`, escolha o tipo e arraste os campos para os canais indicados.

## Os 6 gráficos

| # | Gráfico | Tipo | Canais | Pergunta que responde |
|---|---|---|---|---|
| 1 | Perguntas por hora do dia | Discrete Line | X: `at`, Binning **Hour**, **Periodic** ligado · Y: `_id`, **count** · Series: `locale` | Quando a loja mais usa o agente |
| 2 | Latência por nó | Grouped Bar | Y: `nodes.node` (em `nodes`, escolha **Unwind array**) · X: `nodes.ms`, **median**; segundo X: `nodes.ms`, **max** | Qual passo pesa no tempo de resposta |
| 3 | Rota por idioma | Stacked Column | X: `locale` · Y: `_id`, **count** · Series: `route` | O que cada idioma pergunta |
| 4 | «Não encontrei» por idioma | 100% Stacked Column | X: `locale` · Y: `_id`, **count** · Series: `outcome` | Onde a base de conhecimento falha |
| 5 | Custo por dia | Grouped Column | X: `at`, Binning **Date of the Month**, **Periodic** desligado · Y: `llm.costUsd`, **sum** | Quanto o LLM custa |
| 6 | Tempo total | Number | Value: `totalMs`, **median** | O número de topo do painel |

Observações:

- Percentil 95 não existe nas opções de agregação do Charts (documentação lida em 17/12). Por isso o gráfico 2 usa mediana e máximo. A mediana do Charts é aproximada e exige MongoDB 7.0 ou mais novo; o cluster é 9.0.
- No gráfico 2, use `nodes`, não `steps`: em `steps`, um nó com duas leituras (`load_memory`, `forget`) aparece duas vezes com o mesmo tempo e seria contado em dobro. `Unwind array` transforma cada nó numa linha; escolha **Unwind array** nos três campos (`node`, `ms` mediana, `ms` máximo). Conferido na tela em 17/12: as medianas batem com a tabela abaixo.
- Fuso: `at` é gravado em UTC. Nos gráficos 1 e 5, ligue o fuso de Brasília em Customize → Fields → `at` → **Convert Time Zone** → **(UTC-03:00) Brasilia**. O Charts reagrupa as horas e os dias no fuso escolhido; não é só o rótulo (conferido em 17/12: o pico das 13h UTC passou para as 10h). Ponha «(BRT)» no título e no eixo.

## Números esperados com os dados fabricados

Medido em 17/12/2026 num Atlas local (`mongodb-atlas-local:8`) com os 1.500 documentos de `make traces-synthetic`. São faixas inventadas, não medições do agente real:

| Medida | Valor |
|---|---|
| `outcome` | answered 1.319 · not_found 58 · refused 93 · forgotten 30 |
| Mediana de `nodes.ms` | answer 1.348 · retrieve 101 · orders_lookup 24 · load_memory 15 · resolve_scope 12 |
| Tamanho médio do documento | 1,5 KB |
| Custo somado | US$ 0,28 |
