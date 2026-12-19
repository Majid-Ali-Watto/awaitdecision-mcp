# AwaitDecision MCP: run `make` or `make help` to list the targets.

PORT ?= 8077
HOST ?= 127.0.0.1
DB   ?= data/questions.db
BACKUP_DIR ?= data/backups

.DEFAULT_GOAL := help
.PHONY: help install run dev test lint format check backup restore open deb deb-local logs status clean

help: ## List the targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  \033[36m%-9s\033[0m %s\n", $$1, $$2}'

install: ## Install dependencies into .venv
	uv sync

run: ## Start the app (PORT=8077 by default)
	uv run awaitdecision-mcp --host $(HOST) --port $(PORT)

dev: ## Start the app and reload on code changes
	uv run awaitdecision-mcp --host $(HOST) --port $(PORT) --reload

test: ## Run the tests
	uv run pytest -q

lint: ## Check code style
	uv run ruff check src tests
	uv run ruff format --check src tests

format: ## Fix code style
	uv run ruff check --fix src tests
	uv run ruff format src tests

check: lint test ## Lint and test

backup: ## Copy the database to data/backups/ with a timestamp (the app also keeps 10 automatic copies)
	@uv run python -m awaitdecision_mcp.services.backup $(DB) $(BACKUP_DIR)

restore: ## Restore a backup: make restore FILE=data/backups/questions-....db (stop the app first)
	@test -n "$(FILE)" || { echo "Usage: make restore FILE=$(BACKUP_DIR)/questions-YYYYMMDD-HHMMSS.db"; exit 1; }
	@test -f "$(FILE)" || { echo "No file $(FILE)"; exit 1; }
	@if [ -f $(DB) ]; then cp $(DB) $(DB).before-restore && echo "Current database kept as $(DB).before-restore"; fi
	rm -f $(DB)-wal $(DB)-shm
	cp "$(FILE)" $(DB)

open: ## Open the UI in the browser
	xdg-open http://$(HOST):$(PORT) >/dev/null 2>&1 || open http://$(HOST):$(PORT)

DEB_IMAGE ?= python:3.12.12-slim-bookworm

deb: ## Build dist/awaitdecision-mcp_<version>_amd64.deb in a Debian 12 container (runs on Debian 12+, Ubuntu 24.04+)
	mkdir -p dist
	docker run --rm -e OWNER=$$(id -u):$$(id -g) -v "$$PWD":/src:ro -v "$$PWD/dist":/out $(DEB_IMAGE) sh -c '\
		apt-get update -qq && apt-get install -y -qq --no-install-recommends binutils >/dev/null \
		&& pip install --quiet --root-user-action=ignore --disable-pip-version-check uv \
		&& mkdir /tmp/app && tar -C /src --exclude=./.venv --exclude=./build --exclude=./dist --exclude=./data -cf - . \
		| tar -C /tmp/app -xf - && /tmp/app/packaging/linux/build-deb.sh /out && chown $$OWNER /out/*.deb'

deb-local: ## Build the .deb on this machine (it then needs a glibc as new as this one)
	packaging/linux/build-deb.sh

logs: ## Follow the log of the server service (Ctrl+C to stop)
	journalctl --user -u awaitdecision-mcp -f -n 50

status: ## Show whether the server service runs, and its last log lines
	systemctl --user status awaitdecision-mcp --no-pager || true

clean: ## Remove caches (keeps data/)
	rm -rf .pytest_cache .ruff_cache
	find . -name __pycache__ -type d -prune -not -path './.venv/*' -exec rm -rf {} +
