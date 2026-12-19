# Mapa funcional de capacidades

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="mapa-capacidades-ecommerce-dark.png">
  <img alt="Mapa funcional de capacidades do e-commerce MyOnlineRetail, com as capacidades que a demo entrega pintadas" src="mapa-capacidades-ecommerce-light.png">
</picture>

Os 13 domínios de capacidade de um e-commerce, com 74 capacidades.
Interoperabilidade, Dados e Analytics e Segurança atravessam todos os domínios.
As cores mostram o que esta demo cobre.

| Cor | Significado | Quantas |
|---|---|---|
| Fundo verde-água | A demo entrega a capacidade | 10 |
| Borda verde-água tracejada | A demo entrega uma parte | 18 |
| Sem cor | Fora da demo | 46 |

## O que a demo cobre

| Capacidade | Cobertura | O que falta ou como é feito |
|---|---|---|
| Análise avançada e IA | inteira | |
| Armazenamento de dados | inteira | |
| Autoatendimento do cliente | inteira | |
| Busca e navegação | inteira | |
| Fechamento da compra | inteira | |
| Gestão de cesta de compra | inteira | |
| Loja online | inteira | |
| Personalização | inteira | |
| Recomendação de produtos | inteira | |
| Visualização e relatórios | inteira | |
| Aplicativo móvel | em parte | Web responsiva aberta pelo QR, não app de loja |
| Atendimento multicanal | em parte | Web, voz e WhatsApp com IA, sem atendente humano |
| Autenticação e autorização | em parte | Papéis de menor privilégio, login simulado |
| Avaliações de clientes | em parte | Notas exibidas do seed, sem envio |
| Continuidade do negócio | em parte | Replica set de 3 nós com failover automático e backup no M10; multirregião e sharding só na proposta |
| Gestão da conta do cliente | em parte | Consulta, favoritos e preferências |
| Gestão de estoque | em parte | Baixa transacional por região, sem reposição |
| Gestão de interações com o cliente | em parte | Memória da Mira entre canais, sem CRM |
| Gestão de pagamentos | em parte | Parcelas exibidas, sem pagamento real |
| Gestão de pedidos | em parte | Consulta do cliente, sem back-office |
| Ingestão de dados | em parte | Seed e embeddings por script |
| Logística reversa e devoluções | em parte | Só o prazo de troca |
| Mensageria e eventos | em parte | Change Streams para a compra ao vivo |
| Privacidade de dados | em parte | Esquecer memória e apagar preferências |
| Regras de preço | em parte | Preço e moeda por região, sem motor de regras |
| Resposta a incidentes | em parte | Monitoramento no Atlas e Grafana e rollback da VPS, sem plantão formal |
| Visibilidade da entrega | em parte | Status avançado por Trigger, entrega simulada |
| Voz do cliente | em parte | Só o botão de reportar problema |
