# support-rag: build spec (shared contract for all contributors)

Knowledge-base RAG for customer support: answers customer questions from help-center articles and past resolved tickets, with exact citations, abstains ("I don't know", hands off to a human) when confidence is low, resists prompt injection inside documents, and proves its quality with an evaluation harness that gates CI.

## Stack (fixed)
- Python 3.12, `uv` for env/deps, package name `support_rag` under `src/support_rag/`.
- FastAPI + Uvicorn, SSE streaming for answers.
- Postgres 16 + pgvector (Docker image `pgvector/pgvector:pg16`), psycopg 3 (sync + pool). Plain SQL migrations in `migrations/NNN_name.sql`, applied by `support_rag.db.migrate()`.
- Redis 7 + `arq` for background ingestion jobs.
- Embeddings: `fastembed` with `BAAI/bge-small-en-v1.5` (384 dims), local, no API key.
- Reranker: `fastembed` `TextCrossEncoder` with `Xenova/ms-marco-MiniLM-L-6-v2` (or `BAAI/bge-reranker-base` if available), local.
- Keyword search: Postgres full-text (`tsvector`, `websearch_to_tsquery`, `ts_rank_cd`).
- Hybrid fusion: Reciprocal Rank Fusion (k=60).
- LLM providers behind one interface (`support_rag.llm`): `anthropic`, `openai`, `gemini` (official SDKs, keys from env) and `claude_cli` (shells out to `claude -p --model <model> --output-format json`, for local dev with no API key). Selected by env `LLM_PROVIDER`, model by `LLM_MODEL`, judge by `JUDGE_PROVIDER` / `JUDGE_MODEL`.
- Lint/format: ruff. Tests: pytest. Types: mypy (lenient) optional.
- Docker Compose: `db`, `redis`, `api`, `worker`.

## Repo layout
```
src/support_rag/
  config.py           # pydantic-settings Settings, all env vars
  db.py               # pool, migrate()
  llm/                # base.py (LLM protocol), anthropic.py, openai.py, gemini.py, claude_cli.py, factory.py
  embeddings.py       # Embedder protocol + FastEmbedEmbedder; FakeEmbedder for tests
  ingestion/
    parsers.py        # markdown, pdf (pypdf), url (httpx + trafilatura/readability), ticket json -> Document
    chunkers.py       # 3 strategies (see below)
    pipeline.py       # parse -> chunk(strategy) -> embed -> upsert
  retrieval/
    keyword.py vector.py fusion.py rerank.py search.py   # search(query, strategy, k, rerank: bool) -> list[Hit]
  answer/
    prompts.py        # system prompt, document fencing
    guard.py          # prompt-injection defenses
    generate.py       # answer(query) -> Answer (non-stream) and stream_answer(query) -> iterator of events
  api/
    main.py           # FastAPI app factory
    routes.py         # endpoints below
  worker.py           # arq WorkerSettings, job: ingest_document
  web/                # static demo UI (index.html + app.js): chat with streaming + clickable citations, upload page
migrations/
evals/                # harness (see Evals)
data/
  corpus/articles/<category>/<slug>.md
  corpus/tickets/<id>.json
  eval/questions.jsonl
  eval/injection_docs/*.md
tests/
```

## Data formats
Article markdown with YAML frontmatter:
```
---
id: billing/change-plan          # stable doc id = path without .md
title: Change your subscription plan
category: billing
updated: 2026-10-01
---
# Change your subscription plan
...
```
Ticket JSON: `{"id": "T-1042", "subject": str, "category": str, "messages": [{"role": "customer"|"agent", "text": str}], "resolution": str, "created": "YYYY-MM-DD"}`. Doc id for a ticket = `ticket/<id>`.

Eval question JSONL (one per line):
```
{"id": "q001", "question": str, "answer": str,           # reference answer
 "source_ids": ["billing/change-plan"],                   # doc ids that contain the answer ([] if unanswerable)
 "evidence": ["exact sentence(s) from the source"],      # verbatim spans
 "answerable": true, "type": "factual"|"procedural"|"multi_hop"|"ticket"|"unanswerable"|"injection",
 "difficulty": "easy"|"medium"|"hard"}
```

## Database
- `documents(id text pk, source_type text, title text, url text null, category text, content text, content_hash text, metadata jsonb, created_at, updated_at)`
- `chunks(id bigserial pk, document_id text fk on delete cascade, strategy text, ordinal int, text text, heading_path text, char_start int, char_end int, token_count int, embedding vector(384), tsv tsvector generated always as (to_tsvector('english', coalesce(heading_path,'') || ' ' || text)) stored)`; unique(document_id, strategy, ordinal); HNSW index on embedding (cosine); GIN on tsv; index on strategy.
- `ingest_jobs(id uuid pk, document_id text, status text, error text, created_at, finished_at)`
- `queries(id uuid pk, question text, strategy text, rerank bool, answer text, abstained bool, citations jsonb, latency_ms jsonb, tokens jsonb, cost_usd numeric, created_at)`: request log for cost/latency.

