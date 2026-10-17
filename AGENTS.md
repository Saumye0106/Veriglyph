# AGENTS.md

Instructions for AI coding agents working in this repository. Humans can read it too.

## Project

Change-driven medical device label compliance with a verifiable audit trail (Teliport Season 4, Case Study 4).
When a product or regulatory change arrives, the system finds every affected label, market and language, checks content against cited rules, and records every decision. A named person gives final approval.

Read these before you change anything:

| File | Read it when |
|------|--------------|
| [docs/PRD.md](docs/PRD.md) | You need to know what to build and why |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | You touch components, agents, API, or deployment |
| [docs/DATABASE.md](docs/DATABASE.md) | You touch models, migrations, or queries |
| [docs/SECURITY.md](docs/SECURITY.md) | You touch auth, audit, uploads, or LLM code |
| [docs/CODE_STYLE.md](docs/CODE_STYLE.md) | You write any code |
| [docs/TESTING.md](docs/TESTING.md) | You write tests or touch the evaluation |
| [docs/DESIGN_SYSTEM.md](docs/DESIGN_SYSTEM.md) | You touch the frontend |

## Stack

- Backend: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, RQ with Redis
- Database: PostgreSQL 16 with pgvector
- Frontend: React, TypeScript, Vite, TanStack Query, Tailwind, Radix UI
- Parsing: PyMuPDF, Tesseract, zxing-cpp
- LLM: Anthropic API through the gateway in `backend/app/llm/`
- Infra: Docker, docker compose, GitHub Actions

## Commands

```bash
make up           # start the full stack with docker compose
make seed         # load rules and the synthetic label set
make check        # lint, types, unit tests
make test         # all backend tests
make eval         # run the evaluation set and write eval_report.md
make e2e          # Playwright tests
```

Backend only: `cd backend && ruff check . && mypy app && pytest`.
Frontend only: `cd frontend && npm run lint && npm test`.

If a command above does not exist yet, create it in the Makefile instead of working around it.

## Non-Negotiable Rules

These are product guarantees. Do not weaken them to make something work.

1. **Human approval is mandatory.** No code path releases a label package without a human `decision` from an authorized, re-authenticated reviewer who is not the author. Agents never call approval or release.
2. **Hard checks are deterministic.** Symbols, UDI, GS1 and required-element checks are plain code. Do not replace them with an LLM call.
3. **Every finding cites a rule.** A finding needs `rule_code`, `citation` and `evidence`. Soft findings also need a retrieved passage id. If there is no citation, drop the finding.
4. **The impact set comes from the database.** The LLM may explain or suggest extra items (marked `llm_suggested`). It cannot remove an item from the deterministic set.
5. **The audit trail is append-only and hash-chained.** Write to it only through `services/audit.py`, in the same transaction as the change. Never add an UPDATE or DELETE on `audit_event` or `decision`.
6. **Synthetic data only.** Do not add real company, patient or regulatory documents that we have no right to include.
7. **No invented regulations.** Rule base content must come from the cited sources. If you are unsure of a clause number, write `TODO(verify)` in the YAML and mention it in your summary. Do not guess.

## Repository Map

```
backend/app/api/           routers (thin)
backend/app/services/      audit, review, release
backend/app/agents/        impact/ (Agent 1), compliance/ (Agent 2)
backend/app/rules/         rule engine and checks
backend/app/llm/           gateway, prompts, schemas
backend/app/retrieval/     embeddings and search
backend/app/parsing/       PDF, OCR, barcode
backend/app/db/            models, migrations, seed
frontend/                  React app
mock_plm_erp/              mock change feed and product data
data/rules/                rule base YAML
data/synthetic/            labels with seeded defects
data/eval/                 ground truth (never loaded by the app, only by eval)
infra/                     Dockerfiles, compose, deploy
```

## How to Work

- Make the smallest change that does the job. Do not refactor unrelated code.
- Follow [docs/CODE_STYLE.md](docs/CODE_STYLE.md). Match the style of nearby code.
- Write or update tests with the change. For rule checks, add passing, failing and edge cases.
- Run `make check` before saying you are done. If something fails, say so, with the output.
- If behavior changes, update the matching file in `docs/` in the same change.
- Do not read `data/eval/ground_truth.json` from application code, agent code or prompts. Only the eval harness may load it.
- Do not commit `.env`, keys or large binaries.
- Use Conventional Commits. Do not push or open pull requests unless asked.

## When Adding Things

**A new hard check**
1. Add a module in `backend/app/rules/checks/` with `check(element, context)`.
2. Add the rule to `data/rules/` with its citation, scope and effective dates.
3. Register it in the registry.
4. Add table-driven tests. Add a seeded defect and a clean case to the synthetic set and the ground truth.

**A new rule or rule version**
1. Add a YAML entry with `citation_doc`, `citation_clause`, `citation_version`, `source_url`.
2. Never edit a published version. Add a new one with `supersedes`.
3. Run `make seed` and `make eval`. Check that no metric regressed.

**A new API endpoint**
1. Router in `api/`, logic in `services/`, schemas in Pydantic.
2. Role check and audit event for every state change.
3. Regenerate the frontend client.

**A new LLM prompt**
1. Template file in `backend/app/llm/prompts/`, with a version.
2. Pydantic output schema. Untrusted text goes in delimiters.
3. Add a recorded-response test and an injection test.

**A new screen or component**
1. Use tokens and components from [docs/DESIGN_SYSTEM.md](docs/DESIGN_SYSTEM.md).
2. Status needs icon, word and color. Check keyboard use and contrast.

## Things to Ask About First

Stop and ask before you:
- change the data model in a way that needs a destructive migration
- add a new third-party service or a heavy dependency
- change the audit, signature or release logic
- loosen any item in "Non-Negotiable Rules"
- send any data to an external service other than the configured LLM provider

## Definition of Done

- Behavior works and is covered by tests
- `make check` passes, and `make eval` meets the targets in [docs/TESTING.md](docs/TESTING.md)
- Docs updated if needed
- No secrets, no real data, no stray debug code
- A short summary says what changed, what was tested, and anything left open
