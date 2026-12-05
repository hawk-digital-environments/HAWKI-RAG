# ==============================================================================
# HAWKI RAG development and operations commands
# ==============================================================================
#
# Start with `make help` to see the public commands grouped by responsibility.
# Variables can be overridden per invocation, for example:
#
#   make up
#   make up USE_OLLAMA_GPU=0
#
# Internal implementation targets start with an underscore and are intentionally
# omitted from the help output.

SHELL := /bin/bash
.DEFAULT_GOAL := help

# ==============================================================================
# Docker Compose configuration
# ==============================================================================

# Compose executable, environment, and file layers.
COMPOSE_BIN ?= docker compose
COMPOSE_PARALLEL_LIMIT ?= 1
ENV_FILE ?= $(if $(wildcard .env),.env,.env.example)
BUILD_STACK ?= 1
HOST_OS := $(shell uname -s)
BASE_COMPOSE_FILE ?= docker-compose.yml
LOCAL_COMPOSE := docker/compose/local.yml
COMPOSE_FILE_SEP ?= :
PYTHON_UV_CACHE ?= /tmp/rawki-uv-cache
PYTHON_RERANKER_ENV ?= .venv-reranker
PYTHON_DATA_PLANE_PACKAGES := \
	--package hawki-workflow-worker \
	--package hawki-scraper-worker \
	--package hawki-converter-worker \
	--package hawki-indexer-worker \
	--package hawki-rag-retrieval \
	--package hawki-workflow-control

# NVIDIA acceleration policy: auto (default), 1 (force GPU), or 0 (force CPU).
USE_OLLAMA_GPU ?= auto
# Use external model endpoints without starting the local Ollama service.
WITH_OLLAMA ?= 1
CORE_PROFILES_BASE ?=

ifeq ($(USE_OLLAMA_GPU),auto)
	ifeq ($(HOST_OS),Linux)
		override USE_OLLAMA_GPU := $(shell if command -v nvidia-smi >/dev/null 2>&1; then echo 1; else echo 0; fi)
	else
		override USE_OLLAMA_GPU := 0
	endif
endif

OLLAMA_SERVICE := ollama
FILE_CONVERTER_CONTAINER ?= hawki-toolkit-file-converter-file-converter-1

# Sibling file-converter checkout.
FILE_CONVERTER_DIR ?= ../hawki-toolkit-file-converter
FILE_CONVERTER_PROJECT ?= hawki-toolkit-file-converter

# Derived Compose suffixes and profiles.
ifeq ($(WITH_OLLAMA),1)
	CORE_OLLAMA_SERVICE := $(OLLAMA_SERVICE)
else ifneq ($(WITH_OLLAMA),0)
$(error WITH_OLLAMA must be 0 or 1)
endif

ifeq ($(USE_OLLAMA_GPU),1)
	PYTHON_TORCH_EXTRA := gpu
	GPU_MESSAGE := GPU acceleration enabled for the selected services.
else
	PYTHON_TORCH_EXTRA := cpu
	GPU_MESSAGE := CPU mode; NVIDIA Python packages are excluded.
endif

COMPOSE_FILE_LIST ?= $(BASE_COMPOSE_FILE)
empty :=
space := $(empty) $(empty)
comma := ,
STACK_COMPOSE_FILES = $(COMPOSE_FILE_LIST)
ifeq ($(USE_OLLAMA_GPU),1)
STACK_COMPOSE_FILES = $(COMPOSE_FILE_LIST)$(if $(filter docker-compose-gpu-override.yml,$(subst $(COMPOSE_FILE_SEP),$(space),$(COMPOSE_FILE_LIST))),,$(COMPOSE_FILE_SEP)docker-compose-gpu-override.yml)
endif
COMPOSE_PROFILES ?= $(CORE_PROFILES_BASE)

# Host compatibility. Clearing an inherited amd64 platform avoids incorrect
# image selection on Apple Silicon.
COMPOSE_ENV_PREFIX :=
ifeq ($(HOST_OS),Darwin)
	COMPOSE_ENV_PREFIX += DOCKER_DEFAULT_PLATFORM=
endif

