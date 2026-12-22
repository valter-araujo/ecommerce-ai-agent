# Shortcuts. Every target runs from backend/ inside the virtualenv .venv.
PY := ../.venv/bin/python
# Public domain of the store: PUBLIC_HOST from the local .env (no default; example in .env.example).
STORE_DOMAIN ?= $(shell sed -n 's/^PUBLIC_HOST=//p' .env 2>/dev/null | tail -n 1 | tr -d '"')
NEED_DOMAIN = @test -n "$(STORE_DOMAIN)" || { echo "missing PUBLIC_HOST: add PUBLIC_HOST=... to .env (example in .env.example)"; exit 1; }

.PHONY: dashboard install fmt lint secret secrets-migrate secrets-status access-codes whatsapp-verify-token agent-link customer-link store-link store-qr web web-test vps-check vps-secrets vps-deploy vps-rollback vps-status vps-rotate-codes data seed indexes traces-synthetic traces-synthetic-clear memory-status memory-reembed memory-synthetic location-status location-backfill location-undo stock-reset restock check fusion-measure explain test api smoke scene replay-record replay-check failover-watch order-status trigger-test validation validation-check validation-demo acid-demo

install:            ## create .venv and install pinned dependencies
	python3.12 -m venv .venv && .venv/bin/pip install -r backend/requirements-dev.txt -c backend/requirements.lock

fmt:                ## format the code and sort imports (ruff, rules in backend/ruff.toml)
	cd backend && ../.venv/bin/ruff format . && ../.venv/bin/ruff check --select I --fix .

lint:               ## check formatting and lint rules without changing files
	cd backend && ../.venv/bin/ruff format --check . && ../.venv/bin/ruff check .

secret:             ## save one secret from the clipboard (macOS), then clear it: make secret NAME=openai_api_key
	@test -n "$(NAME)" || { echo "usage: make secret NAME=<mongodb_copilot_app_password|mongodb_retail_ro_password|mongodb_checkout_app_password|mongodb_demo_reset_password|mongodb_seed_admin_password|openai_api_key|meta_app_secret|meta_whatsapp_token|mongodb_metrics_ro_password|grafana_cloud_metrics_token|voyage_api_key> (access codes: make access-codes)"; exit 1; }
	cd backend && pbpaste | $(PY) -m scripts.manage_secrets set $(NAME) && pbcopy < /dev/null

secrets-migrate:    ## old format (connection strings in .env or secrets/) -> one password per file, host in .env
	cd backend && $(PY) -m scripts.manage_secrets migrate

secrets-status:     ## list which secrets exist and whether only you can read them
	cd backend && $(PY) -m scripts.manage_secrets status

access-codes:       ## create the access codes of the two modes (support agent, customer) if missing
	cd backend && $(PY) -m scripts.manage_secrets access-codes

whatsapp-verify-token: ## create the WhatsApp webhook verify token if missing and copy it to the clipboard, without showing it
	cd backend && $(PY) -m scripts.manage_secrets whatsapp-verify-token | pbcopy && echo "verify token copied; paste it in Meta (WhatsApp -> Configuration -> Verify token)"

agent-link:         ## copy the projector address (support-agent mode) to the clipboard, without showing it
	cd backend && $(PY) -m scripts.manage_secrets agent-link | pbcopy && echo "projector address copied; paste it in the browser"

customer-link:      ## copy the phone address (customer mode, same as the QR) to the clipboard, without showing it
	cd backend && $(PY) -m scripts.manage_secrets customer-link | pbcopy && echo "customer address copied; paste it in the browser"

store-link:         ## copy the public store address (/loja, customer code) to the clipboard, without showing it
	$(NEED_DOMAIN)
	cd backend && PUBLIC_URL=https://$(STORE_DOMAIN) $(PY) -m scripts.manage_secrets store-link | pbcopy && echo "store address copied; paste it in the browser"

store-qr:           ## QR Code of the store (customer code inside) for the presentation: presentation-assets/qr-loja.png + .svg, not committed
	$(NEED_DOMAIN)
	mkdir -p presentation-assets && cd backend && PUBLIC_URL=https://$(STORE_DOMAIN) $(PY) -m scripts.manage_secrets store-link | (cd ../frontend && node scripts/store-qr.mjs ../presentation-assets/qr-loja)

data:               ## regenerate the synthetic JSON files (deterministic)
	cd backend && $(PY) -m scripts.generate_data

price-catalog:      ## every product x currency: price, tax, order (frontend/src/store/pricing.catalog.json, tested both sides)
	cd backend && $(PY) -m scripts.price_catalog

seed:               ## load synthetic data and the knowledge base into Atlas
	cd backend && $(PY) -m scripts.seed

indexes:            ## create regular, vector and text indexes; wait until queryable
	cd backend && $(PY) -m scripts.create_indexes

memory-status:      ## long-term facts with and without a Voyage vector, plus one semantic recall as an example
	cd backend && $(PY) -m scripts.memory_vectors status

memory-reembed:     ## give a Voyage vector to facts saved before semantic recall was on (seed_admin)
	cd backend && $(PY) -m scripts.memory_vectors reembed

memory-synthetic:   ## plan synthetic preferences for the demo customers; WRITE=1 saves them (seed_admin)
	cd backend && $(PY) -m scripts.memory_vectors synthetic $(if $(WRITE),--write,)

