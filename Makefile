SHELL := /bin/bash
.SHELLFLAGS := -euo pipefail -c
.PHONY: help check check-documents test-backend test-postgres test-frontend test-e2e evals audit licenses image smoke test-deploy test-installer test-offline test-external dev api-types stack fmt lock

USER_ARGS := --user $(shell id -u):$(shell id -g) -e HOME=/tmp
MOUNT_RO := -v $(CURDIR):/work:ro --tmpfs /tmp:exec,mode=1777
IMAGE ?= personal-assistant:local
# publish.yml says main.
BUILT_FROM ?= dev
# Offline, read-only source. Builds the test image only when it changed.
TEST_RUN = docker run --rm --init --network none $(USER_ARGS) $(MOUNT_RO) $$(scripts/test-image.sh)

help: ## List the targets
	@grep -hE '^[a-z0-9-]+:.*## ' $(MAKEFILE_LIST) | sed -E 's/:.*## /\t/' | expand -t 16

check: ## Everything fast: pins, lockfiles, secrets, lint, types, tests, build
	$(TEST_RUN) scripts/check.sh

check-documents: ## The parts of `make check` that look at documents
	$(TEST_RUN) scripts/check.sh documents

test-backend: ## Backend tests, for example T=tests/test_health.py
	$(TEST_RUN) bash -c 'cd backend && pytest $(T)'

test-postgres: ## The backend tests with PostgreSQL instead of SQLite, for example T=tests/test_chats.py
	scripts/test-postgres.sh $(T)

test-frontend: ## Front-end tests, for example T=src/App
	$(TEST_RUN) bash -c 'cd frontend && vitest run --configLoader native $(T)'

test-e2e: ## Browser tests, for example T=smoke
	docker run --rm --init --ipc=host --network none $(USER_ARGS) $(MOUNT_RO) $$(scripts/test-image.sh) \
	  bash -c 'cd frontend && vite build --configLoader native && playwright test $(T)'

evals: ## Fixed prompts against real models. M="model model", SAVE=1 for a new baseline
	docker run --rm --init --network host $(USER_ARGS) -v $(CURDIR):/work$(if $(SAVE),,:ro) --tmpfs /tmp:exec,mode=1777 \
	  -e PYTHONPATH=src -e PYTHONDONTWRITEBYTECODE=1 $$(scripts/test-image.sh) \
	  bash -c 'cd backend && python -m evals.run $(if $(SAVE),--save) $(M)'

audit: ## Known vulnerabilities in locked dependencies (needs the network)
	docker run --rm --init $(USER_ARGS) $(MOUNT_RO) $$(scripts/test-image.sh) scripts/audit.sh

licenses: ## Only the license check from `make check`
	$(TEST_RUN) python scripts/licenses.py check

image: ## Build the production image. GPU=1 adds what an NVIDIA GPU needs. Never publish that one
	version=$$(BUILT_FROM=$(BUILT_FROM) scripts/version.sh) && docker build \
	  --build-arg COMMIT=$$(git rev-parse HEAD) --build-arg VERSION="$$version" -t $(IMAGE) .
	$(if $(GPU),docker build --build-arg APP=$(IMAGE) -t $(IMAGE) - <docker/gpu.Dockerfile)

smoke: ## Start the production image with no network and check it
	scripts/smoke.sh $(IMAGE)

test-deploy: ## Try deploying, and going back from broken versions, with the production image
	scripts/test-deploy.sh $(IMAGE)

test-installer: ## Try the installer, an update and a broken update with the production image
	scripts/test-installer.sh $(IMAGE)

test-offline: ## Use the production image without internet, with real models. M=model
	scripts/test-offline.sh $(IMAGE) $(M)

test-external: ## A published image with PostgreSQL, from start to end, with a real model. IMAGE=image M=model
	scripts/test-external.sh $(IMAGE) $(M)

dev: ## Throwaway run: http://localhost:5173, without a password
	docker run --rm --init -it --network host $(USER_ARGS) $(MOUNT_RO) $$(scripts/test-image.sh) \
	  bash -c 'scripts/dev-server.sh 8720 --reload --reload-dir backend/src & cd frontend && exec vite --configLoader native'

api-types: ## Update the front end's types after changing the API
	docker run --rm --init --network none $(USER_ARGS) -v $(CURDIR):/work $$(scripts/test-image.sh) python scripts/api_types.py write

stack: ## Update the versions in docs/STACK.md. `make lock` does it too
	docker run --rm --init --network none $(USER_ARGS) -v $(CURDIR):/work $$(scripts/test-image.sh) python scripts/stack.py write

fmt: ## Format and fix lint
	docker run --rm --init --network none $(USER_ARGS) -v $(CURDIR):/work $$(scripts/test-image.sh) \
	  bash -c 'cd backend; ruff format . ../scripts; ruff check --fix . ../scripts; cd ../frontend && biome check --write .'

lock: ## Update both lockfiles after editing exact versions
	docker build -q --target tools -t personal-assistant-tools -f docker/test.Dockerfile .
	docker run --rm --init $(USER_ARGS) -v $(CURDIR):/work personal-assistant-tools \
	  bash -c 'cd backend && uv lock && cd ../frontend && pnpm install --lockfile-only --store-dir /tmp/store \
	  && cd .. && uv run --no-project python scripts/stack.py write'
