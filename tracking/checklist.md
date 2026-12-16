# Checklist da demo

> Fonte: infra-checklist.md (arquivo do projeto) e decisões do Valter de 16/12. Marque `[x]` só com evidência.

## Atlas
- [ ] Projeto Atlas separado criado
- [ ] Crédito do challenge aplicado
- [ ] Cluster M10 ativo
- [ ] Usuários copilot_app, orders_ro e seed_admin criados
- [ ] orders_ro só leitura (escrita recusada)
- [ ] IP do notebook na lista de acesso (sem 0.0.0.0/0)
- [ ] Índices vetorial e de texto Ready
- [ ] Cluster M30 com 2 shards (22/12) e apagado depois

## LLM
- [ ] Chave com limite de gasto só no .env
- [ ] Modelo ativo conferido no dia
- [ ] Cache de embeddings commitado

## Rede e plano B
- [ ] Teste de conexão no local ou no hotspot
- [ ] VPS com HTTPS e IP na lista do Atlas
- [ ] QR Code com código de acesso e limites
- [ ] Modo replay do LLM
- [ ] Vídeo e capturas do plano B

## Ensaios
- [ ] Dry run de sexta 18/12
- [ ] Ensaio do zero em cluster limpo
- [ ] Congelamento 22/12
