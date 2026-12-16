# Demo checklist

> Source: infra-checklist.md (project file) and Valter's decisions of Dec 16. Tick `[x]` only with evidence.

## Atlas
- [ ] Separate Atlas project created
- [ ] Challenge credit applied
- [ ] M10 cluster active
- [ ] Users copilot_app, orders_ro and seed_admin created
- [ ] orders_ro read-only (writes refused)
- [ ] Laptop IP in the access list (no 0.0.0.0/0)
- [ ] Vector and text indexes Ready
- [ ] M30 cluster with 2 shards (Dec 22), deleted afterwards

## LLM
- [ ] Key with a spending limit, only in .env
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
