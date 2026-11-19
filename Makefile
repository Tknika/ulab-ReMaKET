# Comandos de desarrollo y calidad de Remaket.
#
# Son los mismos que ejecuta el CI (.github/workflows/ci.yml): si `make ci`
# pasa en local, el pipeline debería pasar también.
#
# En Windows, usar WSL o Git Bash con make, o ejecutar a mano los comandos de
# cada objetivo.

SHELL := /bin/bash

BACKEND  := backend
FRONTEND := frontend

# Intérprete del backend: el de backend/.venv si existe (creado con
# `make setup`); si no, python3. El CI lo sobrescribe con PYTHON=python.
# Rutas relativas a propósito: `wildcard` no soporta rutas con espacios, y los
# comandos que usan PYTHON se ejecutan siempre desde backend/.
VENV   := $(BACKEND)/.venv
PYTHON ?= $(if $(wildcard $(VENV)/bin/python),.venv/bin/python,python3)

PYTHON_VERSION := $(shell cat .python-version)

.DEFAULT_GOAL := help

.PHONY: help
help: ## Muestra esta ayuda
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

# ── Preparación ───────────────────────────────────────────────────────────────

.PHONY: setup
setup: ## Crea backend/.venv (Python de .python-version) e instala dependencias
	@if command -v uv >/dev/null 2>&1; then \
		uv venv --allow-existing --python $(PYTHON_VERSION) $(VENV) && \
		uv pip install --python $(VENV) -r $(BACKEND)/requirements-dev.txt; \
	else \
		python$(PYTHON_VERSION) -m venv $(VENV) && \
		$(VENV)/bin/pip install -r $(BACKEND)/requirements-dev.txt; \
	fi
	cd $(FRONTEND) && npm ci

# ── Lint y tipos ──────────────────────────────────────────────────────────────

.PHONY: lint lint-backend lint-frontend
lint: lint-backend lint-frontend ## Lint del backend (ruff) y tipos del frontend (vue-tsc)

lint-backend:
	cd $(BACKEND) && $(PYTHON) -m ruff check app tests

lint-frontend:
	cd $(FRONTEND) && npx vue-tsc --noEmit

# ── Tests ─────────────────────────────────────────────────────────────────────

.PHONY: test test-backend test-frontend
test: test-backend test-frontend ## Tests unitarios (pytest + vitest)

test-backend:
	cd $(BACKEND) && $(PYTHON) -m pytest

test-frontend:
	cd $(FRONTEND) && npx vitest run

.PHONY: test-migrations
test-migrations: ## Migraciones contra PostgreSQL real (usa Docker si no hay MIGRATIONS_DATABASE_URL)
	PYTHON=$(PYTHON) scripts/check-migrations.sh

# ── Build ─────────────────────────────────────────────────────────────────────

.PHONY: build-frontend
build-frontend: ## Build de producción del frontend (vite)
	cd $(FRONTEND) && npx vite build

# ── Todo junto ────────────────────────────────────────────────────────────────

.PHONY: ci
ci: lint test build-frontend test-migrations ## Ejecuta en local todo lo que comprueba el CI
