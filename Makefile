.PHONY: install dev db-up db-down fixtures clean reset

# Install dependencies
install:
	uv sync

# Start the development server
dev:
	uv run uvicorn backend.main:app --reload

# Start PostgreSQL
db-up:
	docker compose up -d

# Stop PostgreSQL
db-down:
	docker compose down

# Load fixtures from discounts.json into PostgreSQL
fixtures:
	uv run python -m backend.fixtures

# Remove PostgreSQL volume (destroys all data)
clean:
	docker compose down -v

# Full reset: clean db, restart, and reload fixtures
reset: clean db-up
	@echo "Waiting for PostgreSQL to be ready..."
	@sleep 3
	$(MAKE) fixtures