# Canonical wrapper used by every Compose-backed command.
COMPOSE_SETTINGS = $(COMPOSE_ENV_PREFIX) \
	COMPOSE_PARALLEL_LIMIT=$(COMPOSE_PARALLEL_LIMIT) \
	COMPOSE_FILE="$(STACK_COMPOSE_FILES)$(if $(filter disposable,$(AUTHENTICATION)),$(COMPOSE_FILE_SEP)$(LOCAL_COMPOSE))$(1)" \
	$(if $(strip $(COMPOSE_PROFILES)),COMPOSE_PROFILES="$(subst $(space),$(comma),$(strip $(COMPOSE_PROFILES)))")
COMPOSE_ENTRY = $(COMPOSE_BIN) $(if $(CORE_OLLAMA_SERVICE),--profile ollama) --env-file "$(ENV_FILE)"
COMPOSE_CMD = $(call COMPOSE_SETTINGS,$(1)) $(COMPOSE_ENTRY)
AUTH_MODE = $(COMPOSE_CMD) config --format json | python3 scripts/deployment/check_storage.py authentication

# Resolve the local issuer overlay only for a configured disposable deployment.
SELECT_RUNTIME = mode=$$( $(AUTH_MODE) ) && files="$(STACK_COMPOSE_FILES)" && \
	if [ "$$mode" = disposable ] && [ -f "$$HOME/.local/share/rawki/backend.env" ]; then \
		files="$$files$(COMPOSE_FILE_SEP)$(LOCAL_COMPOSE)"; \
	fi
RUNTIME_COMPOSE = $(COMPOSE_SETTINGS) COMPOSE_FILE="$$files" $(COMPOSE_ENTRY)

# ==============================================================================
# Target registry and command discovery
# ==============================================================================

.PHONY: help
.PHONY: clean python-lock python-deps _sync-rag-test-env test-backend test-rag test-rerank-benchmarks
.PHONY: network pull build-backend
.PHONY: migrate
.PHONY: up
.PHONY: health
.PHONY: pull-models logs
.PHONY: down down-rag restart
.PHONY: neo4j-fresh
.PHONY: up-file-converter-tool down-file-converter-tool
.PHONY: up-tools down-tools

##@ General
help: ## Show the available commands grouped by module.
	@awk 'BEGIN { FS = ":.*## "; printf "HAWKI RAG commands\n" } /^##@/ { printf "\n%s\n", substr($$0, 5) } /^[a-zA-Z0-9_-]+:.*## / { printf "  %-20s %s\n", $$1, $$2 }' $(MAKEFILE_LIST)

# ==============================================================================
# Workspace and Python dependencies
# ==============================================================================

##@ Workspace

clean: ## Remove generated Python caches, logs, coverage, and build artifacts.
	@find . -type d -name "__pycache__" -exec rm -rf {} +
	@find . -type f -name "*.py[cod]" -delete
	@find . -type f -name "*.pyc" -delete
	@find . -type f -name "*.pyo" -delete
	@find . -type f -name "*.log" -delete
	@rm -rf .pytest_cache .ruff_cache .mypy_cache .coverage* .tox .venv python_rag/.venv python_rag/.venv-reranker dist build

