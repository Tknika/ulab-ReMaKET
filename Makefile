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
ANSIBLE  := deploy/ansible

# Intérprete del backend: el de backend/.venv si existe (creado con
# `make setup`); si no, python3. El CI lo sobrescribe con PYTHON=python.
# Rutas relativas a propósito: `wildcard` no soporta rutas con espacios, y los
# comandos que usan PYTHON se ejecutan siempre desde backend/.
VENV   := $(BACKEND)/.venv
PYTHON ?= $(if $(wildcard $(VENV)/bin/python),.venv/bin/python,python3)

PYTHON_VERSION := $(shell cat .python-version)

# Versión que se construye: el commit (12 caracteres, con -dirty si hay cambios
# sin commitear). Va a la imagen de la API y al bundle de la web, que avisa si
# no coinciden (ver «Aviso de nueva versión» en docs/APLICACION.md). Se puede
# fijar a mano: `make up REMAKET_VERSION=prueba`.
REMAKET_VERSION ?= $(shell git describe --always --dirty --abbrev=12 --exclude='*' 2>/dev/null || echo dev)
export REMAKET_VERSION

.DEFAULT_GOAL := help

.PHONY: help
help: ## Muestra esta ayuda
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

# ── Preparación ───────────────────────────────────────────────────────────────

.PHONY: setup
setup: ## Crea backend/.venv, instala dependencias y activa los hooks de pre-commit
	@if command -v uv >/dev/null 2>&1; then \
		uv venv --allow-existing --python $(PYTHON_VERSION) $(VENV) && \
		uv pip install --python $(VENV) -r $(BACKEND)/requirements-dev.txt -r $(ANSIBLE)/requirements-dev.txt; \
	else \
		python$(PYTHON_VERSION) -m venv $(VENV) && \
		$(VENV)/bin/pip install -r $(BACKEND)/requirements-dev.txt -r $(ANSIBLE)/requirements-dev.txt; \
	fi
	cd $(FRONTEND) && npm ci
	$(VENV)/bin/pre-commit install

# ── Lint y tipos ──────────────────────────────────────────────────────────────

.PHONY: lint lint-backend lint-frontend lint-ansible
lint: lint-backend lint-frontend lint-ansible ## Lint del backend (ruff), tipos del frontend (vue-tsc) y playbook (ansible-lint)

lint-backend:
	cd $(BACKEND) && $(PYTHON) -m ruff check app tests ../tests/integration

lint-frontend:
	cd $(FRONTEND) && npx vue-tsc --noEmit

# ansible-lint del backend/.venv (lo instala `make setup`) o, si no, el del PATH.
# Antes instala las colecciones de requirements.yml en deploy/ansible/collections
# (no se versiona): sin ellas no resuelve módulos como community.general.ufw.
ANSIBLE_BIN := $(if $(wildcard $(VENV)/bin/ansible-lint),../../$(VENV)/bin/,)
lint-ansible:
	cd $(ANSIBLE) && $(ANSIBLE_BIN)ansible-galaxy collection install -r requirements.yml -p collections
	cd $(ANSIBLE) && $(ANSIBLE_BIN)ansible-lint

# ── Tests ─────────────────────────────────────────────────────────────────────

.PHONY: test test-backend test-frontend
test: test-backend test-frontend ## Tests unitarios (pytest + vitest)

test-backend: ## Tests del backend contra PostgreSQL (usa Docker si no hay TEST_DATABASE_URL)
	PYTHON=$(PYTHON) scripts/test-backend.sh

test-frontend:
	cd $(FRONTEND) && npx vitest run

.PHONY: test-integration
test-integration: ## Tests de integración contra el stack levantado (requiere `make up`)
	cd $(BACKEND) && $(PYTHON) -m pytest -p no:asyncio -c ../tests/integration/pytest.ini ../tests/integration

.PHONY: chr test-chr
chr: ## Arranca de fábrica los MikroTik virtuales (gateway y equipo de la maqueta) para test-chr
	scripts/chr-dev.sh reset
	scripts/chr-dev.sh start
	scripts/chr-dev.sh lan
	scripts/chr-dev.sh plc

test-chr: ## De punta a punta con los MikroTik virtuales (requiere `make chr` y el stack, ver tests/integration/test_chr.py)
	cd $(BACKEND) && $(PYTHON) -m pytest -p no:asyncio -c ../tests/integration/pytest.ini ../tests/integration -m chr

.PHONY: test-migrations
test-migrations: ## Migraciones contra PostgreSQL real (usa Docker si no hay MIGRATIONS_DATABASE_URL)
	PYTHON=$(PYTHON) scripts/check-migrations.sh

# ── Contrato backend ↔ frontend ───────────────────────────────────────────────

.PHONY: contract check-contract
contract: ## Regenera los tipos TypeScript de la API (frontend/src/types/api.generated.ts)
	PYTHON=$(PYTHON) scripts/generate-api-types.sh

check-contract: ## Falla si los tipos del frontend no coinciden con la API actual
	PYTHON=$(PYTHON) scripts/generate-api-types.sh --check

# ── Build ─────────────────────────────────────────────────────────────────────

.PHONY: build-frontend
build-frontend: ## Build de producción del frontend (vite)
	cd $(FRONTEND) && npx vite build

# ── Entorno completo con Docker Compose ───────────────────────────────────────
#
# Stack de desarrollo: docker-compose.yml + compose.dev.yml (Mailpit y datos
# demo). Usa su propio nombre de proyecto, así que en un servidor nunca toca
# los contenedores ni los volúmenes de producción.

COMPOSE_PROJECT ?= remaket-dev
COMPOSE_DEV     := docker compose -p $(COMPOSE_PROJECT) -f docker-compose.yml -f compose.dev.yml
FOLLOW          ?= -f

.PHONY: env up down ps logs reset smoke
env: ## Crea .env con secretos aleatorios (no sobrescribe uno existente)
	scripts/init-env.sh

up: ## Levanta el stack de desarrollo (app + Mailpit + datos demo) y espera a que esté sano
	$(COMPOSE_DEV) up -d --build --wait
	@echo
	@echo "  Aplicación: http://localhost:$${WEB_BIND_PORT:-3003}  (admin@remaket.local / ChangeMe123!)"
	@echo "  Correos:    http://localhost:$${MAILPIT_UI_PORT:-8025}  (Mailpit)"

down: ## Para el stack de desarrollo (conserva los datos)
	$(COMPOSE_DEV) down

ps: ## Estado de los servicios del stack de desarrollo
	$(COMPOSE_DEV) ps -a

logs: ## Logs del stack de desarrollo (FOLLOW= para no seguirlos)
	$(COMPOSE_DEV) logs $(FOLLOW)

reset: ## Para el stack de desarrollo y BORRA sus datos (pide confirmación)
	@read -r -p "Se borrarán la base de datos y los ficheros del proyecto '$(COMPOSE_PROJECT)'. ¿Continuar? [s/N] " r; \
		[[ "$$r" =~ ^[sS]$$ ]] || { echo "Cancelado."; exit 1; }
	$(COMPOSE_DEV) down -v

smoke: ## Prueba de humo contra el stack levantado (web, api, postgres, garage, correo)
	scripts/smoke-test.sh

# ── Todo junto ────────────────────────────────────────────────────────────────

.PHONY: ci
ci: lint test build-frontend check-contract test-migrations ## Ejecuta en local todo lo que comprueba el CI (salvo el stack)
