# CIVILCONSTRUCT 3D ENTERPRISE - developer commands
# `make help` lists targets.

PY ?= python3
CORE := packages/engineering-core
API := packages/api
WEB := packages/web

.PHONY: help install test bench api web build smoke print-check clean

help:
	@echo "make install   install python + node deps"
	@echo "make test      run engineering-core unit & benchmark regression tests"
	@echo "make bench     run the closed-form solver benchmarks"
	@echo "make api       start the FastAPI service on :8000"
	@echo "make web       start the Vite dev server on :5173"
	@echo "make build     build the production web bundle (served by the API on :8000)"
	@echo "make smoke     headless UI integration test (requires API on :8000)"
	@echo "make print-check  verify print centre documents (requires API on :8000)"
	@echo "make clean     remove caches and build output"

install:
	$(PY) -m pip install -r $(API)/requirements.txt
	cd $(WEB) && npm install

test:
	cd $(CORE) && $(PY) -m pytest -q

bench:
	cd $(CORE) && $(PY) -m cengine.structural.benchmark

api:
	cd $(API) && $(PY) run.py

web:
	cd $(WEB) && npm run dev

build:
	cd $(WEB) && npm run build

smoke:
	cd $(WEB) && npm run smoke

print-check:
	cd $(WEB) && npm run test:print

clean:
	find . -type d -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true
	rm -rf $(CORE)/.pytest_cache $(WEB)/dist $(WEB)/node_modules/.vite