python-lock: ## Resolve the Python 3.13 workspace and verify CPU and CUDA variants.
	@command -v uv >/dev/null 2>&1 || { echo "uv is required to resolve the Python workspace"; exit 1; }
	@cd python_rag && UV_CACHE_DIR="$(PYTHON_UV_CACHE)" uv lock
	@cd python_rag && UV_CACHE_DIR="$(PYTHON_UV_CACHE)" uv lock --check
	@cd python_rag && UV_CACHE_DIR="$(PYTHON_UV_CACHE)" uv export --quiet --frozen --package hawki-reranker --extra cpu --no-dev --output-file /tmp/hawki-reranker.cpu.txt
	@cd python_rag && UV_CACHE_DIR="$(PYTHON_UV_CACHE)" uv export --quiet --frozen --package hawki-reranker --extra gpu --no-dev --output-file /tmp/hawki-reranker.gpu.txt
	@cd python_rag && UV_CACHE_DIR="$(PYTHON_UV_CACHE)" uv export --quiet --frozen --package hawki-indexer-worker --extra cpu --no-dev --output-file /tmp/hawki-indexer.cpu.txt
	@cd python_rag && UV_CACHE_DIR="$(PYTHON_UV_CACHE)" uv export --quiet --frozen --package hawki-indexer-worker --extra gpu --no-dev --output-file /tmp/hawki-indexer.gpu.txt
	@! grep -Eq '^(cuda-|nvidia-)' /tmp/hawki-reranker.cpu.txt /tmp/hawki-indexer.cpu.txt || \
		{ echo "CPU dependency resolution unexpectedly contains CUDA packages"; exit 1; }
	@grep -q 'torch==2.13.0' /tmp/hawki-reranker.cpu.txt /tmp/hawki-reranker.gpu.txt /tmp/hawki-indexer.cpu.txt /tmp/hawki-indexer.gpu.txt
	@grep -q 'numpy==2.5.1' /tmp/hawki-indexer.cpu.txt /tmp/hawki-indexer.gpu.txt
	@grep -q 'av==13.1.0' /tmp/hawki-indexer.cpu.txt /tmp/hawki-indexer.gpu.txt

_sync-rag-test-env:
	@command -v uv >/dev/null 2>&1 || { echo "uv is required to sync the Python workspace"; exit 1; }
	@cd python_rag && UV_CACHE_DIR="$(PYTHON_UV_CACHE)" uv sync --frozen --group test --extra "$(PYTHON_TORCH_EXTRA)" $(PYTHON_DATA_PLANE_PACKAGES)

python-deps: _sync-rag-test-env ## Sync the data plane and isolated reranker uv environments.
	@cd python_rag && UV_CACHE_DIR="$(PYTHON_UV_CACHE)" uv sync --frozen --only-group lint --inexact
	@cd python_rag && UV_CACHE_DIR="$(PYTHON_UV_CACHE)" UV_PROJECT_ENVIRONMENT="$(PYTHON_RERANKER_ENV)" uv sync --frozen --group test --package hawki-reranker --extra "$(PYTHON_TORCH_EXTRA)"

# ==============================================================================
# Docker foundation and application images
# ==============================================================================

##@ Docker foundation

network: ## Create the external network used by local workers and helper services.
	@docker network inspect hawki-network >/dev/null 2>&1 || docker network create hawki-network

pull: ## Pull third-party runtime images used directly by the core stack.
	@$(COMPOSE_CMD) pull postgres temporal qdrant neo4j $(CORE_OLLAMA_SERVICE)

build-backend: ## Build the FastAPI backend image.
	@$(COMPOSE_CMD) build rag_backend

# ==============================================================================
# Database lifecycle
# ==============================================================================

##@ Database

migrate: ## Explicit Python schema migration using an operator-provided migration DSN.
	@cd python_backend && uv run --frozen alembic upgrade head

# ==============================================================================
# Local stack startup
# ==============================================================================

##@ Stack startup

up: ## Build and start RAWKI. USE_OLLAMA_GPU=auto|0|1 selects automatic, CPU, or NVIDIA mode.
	@mode=$$( $(AUTH_MODE) ) && $(MAKE) --no-print-directory _start AUTHENTICATION="$$mode"

.PHONY: _start
_start:
ifeq ($(AUTHENTICATION),disposable)
	@uv run --frozen --project python_backend python scripts/setup/provision_local_api.py --check-host
endif
	@$(COMPOSE_SETTINGS) bash scripts/deployment/check_storage.sh "$(AUTHENTICATION)" $(COMPOSE_ENTRY)
	@$(MAKE) --no-print-directory network
	@echo "$(GPU_MESSAGE) RAWKI using $(ENV_FILE)."
ifeq ($(AUTHENTICATION),disposable)
	@$(COMPOSE_SETTINGS) BASE_COMPOSE_FILE="$(BASE_COMPOSE_FILE)" ENV_FILE="$(ENV_FILE)" uv run --frozen --project python_backend python scripts/setup/provision_local_api.py
