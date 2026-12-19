# Objeções prováveis da banca (FIM-03)

Folha de bolso para o bloco «Handling objections» (30–40 min do Discovery) e para as perguntas da demo.
Escrita em 17/12/2026. Fontes: documento do Role Play e deck de apresentação (pasta do OneDrive), pesquisa em
`/mnt/project-files/pesquisa/` e o que foi medido no M10 `retail-demo` e na VPS em 16/12.

**Como ler a coluna Evidência:** **M** = medido neste projeto · **L** = lido em fonte (deck ou página da MongoDB,
número informado pelo fornecedor) · **I** = inferido, minha leitura · **NV** = não verificado, não afirmar como fato.

## O roteiro de cada resposta (do documento do Role Play)

1. Reconhecer sem defender. 2. Esclarecer o requisito com uma pergunta. 3. Responder com um trade-off concreto.
4. Mostrar no Atlas ou na demo. 5. Perguntar «isso muda a sua visão?». 6. Registrar o que falta como próximo passo.

## Números do caso para ter na ponta da língua (L, deck slides 11 e 12)

| Item | Valor |
|---|---|
| Usuários e volume | 200M usuários, 50M transações/dia (média ≈ 580/s, conta minha; pico não informado) |
| Distribuição | US 40%, EU 40%, América do Sul 10%, APAC 10% |
| Dor | ciclo de mudança de ~14 semanas; US$ 150M/ano perdidos fora de US/UK; **US$ 2,3M por dia** de outage no pico |
| Meta | conversão 4% → 8%; retenção 9% → 15%; +US$ 150M/ano; GDPR sem concessão |

Atenção: o número certo do deck é **US$ 2,3M/dia**, não 2,4M.

## Objeções do Discovery

| # | Objeção | Pergunta para esclarecer | Resposta curta (com o trade-off) | Mostrar | Evidência | Próximo passo |
|---|---|---|---|---|---|---|
| 1 | «Já usamos Oracle; o time é Java.» | O que dói hoje: o modelo, a licença ou o ciclo de 14 semanas? | Não é trocar tudo: o catálogo e o fulfillment novos nascem em documentos; o Oracle segue onde está estável. Java tem driver oficial e Spring Data MongoDB; o time continua no Spring Boot. Trade-off: modelar por padrão de acesso exige treino, não é cópia das tabelas. | Slide 29 (3 tabelas × 1 documento); um pedido em `orders` no Data Explorer | L: deck slides 29, 38 (Java), 76 (começar só leitura). L: Radial e Kiabi saíram do Oracle. NV: trecho Java/Spring nesta demo (não existe; a API é FastAPI) | Workshop de modelagem do catálogo com 2 devs Java |
| 2 | «O esforço de migração e o lock-in.» | Lock-in de quê: nuvem, banco ou API? Qual sistema migra primeiro? | Nuvem: o mesmo Atlas roda em AWS, Google e Azure, e há versão autogerenciada (Enterprise Advanced) e Community. Banco: o trade-off é real, a consulta é MQL e não SQL; o que reduz é o Relational Migrator (mapeia, migra, gera código) e começar por uma camada só leitura. | Slides 47 (multi-cloud), 56 (onde roda), 79 (Relational Migrator), 76 (4 estágios) | L: deck. L: Radial usou Relational Migrator; Kiabi ~100 ms em 640 lojas. I: catálogo é o melhor primeiro alvo (muda de forma, lido muito) | PoC com Relational Migrator num recorte do catálogo |
| 3 | «Precisamos de governança e controle de esquema.» | Quem aprova mudança de esquema hoje e quanto tempo leva? | Esquema flexível não é sem esquema: validação por JSON Schema no banco controla o que entra, e o campo novo entra sem janela de migração. Trade-off: a disciplina sai do DDL e vai para a validação e a revisão de código. | Slide 32 (evoluir sem migração) | L: deck slide 32. M: na demo, os papéis por coleção (`access.py`) controlam quem grava o quê. NV: a demo **não** usa `$jsonSchema` hoje; não dizer que usa | Definir regras de validação do catálogo no PoC |
| 4 | «Desempenho previsível no pico (Black Friday).» | Qual o pico de leituras e escritas e a latência aceitável por região? | Três alavancas: auto-scaling entre os tiers que vocês definem, sharding para escalar escrita e isolamento de carga (nós de analytics e de busca separados do transacional). Trade-off: auto-scaling reage em minutos, não segundos; para um pico conhecido, escalar antes. | Slides 49–51; no Atlas, Metrics do M10 e o botão de editar tier | L: deck. M: M10 com latência média 0,26 ms e pico de 125 conexões (carga mínima, não representa produção). NV: nenhum teste de carga feito | Teste de carga com perfil de Black Friday no PoC |
| 5 | «Escala de 200M usuários e 50M transações/dia.» | Qual entidade cresce mais: pedido, sessão ou catálogo? Quanto tempo o pedido fica «quente»? | Sharding horizontal com chave que começa pela região: cada shard é um replica set, shards entram online. Pedido antigo vai para Online Archive, mais barato e ainda consultável. Trade-off: a escolha da chave de shard é a decisão mais difícil de mudar depois. Explicação no pitch (a demo roda no M10, sem shards); índice `region + status + placedAt` em `orders` | M: índices com `region` como prefixo no código; o `seed` grava por `_id + region`. L: Online Archive a partir do M10; Decathlon usa sharding por zona em 60 países. NV: sharding não demonstrado (decisão de 17/12: sempre M10) | Validar a chave de shard com a distribuição real de pedidos |
| 6 | «GDPR e residência de dados.» | Quais dados são pessoais e onde precisam morar? Qual o prazo de exclusão? | Global Clusters fixam o dado do cliente da UE em região da UE. Na demo: retenção por índice TTL (7 dias na memória curta, 180 na longa), «esqueça minhas preferências» apaga e audita, e PII é barrada da memória longa. Queryable Encryption cifra o campo e ainda deixa pesquisar. Trade-off: zona exige M30+ e chave de shard com a região. | Pedir «forget my preferences» ao vivo e mostrar `memory_audit` | M: `make smoke` 9/9 no M10 (inclui o cenário 5, forget). M: TTL e filtro de PII no código. L: Queryable Encryption GA em 06/10/2026; deck slide 60 (GDPR ready). NV: cluster da demo está em sa-east-1 (dados sintéticos) | Mapear dados pessoais e zonas UE/US no PoC |
| 7 | «Segurança não aceita um serviço gerenciado caixa-preta.» | O que o time de segurança precisa ver: chaves, rede, auditoria? | Vocês controlam usuários, papéis, rede e chaves; o Atlas cuida de patch e backup. Cifra em trânsito, em repouso e em uso; endpoints privados; SSO. Trade-off: menos acesso ao sistema operacional do servidor. | Database Access: 3 usuários de menor privilégio; Network Access sem `0.0.0.0/0` | M: `make check` 26/26, privilégio mínimo PASS para `copilot_app` e `retail_ro`; lista de IPs só VPS e notebook. M: caso real de 16/12 — o `check_env` pegou um usuário com papéis a mais que a tela não mostrava. L: deck slides 57–60 | Revisão com segurança: auditoria, chaves do cliente, private endpoint |
| 8 | «Nossos devs não conhecem MongoDB.» | Quantos devs, e quais já usam JSON/REST? | Documento é o objeto que o Java já tem; drivers oficiais, Compass e extensão de IDE. Prova: esta demo foi do repositório vazio à publicação em HTTPS no mesmo dia (16/12, 13:30 → 18:30 BRT), por um ex-DBA Oracle com ajuda de IA. Trade-off: modelagem precisa de treino (MongoDB University, serviços profissionais). | Slide 38 (linguagens); o repositório | M: datas dos PRs no GitHub. L: deck slides 38, 80 | Trilha de treino + 1 sprint pareado no PoC |
| 9 | «Por que transacional e analítico na mesma plataforma?» | Que painéis faltam hoje e com que atraso chegam? | Um dado, várias cargas: nós de analytics leem sem disputar com o checkout; Charts lê direto do Atlas; sem ETL para o painel operacional. Trade-off: data warehouse continua para histórico pesado. | Slide 48 (sem contenção) | L: deck. L: ICA Gruppen usa Atlas Charts. NV: nada disso montado na demo ainda | Listar 3 painéis do PoC |
| 10 | «Quanto custa?» | Comparado com o quê: licença Oracle + infra + DBAs? | Custo por hora, sem licença à parte, liga/desliga e muda de tier sem migrar. Na demo, um M10 em São Paulo custa US$ 0,12/h. Trade-off: em escala o preço depende de tier, shards, backup e tráfego; montar TCO com os números deles. | Billing do projeto `ecommerce-ai-agent` | M: crédito de US$ 100 aplicado; estimativa da demo ≈ US$ 35–40 (M10 a semana + M30 2 shards ~8 h). L: M30 US$ 0,54/h por shard (N. Virginia, lido 16/12). NV: preço para o volume do cliente | Workshop de TCO com os custos atuais do Oracle |
| 11 | «E a consistência? Documento não é ACID.» | Que operação precisa ser tudo ou nada? | Escrita num documento é atômica; transação ACID entre coleções quando precisa; write concern `majority` garante que a escrita sobrevive a falha do primário. Trade-off: transação longa custa desempenho, por isso modelar para precisar pouco dela. | Slides 33 e 44 | L: deck. M: na demo, a memória longa substitui por chave única (sem duplicar fato). NV: a demo não tem transação multi-documento (compra como transação é ideia, não feita) | Identificar os 2–3 fluxos que exigem transação |