location-status:    ## customers and orders with the location field (ISO country, proposed shard key)
	cd backend && $(PY) -m scripts.location_field status

location-backfill:  ## $set location (customer's ISO country) on customers and orders where missing
	cd backend && $(PY) -m scripts.location_field backfill

location-undo:      ## $unset location on customers and orders
	cd backend && $(PY) -m scripts.location_field undo

stock-reset:        ## demo reset: delete what the audience bought live, stock back as seeded, ORD-199001 back at placed
	cd backend && $(PY) -m scripts.stock_reset

restock:            ## «Avise-me» on stage: a sold-out product arrives (make restock PRODUCT=PRD-0004 REGION=EU)
	cd backend && $(PY) -m scripts.restock $(or $(PRODUCT),PRD-0004) $(or $(REGION),EU) $(UNITS)

traces-synthetic:   ## fabricated agent traces (source=synthetic, ~1,500 over 14 days) so Atlas Charts has volume
	cd backend && $(PY) -m scripts.synthetic_traces

traces-synthetic-clear: ## delete only the fabricated agent traces
	cd backend && $(PY) -m scripts.synthetic_traces --clear

check:              ## check Atlas users, data, indexes and the LLM provider
	cd backend && $(PY) -m scripts.check_env

fusion-measure:     ## combined search by rank vs by score on the cluster (as retail_ro, read-only): top results and times
	cd backend && $(PY) -m scripts.measure_fusion

explain:            ## execution plan of the order tool's reads (as retail_ro, read-only): do they use an index?
	cd backend && $(PY) -m scripts.explain_queries

validation:         ## turn on the JSON Schema validator of orders (as seed_admin; stops if any order fails). WARN=1: log only
	cd backend && $(PY) -m scripts.apply_validation $(if $(WARN),--warn)

validation-check:   ## how many orders fail the schema (as retail_ro, read-only); exit 1 if any
	cd backend && $(PY) -m scripts.validation_check

validation-demo:    ## MongoDB refuses three bad orders (as checkout_app, aborted transaction: writes nothing)
	cd backend && $(PY) -m scripts.validation_demo

acid-demo:          ## all or nothing: a cart whose 2nd line runs out; the 1st line's unit comes back (writes nothing)
	cd backend && $(PY) -m scripts.acid_demo $(REGION)

test:               ## unit tests (no Atlas, no LLM)
	cd backend && $(PY) -m pytest -q

api:                ## run the API locally on http://localhost:8000
	cd backend && ../.venv/bin/uvicorn copilot.api:app --port 8000

order-status:       ## read-only (retail_ro): status history of ORD-199001 or ID=..., WATCH=60 re-reads every 5 s
	cd backend && $(PY) -m scripts.order_status $(ID) --watch $(or $(WATCH),0)

trigger-test:       ## run both Atlas Trigger Functions against a local MongoDB (needs LOCAL_ATLAS_URI)
	cd atlas && npm install --no-audit --no-fund && npm test

smoke:              ## the demo scenarios end to end against Atlas + LLM (writes only memory)
	cd backend && $(PY) -m scripts.smoke

scene:              ## Europe x Latin America: same question, two customers, two regions (writes only checkpoints)
	cd backend && $(PY) -m scripts.scene

replay-record:      ## run the smoke scenarios with OpenAI and save every LLM result in backend/data/replay.json
	cd backend && LLM_MODE=record $(PY) -m scripts.smoke

replay-check:       ## run the smoke scenarios WITHOUT OpenAI, from the recording (fallback test)
	cd backend && LLM_MODE=replay $(PY) -m scripts.smoke

failover-watch:     ## live failover scene: one read + one write per second, shows the primary and the election (WATCH=300)
	cd backend && $(PY) -m scripts.failover_watch --seconds $(or $(WATCH),300)

web:                ## the React screen on http://localhost:5173 (needs make api running in another terminal)
	cd frontend && npm install --no-audit --no-fund && npx vite

web-test:           ## type check and unit tests of the screen
	cd frontend && npm install --no-audit --no-fund && npx tsc --noEmit && npx vitest run

vps-check:          ## read-only look at the VPS (containers, ports, networks) before publishing
	deploy/vps.sh check

vps-secrets:        ## copy .env and the API secrets to the VPS (uid 1000, mode 400); values never printed
	deploy/vps.sh secrets

vps-deploy:         ## publish the committed HEAD on the VPS, images tagged with its short commit
	deploy/vps.sh release

vps-rollback:       ## start an earlier tag again on the VPS: make vps-rollback TAG=<short commit>
	deploy/vps.sh rollback $(TAG)

vps-rotate-codes:   ## new access codes (agent, customer) here and on the VPS; old links and QR stop working
	cd backend && $(PY) -m scripts.manage_secrets access-codes --rotate
	deploy/vps.sh secrets
	deploy/vps.sh restart-api

vps-status:         ## containers of the demo on the VPS, HTTPS certificate and /api/health
	deploy/vps.sh status

dashboard:          ## rebuild the Grafana dashboard JSON from infra/grafana/build_dashboard.py (DIF-02)
	cd backend && $(PY) ../infra/grafana/build_dashboard.py