endif
	@$(COMPOSE_CMD) config --format json | python3 scripts/deployment/check_storage.py $(if $(filter 1,$(BUILD_STACK)),build,reuse)
	@if [ "$(BUILD_STACK)" = "1" ]; then \
		echo "Building RAWKI images..."; \
		$(COMPOSE_CMD) build; \
	fi
	@$(COMPOSE_CMD) up -d --wait postgres
ifeq ($(AUTHENTICATION),disposable)
	@$(call COMPOSE_CMD,$(COMPOSE_FILE_SEP)docker/compose/maintenance.yml) run --rm --no-deps -T --entrypoint python \
		-e RAWKI_LOCAL_DATABASE_BOOTSTRAP=true -v "$(CURDIR):/workspace:ro" \
		rag_backend /workspace/scripts/setup/bootstrap_local_database.py --fresh-only
endif
	@$(COMPOSE_SETTINGS) bash scripts/deployment/check_storage.sh verify $(COMPOSE_ENTRY)
ifeq ($(WITH_OLLAMA),1)
	@$(COMPOSE_CMD) up -d --wait $(OLLAMA_SERVICE)
	@$(MAKE) --no-print-directory pull-models
endif
ifeq ($(AUTHENTICATION),disposable)
	@if docker container inspect "$(FILE_CONVERTER_CONTAINER)" >/dev/null 2>&1; then \
		docker network connect hawki-network "$(FILE_CONVERTER_CONTAINER)" >/dev/null 2>&1 || true; \
	fi
endif
	@$(COMPOSE_CMD) up -d --wait $(RECREATE)
	@# Compose can reuse a container whose old image ID has lost its tag.
	@running=$$( $(COMPOSE_CMD) ps --status running --format '{{.Service}} {{.Image}}' ) && \
		stale=$$(printf '%s\n' "$$running" | awk ' \
			$$1 ~ /^(rag_backend|rawki_local_auth|rag_reranker|workflow_worker|scraper_worker|converter_worker|indexer_worker)$$/ && \
			$$2 ~ /^(sha256:)?[0-9a-f]+$$/ {print $$1}') && \
		if [ -n "$$stale" ]; then \
			$(COMPOSE_CMD) up -d --wait --no-deps --no-build --force-recreate $$stale; \
		fi

# ==============================================================================
# Health and service diagnostics
# ==============================================================================

##@ Diagnostics

health: ## Report the health of the selected Compose services.
	@$(SELECT_RUNTIME) && \
		services=$$( $(RUNTIME_COMPOSE) config --services ) && \
		running=$$( $(RUNTIME_COMPOSE) ps --status running --format '{{.Service}} {{.Health}}' ) && \
		failed=0 && \
		for service in $$services; do \
			health_pattern='(healthy)?'; \
			if [ "$$service" = rag_backend ]; then health_pattern=healthy; fi; \
			if printf '%s\n' "$$running" | grep -Eq "^$$service $$health_pattern$$"; then \
				printf '%-22s OK\n' "$$service"; \
			else \
				printf '%-22s FAIL (missing or unhealthy)\n' "$$service"; failed=1; \
			fi; \
		done && \
		test "$$failed" -eq 0

# ==============================================================================
# Python tests
# ==============================================================================

##@ Tests

test-backend: ## Run the Python API tests.
	@cd python_backend && uv run --frozen --group test python -m pytest

test-rag: _sync-rag-test-env ## Run deterministic Python worker/package tests.
	@cd python_rag && UV_CACHE_DIR="$(PYTHON_UV_CACHE)" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 uv run --frozen --no-sync python -m pytest -c pytest.ini -m "not integration"

test-rerank-benchmarks: ## Run the synthetic reranking benchmark and evaluation tests.
	@cd python_rag && UV_CACHE_DIR="$(PYTHON_UV_CACHE)" uv sync --frozen --group test --package hawki-rag-retrieval --inexact
	@cd python_rag && UV_CACHE_DIR="$(PYTHON_UV_CACHE)" uv sync --frozen --only-group evaluation --inexact
	@cd python_rag && UV_CACHE_DIR="$(PYTHON_UV_CACHE)" PYTHONPATH=benchmarks/rerank PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 LITELLM_LOCAL_MODEL_COST_MAP=True uv run --frozen --no-sync python -m pytest benchmarks/rerank


