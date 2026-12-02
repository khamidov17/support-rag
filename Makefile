.PHONY: up migrate test lint api worker eval
up:
	docker compose up -d db redis
migrate:
	uv run python -m support_rag.db
test:
	uv run pytest -q
lint:
	uv run ruff check . && uv run ruff format --check .
api:
	uv run uvicorn support_rag.api.main:app --reload --port 8000
worker:
	uv run arq support_rag.worker.WorkerSettings
eval:
	uv run python -m evals.run --strategies fixed,recursive,semantic --rerank both --answers none
