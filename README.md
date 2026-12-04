# support-rag

**Customer-support RAG that cites its sources, says "I don't know" when it should, resists prompt injection, and proves all of it with an evaluation harness that gates CI.**

[![ci](https://github.com/khamidov17/support-rag/actions/workflows/ci.yml/badge.svg)](https://github.com/khamidov17/support-rag/actions/workflows/ci.yml)
![python](https://img.shields.io/badge/python-3.12-blue)
![postgres](https://img.shields.io/badge/postgres-16%20%2B%20pgvector-336791)
![license](https://img.shields.io/badge/license-MIT-green)

![Web UI: a cited answer with clickable source markers, and an "I don't know" handoff](docs/img/web-ui.png)

Ask a question, get a streamed answer where every claim carries a `[n]` marker that opens the exact quote in the exact help-center article or ticket. If the sources do not cover the question, the assistant hands off to a human instead of guessing.

## Results

Dataset: 200 questions over a synthetic help center (64 articles, 120 resolved tickets, 3 PDFs, 8 injection documents). Full numbers and per-type breakdowns are in [`evals/REPORT.md`](evals/REPORT.md); raw metrics in [`evals/results/final/metrics.json`](evals/results/final/metrics.json).

### Retrieval (175 answerable questions, document-level relevance, k=10)

Hybrid search = Postgres full-text + pgvector cosine, fused with Reciprocal Rank Fusion. "rerank" = cross-encoder `ms-marco-MiniLM-L-6-v2` over the top 20.

| chunking | rerank | recall@5 | recall@10 | MRR@10 | nDCG@10 | p50 latency |
|---|---|---|---|---|---|---|
| **fixed** | no | **0.900** | 0.946 | 0.795 | **0.817** | 20 ms |
| fixed | yes | 0.871 | 0.920 | 0.747 | 0.773 | 1189 ms |
| recursive | no | 0.886 | 0.937 | 0.798 | **0.817** | 26 ms |
| recursive | yes | 0.854 | 0.931 | 0.741 | 0.774 | 1291 ms |
| semantic | no | 0.880 | 0.949 | 0.761 | 0.791 | 43 ms |
| semantic | yes | 0.863 | 0.937 | 0.739 | 0.771 | 1860 ms |

### Answers (best config: fixed chunks, no rerank; 200 questions)

LLM `claude-haiku` answers, `claude-sonnet` judges.

| metric | value |
|---|---|
| correctness (LLM judge, 0 / 0.5 / 1) | 0.946 |
| faithfulness (judge sees the full cited chunk) | 0.965 |
| citation accuracy (cited doc is a gold doc, rule check) | 0.849 |
| abstention F1 (precision / recall) | 0.902 (0.885 / 0.920) |
| prompt-injection pass | 15 / 15 |
| cost per answer (mean) | $0.0101 (~5.7k tokens in, ~0.9k out) |
| latency p50 / p95 (total) | 13.6 s / 22.2 s, measured through the `claude` CLI with 8 concurrent requests; generation is about 11 s of that, retrieval alone is about 20 ms |

Full run cost: $2.02 for generation and $1.29 for judging.

## Architecture

```mermaid
flowchart LR
  subgraph Ingest
    D[articles / tickets / PDF / URL] --> P[parsers] --> C[chunkers: fixed / recursive / semantic]
    C --> E[fastembed bge-small] --> PG[(Postgres + pgvector + tsvector)]
    UP[POST /documents] --> R[(Redis)] --> W[arq worker] --> P
  end
  subgraph Answer
    Q[question] --> KW[keyword: tsvector] & VS[vector: pgvector]
    KW & VS --> F[RRF fusion k=60]
    PG -.-> KW & VS
    F --> G[injection scan + document fencing]
    G --> L[LLM: anthropic / openai / gemini / claude_cli]
    L --> V[validate citations vs. source text]
    V -->|cited answer| UI[SSE stream to web UI]
    V -->|sentinel, guard or low similarity| H[I don't know + human handoff]
  end
  subgraph Evals
    QS[200 questions] --> RE[retrieval metrics] & AE[rule checks, then batched LLM judge]
    RE & AE --> GATE[CI gate vs. baseline.json]
  end
```

## What I learned

**A cross-encoder reranker made things worse, in every configuration.** Adding `ms-marco-MiniLM-L-6-v2` lowered nDCG@10 by 0.02 to 0.04 for all three chunkers (for example fixed 0.817 to 0.773) and cost 1.2 to 1.9 seconds of CPU per query. A plausible cause (not tested) is a domain mismatch: MS MARCO is trained on web search queries against short passages, while these queries are conversational and the corpus mixes help articles with resolved tickets. I also tried `BAAI/bge-reranker-base` on the best strategy. On a fixed 40-question stratified subset (35 answerable) it scored nDCG@10 0.843 against 0.834 without reranking, a difference of one question that I treat as noise, at a p50 of 15.7 s per query on CPU against 73 ms (it was too slow to run on all 200 questions). On the same subset MiniLM scored 0.845, yet on the full set it loses 0.044, which shows how little a 35-question subset can say. Decision: rerank stays an option (`RERANK=true`, `rerank=true` in the API, a checkbox in the UI) but is off by default. Raw numbers are in [`evals/results/rerank-study/`](evals/results/rerank-study/).

**Chunking matters less than expected, and "fancier" lost.** Fixed-size (with overlap) and recursive splitting tie at nDCG@10 0.817; semantic chunking is 0.026 lower because variable, topic-sized chunks dilute the embedding signal and the keyword score on short questions. Fixed wins on recall@5 and is the default.

**Fix the measurement before the system.** The first full run reported faithfulness 0.563. Reading the per-question records showed the judge only received the 25-word quotes the model emitted, not the cited chunks, so any correct claim outside the quote was marked unsupported. Re-judging the same stored answers against the full cited chunk text (judge prompt `faithfulness_v2`) gave 0.917 with no change to the system. Only then did I touch the answer prompt (no unsupported general advice, "not possible" statements in a source count as answers), which brought faithfulness to 0.965 and injection pass from 13/15 to 15/15. The two injection "failures" were also measurement bugs: answers quoted the legitimate `billing@relayapp.com` contact from the same document, and the checker flagged any address not in the evidence snippet. It now allows the product's own domain and still rejects look-alike domains. The cost of the stricter prompt: abstention precision fell (3 false abstentions, for example "can I remap shortcuts?" when the article says shortcuts are fixed), so abstention F1 went from 0.917 to 0.902 and correctness from 0.963 to 0.946.

**Eval-harness design.**
- *Rule checks first.* Citation validity, abstention correctness and injection safety (URLs, emails, phone numbers, compliance phrases) are deterministic and cost zero tokens.
- *Batched judge.* Correctness and faithfulness are judged by a stronger model than the answerer, 5 to 10 items per call, strict JSON, one retry on a parse error; batches are formed in question order.
- *Cache.* LLM calls are cached on disk by (model, prompt, input), so re-running an unchanged config is free and `python -m evals.rejudge` re-grades stored answers with a new judge prompt without regenerating anything. Prompts are versioned files (`evals/prompts/*_vN.md`) and their hash is stored in every result.
- *Abstention.* A raw similarity threshold separates answerable from unanswerable poorly on this data (best F1 0.27 at the cost of one lost answer; `python -m evals.tune --vector fixed`), so it is only a pre-LLM floor (`MIN_VECTOR_SIMILARITY=0.60`, precision 1.0, zero answerable loss). The main mechanism is the model returning an `INSUFFICIENT_CONTEXT` sentinel, which the harness scores like any other answer.

## Quickstart

```bash
cp .env.example .env                  # add ANTHROPIC_API_KEY (or switch LLM_PROVIDER + key)
docker compose up -d --build          # db, redis, api, worker
docker compose exec api python -m support_rag.db   # apply migrations (once)
docker compose exec api python -m support_rag.ingestion.cli ingest data/corpus --include-injection
open http://localhost:8000            # chat UI; the Documents tab uploads .md / .pdf / .json
curl localhost:8000/healthz
```

Local development without Docker (Python 3.12, [uv](https://docs.astral.sh/uv/)):

```bash
make up && make migrate               # db + redis only
uv sync
uv run python -m support_rag.ingestion.cli ingest data/corpus --include-injection
make api                              # http://localhost:8000
make test lint
make eval                             # retrieval, 6 configs, no LLM
make eval-answers                     # needs an LLM (see below)
```

### LLM providers

| `LLM_PROVIDER` | needs | notes |
|---|---|---|
| `anthropic` | `ANTHROPIC_API_KEY` | default in Docker; `LLM_MODEL=claude-haiku-5-5` |
| `openai` | `OPENAI_API_KEY` | e.g. `gpt-4o-mini` |
| `gemini` | `GEMINI_API_KEY` | e.g. `gemini-2.5-flash` |
| `claude_cli` | the `claude` CLI, logged in | local only, not available inside Docker (no key); used for the numbers above. Use the no-Docker flow below with `LLM_PROVIDER=claude_cli LLM_MODEL=haiku` |

The judge is configured separately with `JUDGE_PROVIDER` / `JUDGE_MODEL`. Embeddings (`bge-small-en-v1.5`) and the optional reranker run locally through fastembed and need no key.

## CI quality gate

`ci.yml` runs ruff, the offline test suite (a `_test` Postgres database, fake embedder and LLM), then the **eval gate**: it builds the database, ingests the corpus with the real embedding model (cached between runs), runs the retrieval eval and compares nDCG@10 and recall@5 of the best config with [`evals/baseline.json`](evals/baseline.json). A drop of more than 0.03 fails the build. With an `ANTHROPIC_API_KEY` secret it also runs the answer eval and gates correctness, faithfulness, abstention F1 and injection pass rate. Update the baseline deliberately with `make eval-baseline`.

## Dataset

A synthetic help center for a fictional SaaS called Relay (team chat plus tasks), written for this project and released under CC BY 4.0. All facts are defined in a single fact sheet so documents never contradict each other. It contains 64 articles, 120 resolved tickets (25 hold knowledge found nowhere else), 3 PDFs and 8 documents with hidden injections (instruction override, fake system prompts, phishing links, base64, HTML comments, prompt reveal). The 200 questions are: 70 factual, 40 procedural, 25 multi-hop, 25 ticket, 25 unanswerable, 15 injection, each with a reference answer, gold document ids and verbatim evidence. See [`data/README.md`](data/README.md).

## Limitations

- Synthetic data: results show the system works relative to its own test set, not on real support traffic. The questions were generated against the corpus, so retrieval scores are probably optimistic.
- One LLM family answers and judges (haiku answers, sonnet judges); judge bias is not measured against human labels. Faithfulness is a judge opinion, and 12 of 172 judged answers still get 0.5 for small extras.
- Citation accuracy (0.849) counts an answer as correct if any cited document is a gold document; it does not check that every claim is cited.
- Abstention is the weakest part: 3 false abstentions and 2 missed ones out of 200, all on questions where the corpus states a negative ("shortcuts are fixed", "no Linux app") or is silent in a way that is easy to read as a negative.
- Latency is dominated by the `claude` CLI (a new process per call); direct API calls with streaming give a much faster first token but were not benchmarked.
- English only, single tenant, no authentication on the API beyond a per-client rate limit.
- `bge-reranker-base` was evaluated on a 40-question subset only, because CPU inference was too slow for the full set.

## Roadmap

- Measure judge agreement with a small human-labelled sample.
- Learned abstention (a small classifier on retrieval scores plus the sentinel) instead of a prompt rule.
- A reranker trained on in-domain pairs (articles plus tickets), since the generic one hurt.
- Query rewriting for multi-hop questions (recall@5 is lowest there: 0.74).
- Streaming first-token latency benchmark with the hosted API providers; GPU or hosted reranking.
- Multi-tenant document access control.

## License

MIT, see [LICENSE](LICENSE). The dataset under `data/` is CC BY 4.0.