# ==============================================================================
# Ollama model management
# ==============================================================================

##@ Models

pull-models: ## Pull all local embedding, chat, and vision models into Ollama.
	@if [ "$(WITH_OLLAMA)" = "0" ]; then \
		echo "Local Ollama is disabled. Start it with make up WITH_OLLAMA=1."; exit 1; \
	fi
	@for model in bge-m3 llama3.1:8b llama3.2:1b qwen2.5vl:7b; do \
		$(COMPOSE_CMD) exec -T ollama ollama pull "$$model" || exit $$?; \
	done

# ==============================================================================
# Runtime logs
# ==============================================================================

##@ Logs

logs: ## Follow logs for the complete core stack.
	@$(SELECT_RUNTIME) && $(RUNTIME_COMPOSE) logs -f

# ==============================================================================
# Stack shutdown and restart
# ==============================================================================

##@ Stack lifecycle

down: ## Stop and remove the active HAWKI RAG Compose stack.
	@$(SELECT_RUNTIME) && \
		$(RUNTIME_COMPOSE) down

down-rag: down ## Backward-compatible alias for stopping the RAG stack.

restart: ## Recreate all core services and Temporal workers.
	@echo "$(GPU_MESSAGE)"
	@$(MAKE) --no-print-directory up BUILD_STACK=0 RECREATE=--force-recreate

# ==============================================================================
# External file-converter tool
# ==============================================================================

##@ External tools

up-file-converter-tool: network ## Start the sibling file-converter container (health on port 8004).
	@set -e; \
	if [ ! -d "$(FILE_CONVERTER_DIR)" ]; then \
		echo "Missing sibling checkout: $(FILE_CONVERTER_DIR) (override with FILE_CONVERTER_DIR)."; \
		exit 1; \
	fi; \
	if ! docker volume inspect rawki_shared_storage >/dev/null 2>&1; then \
		echo "Creating the external rawki_shared_storage volume..."; \
		docker volume create rawki_shared_storage; \
	fi; \
	echo "Starting the file converter from $(FILE_CONVERTER_DIR)..."; \
	converter_token=$$(grep -m1 '^EXTERNAL_CONVERTER_TOKEN=' "$(ENV_FILE)" 2>/dev/null | cut -d= -f2-); \
	if [ -z "$$converter_token" ]; then \
		converter_token=$$(grep -m1 '^FILE_CONVERTER_TOKEN=' "$(ENV_FILE)" 2>/dev/null | cut -d= -f2-); \
	fi; \
	if [ -n "$$converter_token" ]; then \
		export F_API_KEY="$$converter_token"; \
	fi; \
	cd "$(FILE_CONVERTER_DIR)" && \
		$(COMPOSE_BIN) -p "$(FILE_CONVERTER_PROJECT)" -f docker-compose.yml -f docker-compose.local.yml up -d --build; \
	echo "Converter health: http://localhost:8004/health"

down-file-converter-tool: ## Stop the sibling file-converter container.
	@cd "$(FILE_CONVERTER_DIR)" && \
		$(COMPOSE_BIN) -p "$(FILE_CONVERTER_PROJECT)" -f docker-compose.yml -f docker-compose.local.yml down

up-tools: up-file-converter-tool ## Start the local converter.
down-tools: down-file-converter-tool ## Stop the local converter.

# ==============================================================================
# Destructive data maintenance
# ==============================================================================

##@ Maintenance

neo4j-fresh: ## DESTRUCTIVE: recreate Neo4j with an empty persisted store.
	@echo "Stopping Neo4j service..."
	@$(COMPOSE_CMD) stop neo4j >/dev/null 2>&1 || true
	@$(COMPOSE_CMD) rm -f neo4j >/dev/null 2>&1 || true
	@echo "Removing persisted Neo4j data (databases, transactions)..."
	@$(COMPOSE_CMD) run --rm --entrypoint bash neo4j -lc 'rm -rf /data/databases/* /data/transactions/*' >/dev/null
	@echo "Starting Neo4j service..."
	@$(COMPOSE_CMD) up -d neo4j >/dev/null
	@echo "Neo4j store reset complete."
