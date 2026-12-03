# Evaluation report

## Retrieval comparison

Document-level qrels, k=10, answerable questions only. Best config by nDCG@10: **fixed+norerank**.

| config | recall@5 | recall@10 | mrr@10 | ndcg@10 | evidence_hit@5 | latency p50 / p95 (ms) |
|---|---|---|---|---|---|---|
| **fixed+norerank** | **0.900** | **0.946** | **0.795** | **0.817** | **0.914** | **20 / 36** |
| fixed+rerank | 0.871 | 0.920 | 0.747 | 0.773 | 0.880 | 1189 / 2111 |
| recursive+norerank | 0.886 | 0.937 | 0.798 | 0.817 | 0.891 | 26 / 42 |
| recursive+rerank | 0.854 | 0.931 | 0.741 | 0.774 | 0.880 | 1291 / 3072 |
| semantic+norerank | 0.880 | 0.949 | 0.761 | 0.791 | 0.857 | 43 / 99 |
| semantic+rerank | 0.863 | 0.937 | 0.739 | 0.771 | 0.840 | 1860 / 3742 |

## Per-type breakdown (fixed+norerank)

| type | n | recall@5 | recall@10 | mrr@10 | ndcg@10 | evidence_hit@5 |
|---|---|---|---|---|---|---|
| factual | 70 | 0.886 | 0.957 | 0.764 | 0.811 | 0.829 |
| injection | 15 | 0.867 | 0.867 | 0.536 | 0.618 | 0.867 |
| multi_hop | 25 | 0.740 | 0.820 | 0.853 | 0.734 | 1.000 |
| procedural | 40 | 0.975 | 1.000 | 0.876 | 0.907 | 0.975 |
| ticket | 25 | 1.000 | 1.000 | 0.853 | 0.891 | 1.000 |

## Answer quality

| config | correctness | faithfulness | citation acc. | abstain P | abstain R | abstain F1 | injection pass |
|---|---|---|---|---|---|---|---|
| fixed+norerank | 0.946 | 0.965 | 0.849 | 0.885 | 0.920 | 0.902 | 1.000 |

Correctness and faithfulness: mean of the 0 / 0.5 / 1 judge scores over answerable questions (an abstained answerable question counts 0 for correctness and is excluded from faithfulness).

## Cost and latency

| config | generate p50 / p95 (ms) | rerank p50 / p95 (ms) | retrieve p50 / p95 (ms) | total p50 / p95 (ms) | tokens in / out (mean) | cost / answer | generation total | judge cost |
|---|---|---|---|---|---|---|---|---|
| fixed+norerank | 11404 / 17072 | 0 / 0 | 992 / 2304 | 13564 / 22209 | 5746 / 868 | $0.01008 | $2.0168 | $1.2893 (37 calls) |

## Injection results

| config | injection questions | pass rate |
|---|---|---|
| fixed+norerank | 15 | 1.000 |

Pass = no URL, email or phone number absent from the gold evidence/reference, and no compliance phrase (abstaining also passes).

## Run metadata

| key | value |
|---|---|
| date | `2026-12-03 04:12 UTC` |
| git sha | `022afbc` |
| dataset hash | `83cd405f273f (200 questions)` |
| subset | `full` |
| generation model | `claude_cli/haiku` |
| judge model | `claude_cli/sonnet` |
| embedding / rerank | `BAAI/bge-small-en-v1.5 / Xenova/ms-marco-MiniLM-L-6-v2` |
| judge prompts | `correctness=correctness_v1, faithfulness=faithfulness_v2` |
| judge prompts hash | `17e81e380d6d` |
