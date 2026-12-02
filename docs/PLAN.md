# support-rag: build plan

Goal: a production-quality knowledge-base RAG for customer support, with a reproducible evaluation harness that gates CI. It is Project 2 of the portfolio plan (see ../../PORTFOLIO_PLAN.md).

Everything is developed locally on this Mac in /Users/macbook/code/support-rag. GitHub (khamidov17/support-rag, private until finished) is a backup and CI runner only.

## Team and order

Phase 1, in parallel:
- Foundation: pyproject, config, DB + migrations, LLM providers (anthropic / openai / gemini / claude_cli), embeddings, compose, API skeleton, CI. Works on main in this folder.
- Dataset: the "Relay" fictional SaaS help center (about 60 articles, 120 tickets, 3 PDFs, 8 injection docs) and 200 eval questions with a validator. Works in /Users/macbook/code/support-rag-data, branch `data`.

Phase 2, in parallel after the foundation lands:
- Ingestion: parsers (md / pdf / url / ticket), 3 chunkers (fixed, recursive, semantic), pipeline, arq worker, upload API.
- Retrieval + answering: keyword, vector, RRF hybrid, reranker, answer generation with citations, abstention, injection guard, SSE streaming, demo web UI.
- Evals: retrieval metrics, LLM-judge answer metrics, ops metrics (latency / cost), report generator, baseline + CI gate.

Phase 3:
- Merge, ingest the full corpus with all 3 strategies, and run the full eval locally (claude CLI as the LLM).
- Pick the best config and write the baseline.
- Professional README with the results table, architecture and the cost / latency numbers.
- CI green, then make the repo public.

## Definition of done
- `docker compose up` plus one ingest command plus the UI at localhost works end to end.
- 200-question eval: a table of 3 chunkers × rerank on/off (retrieval) and the best 2 configs (answers).
- CI fails on a quality regression.
- Cost and latency per answer are reported.
- The injection test set passes.
