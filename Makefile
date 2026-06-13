.PHONY: dev build migrate test logs clean shell-backend shell-worker

# ── Dev ────────────────────────────────────────────────────
dev:
	docker-compose -f docker-compose.dev.yml up

dev-build:
	docker-compose -f docker-compose.dev.yml up --build

# ── Production ─────────────────────────────────────────────
build:
	docker-compose build

up:
	docker-compose up -d

down:
	docker-compose down

# ── Database ───────────────────────────────────────────────
migrate:
	docker-compose exec backend alembic upgrade head

migrate-down:
	docker-compose exec backend alembic downgrade -1

migrate-history:
	docker-compose exec backend alembic history

# ── Testing ────────────────────────────────────────────────
test:
	docker-compose exec backend pytest tests/ -v

test-coverage:
	docker-compose exec backend pytest tests/ -v --cov=app --cov-report=html

# ── Logs ───────────────────────────────────────────────────
logs:
	docker-compose logs -f

logs-backend:
	docker-compose logs -f backend

logs-worker:
	docker-compose logs -f worker

# ── Shells ─────────────────────────────────────────────────
shell-backend:
	docker-compose exec backend bash

shell-worker:
	docker-compose exec worker bash

shell-db:
	docker-compose exec postgres psql -U videorag -d videorag

# ── Cleanup ────────────────────────────────────────────────
clean:
	docker-compose down -v
	rm -rf data/

clean-data:
	rm -rf data/uploads/* data/frames/* data/faiss/*

# ── Setup ──────────────────────────────────────────────────
setup:
	cp .env.example .env
	mkdir -p data/uploads data/frames data/faiss
	@echo "✓ .env created — edit it with your settings"
	@echo "✓ data directories created"
	@echo "Run: make build && make dev"
