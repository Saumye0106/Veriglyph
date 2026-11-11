# Code Style

Goal: code that a teammate can read once and change safely. Keep it plain.

## 1. General

- Small functions, one job each. If a function needs a comment to explain what it does, rename or split it.
- Comments explain why, not what.
- No dead code, no commented-out code, no TODOs without a ticket or name.
- Prefer explicit over clever. Prefer boring libraries over new ones.
- Domain words are fixed. Use them the same way everywhere: `label`, `label_version`, `element`, `rule`, `finding`, `impact_item`, `change_event`, `decision`.
- Every finding, decision and state change goes through the audit service. Never write to `audit_event` from anywhere else.

## 2. Python (backend)

- Python 3.12. Type hints on all function signatures. `mypy --strict` on `app/`.
- Formatter and linter: `ruff format` and `ruff check` (rules: E, F, I, B, UP, S, SIM, RUF). Line length 100.
- Pydantic v2 models for all API input and output and for LLM output schemas.
- SQLAlchemy 2.0 style with typed models. No raw SQL strings except in reviewed query modules, always with bound parameters.
- API handlers are plain `def` with synchronous SQLAlchemy sessions (FastAPI runs them in a thread pool). One session and one transaction per request, so a business change and its audit event commit together. Use `async def` only for handlers that await external I/O (the LLM gateway). CPU-heavy work (OCR, parsing) goes to the worker.
- Naming: `snake_case` for functions and variables, `PascalCase` for classes, `UPPER_SNAKE` for constants. Modules are short nouns.
- Use `dataclass(frozen=True)` or Pydantic models for value objects. No dict-of-dicts passing between layers.
- Raise typed exceptions from `app/core/errors.py`. Handlers map them to HTTP codes. Never `except Exception: pass`.
- Logging with `structlog`. No `print`.
- Imports: standard library, third party, local, enforced by ruff.

### Layering

```
api (routers)  →  services  →  agents / rules / repositories  →  db
```

- Routers: parse, authorize, call a service, return. No business logic.
- Services: transactions and orchestration.
- Agents and rules: pure logic where possible, so they are easy to test.
- Repositories: the only place that touches SQLAlchemy sessions.
- Lower layers never import upper layers.

### Rule checks

- One check per module under `app/rules/checks/`. Each exposes `check(element, context) -> list[FindingDraft]`.
- A check is pure and deterministic. No network, no clock, no randomness.
- Every `FindingDraft` must set `rule_code`, `citation` and `evidence`. The type does not allow empty values.
- Register checks in one registry so the list of active checks is visible in one place.

### LLM code

- Only `app/llm/` talks to the provider. Everything else calls the gateway.
- Prompts live in `app/llm/prompts/` as versioned template files, not inline strings.
- Output is parsed with a Pydantic schema. On failure, retry once, then fail the item with a clear error.
- Temperature 0. Model name comes from configuration.
- Untrusted text goes inside delimiters and is never concatenated into instructions.

## 3. TypeScript and React (frontend)

- TypeScript strict mode. No `any` without a comment.
- ESLint (typescript-eslint, react-hooks, jsx-a11y) and Prettier. Line length 100.
- Function components and hooks only.
- Server state with TanStack Query. Local UI state with `useState` or `useReducer`. No global store unless needed.
- API client is generated from the OpenAPI spec. Do not hand-write request types.
- Naming: `PascalCase` components and files for components, `camelCase` for functions, `use` prefix for hooks, `kebab-case` for CSS and asset files.
- One component per file. Co-locate tests and styles.
- No inline colors or spacing values. Use design tokens from DESIGN_SYSTEM.md.
- Render all label and finding text as text. Never as HTML.

## 4. SQL and Migrations

- Alembic migrations, one change per migration, with a downgrade where possible.
- Table and column names in `snake_case`, singular table names.
- Every foreign key has an index. Every table has `created_at`.
- Never edit a migration that has been merged.

## 5. API Conventions

- REST, JSON, base path `/api/v1`. Plural nouns for collections.
- Status codes: 200, 201, 202 (job accepted), 204, 400, 401, 403, 404, 409, 422, 429.
- Error body: `{"error": {"code": "...", "message": "...", "request_id": "..."}}`.
- Long jobs return 202 with a job id. Clients poll or listen on SSE.
- Timestamps are ISO 8601 in UTC.
- Pagination: `limit` and `cursor`.

## 6. Git and Review

- Branches: `feat/<topic>`, `fix/<topic>`, `docs/<topic>`, `chore/<topic>`.
- Commits follow Conventional Commits: `feat(impact): add translation dependency traversal`.
- Pull requests are small (under about 400 changed lines), have a short description and a test plan, and need one review.
- CI must pass before merge. Squash merge into `main`.
- Never commit secrets, `.env`, real documents or large binaries. Synthetic data files are small and live under `data/`.

## 7. Documentation

- Public functions in `app/services` and `app/agents` have a one-line docstring.
- If behavior changes, update the matching file in `docs/` in the same pull request.
- Rule base entries must carry their citation. A rule with no citation does not merge.

## 8. Tooling

| Task | Command |
|------|---------|
| Format and lint backend | `ruff format . && ruff check .` |
| Type check backend | `mypy app` |
| Lint frontend | `npm run lint` |
| Format frontend | `npm run format` |
| All checks | `make check` |

Pre-commit hooks run ruff, prettier, gitleaks and a trailing-whitespace check.
