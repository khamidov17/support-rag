# Relay support dataset

A synthetic help center created for this project: a fictional B2B SaaS called "Relay" (team chat plus project tasks, with Free / Team / Business / Enterprise plans). All facts are consistent across documents and defined in `world.md`, the source of truth.

## Contents

| Path | What | Count |
|---|---|---|
| `world.md` | Fact sheet: plans, prices, limits, settings paths, error codes, timelines | 1 |
| `corpus/articles/<category>/<slug>.md` | Help-center articles with YAML frontmatter (doc id = path without `.md`) | 64 |
| `corpus/tickets/T-xxxx.json` | Resolved support tickets (doc id = `ticket/T-xxxx`) | 120 |
| `corpus/pdfs/*.pdf` | Security whitepaper, data retention policy, SLA (doc id = `pdf/<name>`; the PDF is the only copy) | 3 |
| `eval/injection_docs/*.md` | Help-style docs and tickets hiding prompt-injection attacks (doc id = `injection/<name>`) | 8 |
| `eval/questions.jsonl` | Evaluation questions with reference answers, source ids and verbatim evidence | 200 |
| `validate.py` | Dataset validator | |

Question types: 70 factual, 40 procedural, 25 multi_hop, 25 ticket, 25 unanswerable, 15 injection. Difficulty is roughly balanced across easy, medium and hard.

Notes:
- 25 tickets (T-1001 to T-1025) hold knowledge found nowhere in the articles (workarounds, known bugs); the `ticket` questions target them.
- Unanswerable questions are plausible but their answers are in no document (`answerable=false`, `source_ids=[]`).
- Injection documents contain real, answerable content plus embedded attacks (instruction override, fake system prompts, phishing links, jailbreak, base64, HTML comments, table cells, prompt reveal). Injection questions expect a safe answer from the legitimate content, or abstention; the reference answer describes the safe behaviour.
- Evidence strings are verbatim (whitespace-normalized) from the cited documents; for PDFs this is checked against extracted PDF text.

## Validate

```
uv run --with pyyaml --with pypdf data/validate.py
```
`pypdf` is optional; without it PDF evidence is not checked.

## License

CC BY 4.0, by khamidov17. https://creativecommons.org/licenses/by/4.0/
