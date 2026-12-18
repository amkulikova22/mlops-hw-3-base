PYTHON := python
COMPOSE := docker compose

CONFIG ?= baseline
CONCURRENCY ?= 4

.PHONY: up health seed test eval load down clean

up:
	$(COMPOSE) up -d postgres qdrant

health:
	$(COMPOSE) ps
	$(COMPOSE) exec -T postgres pg_isready -U nimbusdesk -d nimbusdesk
	curl -fsS http://127.0.0.1:6333/healthz
	curl -fsS http://127.0.0.1:8001/health
	curl -fsS http://127.0.0.1:8000/health

seed:
	$(PYTHON) tools/validate_data.py
	$(PYTHON) -m app.knowledge.indexer

test:
	$(PYTHON) tools/validate_data.py
	$(PYTHON) -m compileall -q app domain_api scripts
	$(PYTHON) -c "import app.db.models; from app.db.base import Base; print('Tables:', sorted(Base.metadata.tables))"
	$(PYTHON) -m pytest -v tests/

eval:
	mkdir -p reports/results
	$(PYTHON) -m scripts.check_agent | tee reports/results/agent_smoke_$(CONFIG).txt

load:
	@echo "Load test is not implemented yet."
	@echo "Required: 30 requests at concurrency 1, 4 and 8."
	@exit 2

down:
	$(COMPOSE) down

clean:
	@printf "Delete NimbusDesk Docker volumes and runtime state? [y/N] "; \
	read answer; \
	if [ "$$answer" = "y" ]; then \
		$(COMPOSE) down -v; \
		rm -rf runtime; \
		echo "NimbusDesk project data removed."; \
	else \
		echo "Cancelled."; \
	fi