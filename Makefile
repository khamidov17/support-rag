.PHONY: up migrate test lint api worker eval eval-quick eval-answers eval-all eval-gate eval-baseline eval-tune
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
eval-quick:
	uv run python -m evals.run --subset 40 --answers best
eval-answers:
	uv run python -m evals.run --answers best
eval-all:
	uv run python -m evals.run --answers all
eval-gate:
	uv run python -m evals.gate --results "$$(ls -d evals/results/*/ | tail -1)" --baseline evals/baseline.json
eval-baseline:
	uv run python -m evals.gate --write-baseline "$$(ls -d evals/results/*/ | tail -1)"
eval-tune:
	uv run python -m evals.tune "$$(ls -d evals/results/*/ | tail -1)"
