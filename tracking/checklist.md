# Demo checklist

> Source: infra-checklist.md (project file) and Valter's decisions of Dec 16. Tick `[x]` only with evidence.

## Atlas
- [x] Separate Atlas project created (ecommerce-ai-agent; Valter screenshot Dec 16 14:20 BRT)
- [x] Challenge credit applied (US$ 100 in Billing; Valter screenshot Dec 16 13:41 BRT)
- [x] M10 cluster active (retail-demo, MongoDB 9.0.9, ACTIVE; screenshot 14:20; copilot_app and seed_admin connect, app least privilege PASS in `make check` 16:42)
- [x] Users copilot_app, retail_ro and seed_admin created, with custom roles (screenshots 14:57 to 16:48)
- [x] retail_ro read-only (writes refused) (`make check` 26/26 on the M10, 17:31 BRT)
- [x] Laptop IP in the access list (no 0.0.0.0/0) (VPS and laptop as /32; screenshot 14:27)
- [x] Vector and text indexes Ready (`make check` 26/26 and `make smoke` 9/9 on the M10, 17:31 and 17:36 BRT)
- [x] Auto-scaling off, cluster stays at M10 (Atlas Overview: Tier M10, Auto-scaling OFF; Valter screenshot Dec 16 18:24 BRT)
- [ ] M30 cluster with 2 shards (Dec 22), deleted afterwards

## LLM
- [ ] Key with a spending limit, only in secrets/ (`make secret NAME=openai_api_key`)
- [ ] Model checked active on the day
- [x] Embeddings cache committed (PR 30)

## Network and plan B
- [ ] Connection test at the venue or on the hotspot
- [x] VPS with HTTPS and its IP in the Atlas list (https://retail-demo.logusconsultoria.com.br, certificate valid to Mar 16 2027, /api/health mongodb ok, 18:30 BRT; IP /32 in the list, screenshot 14:27)
- [ ] QR code with access code and limits
- [ ] LLM replay mode
- [ ] Plan B video and screenshots

## Rehearsals
- [ ] Friday Dec 18 dry run
- [ ] From-scratch rehearsal
- [ ] Code freeze Dec 22