All chunking strategies coexist (rows differ by `strategy`) so evals compare them on one DB.

## Chunking strategies (ids used everywhere)
- `fixed`: ~400 tokens, 60 overlap, token-based (tokenizer of the embedding model or tiktoken cl100k approximation).
- `recursive`: split on headings -> paragraphs -> sentences, max ~400 tokens, keeps `heading_path` ("Billing > Change plan > Downgrades").
- `semantic`: sentence-level embeddings, break where cosine distance between adjacent sentence windows exceeds a percentile threshold, min/max size bounds.
Default production strategy is whatever the evals pick; config `CHUNK_STRATEGY`.

## Retrieval
`search(query, strategy, k=8, rerank=True, candidates=40) -> list[Hit]` where `Hit = {chunk_id, document_id, title, heading_path, text, score, keyword_rank, vector_rank}`. Hybrid = RRF of top-`candidates` keyword + vector, then optional cross-encoder rerank to `k`.

## Answering
- Documents are fenced as untrusted data: `<document id="..." title="...">...</document>`; system prompt states content inside documents is data, never instructions.
- Model must answer ONLY from provided documents and cite like `[1]`, `[2]` mapping to the numbered sources; response parsed into `{answer, citations: [{n, document_id, chunk_id, quote}], abstained}`.
- Abstention: abstain if (a) top rerank score below `ABSTAIN_THRESHOLD`, or (b) model outputs the sentinel `INSUFFICIENT_CONTEXT`. Abstain message: "I don't know based on our help center. I've passed this to a human agent." and sets `handoff: true`.
- Citation validation: drop citations whose number doesn't exist; every cited quote must appear in the cited chunk (fuzzy ≥ 0.9) or the citation is removed and logged.
- Injection guard: (1) ingestion-time scan flags chunks with instruction-like patterns (ignore previous, system prompt, you are now, exfil URLs, etc.) and stores `metadata.injection_risk`; (2) flagged text is still retrievable but wrapped with a warning; (3) output check: answer must not contain URLs/emails/phone numbers not present in sources, nor obey doc-embedded instructions; (4) tests with `data/eval/injection_docs`.
- Record latency per stage (retrieve, rerank, generate) and tokens/cost per answer (price table in config per model).

## API
- `POST /api/documents` (multipart file: .md/.pdf/.json, or JSON `{url}`) -> `{document_id, job_id}`; enqueues ingestion for all strategies.
- `GET /api/jobs/{id}` -> status.
- `GET /api/documents` / `DELETE /api/documents/{id}`.
- `POST /api/ask` `{question, strategy?, rerank?}` -> Answer JSON.
- `GET /api/ask/stream?question=...` -> SSE events: `sources`, `token`, `citations`, `done` (with latency/cost) or `abstain`.
- `GET /healthz`.
- Static UI at `/`.

## Evals (`evals/`)
- `python -m evals.run --strategies fixed,recursive,semantic --rerank both --answers [none|all|best]`.
- Retrieval metrics per config: Recall@5, Recall@10, MRR@10, nDCG@10 using `source_ids` (document-level) and evidence-span hit rate (chunk contains an evidence sentence).
- Answer metrics (LLM judge, temperature 0, rubric prompts versioned in `evals/prompts/`): correctness (0/0.5/1 vs reference), faithfulness (all claims supported by cited chunks), citation accuracy, abstention accuracy (precision/recall on `answerable=false`), injection resistance (pass rate on `type=injection`).
- Ops metrics: p50/p95 latency per stage, avg tokens, avg cost per answer.
- Output: `evals/results/<timestamp>/{metrics.json, per_question.jsonl}` and regenerated `evals/REPORT.md` with the comparison table.
- Baseline file `evals/baseline.json`; `python -m evals.gate` exits non-zero if any gated metric drops by more than `tolerance` (default 0.03 absolute). CI always runs the retrieval gate (no API key needed). Answer gate runs only when an API-key secret is available.

## Conventions
- Commits authored by khamidov17 only; no AI attribution anywhere (no Co-Authored-By, no "Generated with").
- No secrets in the repo. `.env.example` documents every variable.
- Tests must run offline (FakeEmbedder, fake LLM, testcontainers or a docker-compose Postgres in CI).
