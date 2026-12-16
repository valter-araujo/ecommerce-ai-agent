# Demo checklist

> Source: infra-checklist.md (project file) and Valter's decisions of Dec 16. Tick `[x]` only with evidence.

## Atlas
- [x] Separate Atlas project created (ecommerce-ai-agent; Valter screenshot Dec 16 14:20 BRT)
- [x] Challenge credit applied (US$ 100 in Billing; Valter screenshot Dec 16 13:41 BRT)
- [x] M10 cluster active (retail-demo, MongoDB 9.0.9, ACTIVE; screenshot 14:20; copilot_app and seed_admin connect, app least privilege PASS in `make check` 16:42)
- [x] Users copilot_app, retail_ro and seed_admin created, with custom roles (screenshots 14:57 to 16:48)
- [ ] retail_ro read-only (writes refused)
- [x] Laptop IP in the access list (no 0.0.0.0/0) (VPS and laptop as /32; screenshot 14:27)
- [ ] Vector and text indexes Ready
- [ ] M30 cluster with 2 shards (Dec 22), deleted afterwards

## LLM
- [ ] Key with a spending limit, only in secrets/ (`make secret NAME=openai_api_key`)
- [ ] Model checked active on the day
- [ ] Embeddings cache committed

## Network and plan B
- [ ] Connection test at the venue or on the hotspot
- [ ] VPS with HTTPS and its IP in the Atlas list
- [ ] QR code with access code and limits
- [ ] LLM replay mode
- [ ] Plan B video and screenshots

## Rehearsals
- [ ] Friday Dec 18 dry run
- [ ] From-scratch rehearsal
- [ ] Code freeze Dec 22