## Perguntas prováveis na demo técnica (papéis do Role Play)

| # | Quem pergunta | Pergunta | Resposta curta | Evidência |
|---|---|---|---|---|
| 12 | Segurança | «O agente pode apagar pedidos ou inventar resposta?» | O grafo decide em código; o LLM só redige, propõe fatos e desempata rota, sem ferramenta e sem banco. Escrita e injeção caem em `refuse` antes do LLM, e o `retail_ro` nem consegue gravar. Sem trecho acima do piso, responde «não encontrei». | M: smoke 4c (pedidos não mudam) e 3b no M10. I: piso 0,72 ainda é chute (3b deu 0,682 sem fonte) |
| 13 | Segurança | «O texto do cliente vai para a OpenAI?» | Vai a pergunta e os trechos, não o banco. Em produção: provedor com residência na UE ou embeddings Voyage AI no próprio Atlas. Trade-off: troca de modelo exige recalcular embeddings. | M: arquitetura (LLM fora do banco). NV: opções de residência do provedor |
| 14 | DBA | «Como a memória não cresce para sempre?» | TTL no índice: 7 dias na curta, 180 dias sem confirmação na longa; o MongoDB apaga sozinho. A auditoria não expira. | M: índices TTL criados no M10 (`make check`) |
| 15 | Arquiteto | «Isso aguenta 200M usuários?» | A demo prova o desenho, não a escala; a escala vem de sharding por região (explicado no pitch) e do PoC com carga. | Igual às linhas 4 e 5 |

## O que NÃO dizer

- Que a demo tem validação de esquema, transação multi-documento, teste de carga, Charts ou Online Archive: ainda não tem.
- Números de clientes como se fossem medidos aqui: são da MongoDB.
- Que JavaScript deriva de Java.
- O código do voucher do Atlas.
