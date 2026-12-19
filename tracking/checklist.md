# Demo checklist

> Source: infra-checklist.md (project file) and the owner's decisions of Dec 16. Tick `[x]` only with evidence.

## Atlas
- [x] Separate Atlas project created (ecommerce-ai-agent; owner screenshot Dec 16 14:20 BRT)
- [x] Atlas credit applied (US$ 100 in Billing; owner screenshot Dec 16 13:41 BRT)
- [x] M10 cluster active (retail-demo, MongoDB 9.0.9, ACTIVE; screenshot 14:20; copilot_app and seed_admin connect, app least privilege PASS in `make check` 16:42)
- [x] Users copilot_app, retail_ro and seed_admin created, with custom roles (screenshots 14:57 to 16:48)
- [x] retail_ro read-only (writes refused) (`make check` 26/26 on the M10, 17:31 BRT)
- [x] Laptop IP in the access list (no 0.0.0.0/0) (VPS and laptop as /32; screenshot 14:27)
- [x] Vector and text indexes Ready (`make check` 26/26 and `make smoke` 9/9 on the M10, 17:31 and 17:36 BRT)
- [x] Auto-scaling off, cluster stays at M10 (Atlas Overview: Tier M10, Auto-scaling OFF; owner screenshot Dec 16 18:24 BRT)
- [x] Always M10: no M30 and no sharding in the demo, sharding only as a presentation proposal (owner, Dec 17 11:07 BRT)
- [x] Orders schema validator applied in Atlas, title "Order schema: required fields" (PR 181, PR 195)
- [x] seed_admin has clusterMonitor (PR 196)

## LLM
- [x] Key only in secrets/ and a daily spending cap in the app for phone visitors (PR 132)
- [ ] Spending limit on the OpenAI project itself (owner, in the OpenAI dashboard; not verified)
- [ ] Model checked active on the day
- [x] Embeddings cache committed (PR 30)

## Network and plan B
- [ ] Connection test at the venue or on the hotspot
- [x] VPS with HTTPS and its IP in the Atlas list (the public domain (PUBLIC_HOST), certificate valid to Mar 16 2027, /api/health mongodb ok, 18:30 BRT; IP /32 in the list, screenshot 14:27)
- [x] QR code with access code; no per-visitor limits, a daily spending cap instead (owner decision Dec 17, PR 132)
- [x] LLM replay mode (DIF-06: PR 56, smoke scenarios recorded on the M10 in PR 97)
- [ ] Plan B video and screenshots
- [ ] Store purchase from a real phone through the QR code on the VPS
- [x] Grafana Cloud dashboard live, checked panel by panel (DIF-02, PR 122, Dec 17 19:10 BRT)

## CI
- [x] CI runner in the Lima VM retail-ci on the Mac; first run green (Dec 17 13:15 BRT)
- [x] CI kept on until the demo (owner Dec 18, "Pode ligar o CI.")
- [ ] CI off on demo day, Dec 23 morning (CI-02)

## Rehearsals
- [ ] Friday Dec 18 dry run
- [ ] From-scratch rehearsal
- [ ] Code freeze Dec 22
