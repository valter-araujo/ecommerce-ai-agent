# Shortcuts. Every target runs from backend/ inside the virtualenv .venv.
PY := ../.venv/bin/python

.PHONY: install data seed indexes check test api smoke

install:            ## create .venv and install pinned dependencies
	python3.12 -m venv .venv && .venv/bin/pip install -r backend/requirements-dev.txt -c backend/requirements.lock

data:               ## regenerate the synthetic JSON files (deterministic)
	cd backend && $(PY) -m scripts.generate_data

seed:               ## load synthetic data and the knowledge base into Atlas
	cd backend && $(PY) -m scripts.seed

indexes:            ## create regular, vector and text indexes; wait until queryable
	cd backend && $(PY) -m scripts.create_indexes

check:              ## check Atlas users, data, indexes and the LLM provider
	cd backend && $(PY) -m scripts.check_env

test:               ## unit tests (no Atlas, no LLM)
	cd backend && $(PY) -m pytest -q

api:                ## run the API locally on http://localhost:8000
	cd backend && ../.venv/bin/uvicorn copilot.api:app --port 8000

smoke:              ## the demo scenarios end to end against Atlas + LLM (writes only memory)
	cd backend && $(PY) -m scripts.smoke
