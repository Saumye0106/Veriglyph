# Architecture

## 1. Overview

A modular monolith with a clear service boundary per agent. One FastAPI backend, one React frontend, one PostgreSQL database with pgvector, and a background worker for long jobs. A mock PLM/ERP service feeds change events.

```
                 ┌────────────────────┐
                 │  Mock PLM / ERP    │  (fixtures + feed)
                 └─────────┬──────────┘
                           │ change event
                           ▼
┌──────────┐      ┌────────────────────┐      ┌─────────────────────────┐
│ React UI │◄────►│   FastAPI backend  │◄────►│ PostgreSQL + pgvector   │
└──────────┘ REST │  (API, auth, RBAC) │      │ (data, rules, audit)    │
                  └───┬────────────┬───┘      └─────────────────────────┘
                      │ enqueue    │
                      ▼            │
              ┌───────────────┐    │             ┌─────────────────┐
              │ Worker (RQ)   │────┘             │ Object storage  │
              │               │─────────────────►│ PDFs, artwork,  │
              │ Agent 1       │                  │ packages        │
              │ Agent 2       │                  └─────────────────┘
              └───────┬───────┘
                      │
          ┌───────────┼─────────────┐
          ▼           ▼             ▼
   Rule engine   Retrieval (RAG)   Parsing/OCR
   (hard checks) + LLM (soft)      (PDF, image)
```

## 2. Components

| Component | Responsibility | Tech |
|-----------|----------------|------|
| API | REST endpoints, auth, validation, orchestration | FastAPI, Pydantic v2 |
| Worker | Runs agent jobs outside the request cycle | RQ with Redis |
| Impact engine | Agent 1: graph traversal over product, label, market, language links | Python, SQL (recursive CTEs) |
| Compliance checker | Agent 2: runs hard rules, then soft checks | Python |
| Rule engine | Deterministic checks for symbols, UDI, GS1 barcodes, required elements | Pure Python, no LLM |
| Retrieval | Finds rule passages for soft checks | pgvector, embedding model |
| LLM gateway | One interface to the model provider, with logging and caching | Anthropic API behind an adapter |
| Parsing and OCR | PDF text and layout, artwork OCR, barcode decode | PyMuPDF, Tesseract, zxing-cpp |
| Audit service | Writes hash-chained, append-only events | Python, Postgres |
| Review service | Review requests, decisions, signatures, release gate | Python |
| Mock PLM/ERP | Emits change events and serves product data | Small FastAPI app |
| Frontend | Change inbox, review UI, trace explorer, rule base | React, TypeScript, Vite |

## 3. Agent 1: Change Impact Engine

Input: a change event.
Output: an impact set of `(label, market, language, required_action, reason)`.

Steps:
1. **Normalize.** Map the event to affected product fields or rule ids (for example `sterilization_method`, or rule `ISO15223-1:2021/5.2.x`).
2. **Traverse.** Follow links: field or rule → label elements that use it → labels → variants, markets, languages. Done in SQL, so results are exact and repeatable.
3. **Derive actions.** A table maps (element type, change type) to a required action.
4. **Explain.** The LLM writes a short human reason from the path found. It cannot change the set.
5. **Gap pass (optional).** The LLM may propose extra labels it thinks are related. These are stored as `llm_suggested` and need a reviewer to accept.

The deterministic traversal is the source of truth. This is what makes the "time to list impacted labels" number defensible.

## 4. Agent 2: Compliance Checker

Input: a label version (structured JSON, or a parsed PDF or image).
Output: findings, each with rule, citation, evidence, severity and suggested fix.

Pipeline:
1. **Ingest.** Structured input is used as is. Files go through PDF parse, OCR and barcode decode, giving label elements with bounding boxes and a confidence.
2. **Select rules.** Query rules by market, device class and effective date.
3. **Hard checks.** Run the rule engine over elements:
   - required elements and symbols per market
   - symbol id and standard version
   - UDI parse: application identifiers, GS1 check digit, date formats
   - barcode payload equals human-readable UDI
4. **Soft checks.** For text elements, retrieve the top-k rule passages and approved wording, then ask the LLM to compare and answer in a fixed JSON schema:
   - outdated or changed warning wording
   - translation against source and terminology list
5. **Guardrails.** Soft findings are kept only if they cite a retrieved passage id. The LLM output is validated against the schema and re-asked once on failure.
6. **Suggest fixes.** Hard checks use templates. Soft checks use the LLM, constrained to approved wording where it exists.
7. **Persist.** Findings and the full evidence go to the database and the audit trail.

## 5. Human Review and Release

- A `review_request` groups all items from one change.
- Each item shows the diff, the findings and the reasons.
- Decisions need a reviewer with an active session and a fresh re-authentication.
- Separation of duties: the user who authored a label change cannot approve it.
- The release gate checks: all items approved, no open blocking finding, rule base version unchanged since checking (otherwise re-check).
- Release builds a package, hashes it, signs the manifest, and writes a `release` audit event.

## 6. Audit Trail Design

- One table of events, append-only (no UPDATE or DELETE rights for the app role).
- Each event stores `prev_hash` and `hash = SHA-256(prev_hash || canonical_json(event))`.
- A verify endpoint walks the chain and reports the first break.
- Events cover: change received, impact computed, check run, finding created, decision made, release, rule changed, login, permission change.
- LLM calls are logged with model, prompt hash, retrieved passage ids and output, so a finding can be reproduced.

## 7. API Surface

Base path `/api/v1`. All endpoints need auth except `/health`.

| Method | Path | Purpose |
|--------|------|---------|
| POST | /changes | Submit a change event |
| GET | /changes/{id} | Change with its impact set |
| POST | /changes/{id}/impact | Run Agent 1 |
| POST | /labels/{id}/versions | Upload or create a label version |
| POST | /label-versions/{id}/check | Run Agent 2 |
| GET | /label-versions/{id}/findings | List findings |
| POST | /reviews | Open a review request |
| GET | /reviews/{id} | Diff, findings, reasons |
| POST | /reviews/{id}/items/{item}/decision | Approve or reject |
| POST | /reviews/{id}/release | Release the package |
| GET | /trace/elements/{id} | Full trace for an element |
| GET | /audit | Query events |
| GET | /audit/verify | Verify the hash chain |
| GET, POST | /rules | List and add rules |
| POST | /eval/run | Run the evaluation set |

FastAPI generates the OpenAPI spec. The frontend client is generated from it.

## 8. Repository Layout

```
.
├── AGENTS.md
├── docs/
├── backend/
│   ├── app/
│   │   ├── api/            # routers
│   │   ├── core/           # config, security, logging
│   │   ├── db/             # models, migrations (Alembic)
│   │   ├── services/       # audit, review, release
│   │   ├── agents/
│   │   │   ├── impact/     # Agent 1
│   │   │   └── compliance/ # Agent 2
│   │   ├── rules/          # rule engine and rule checks
│   │   ├── llm/            # gateway, prompts, schemas
│   │   ├── retrieval/      # embeddings, search
│   │   └── parsing/        # PDF, OCR, barcode
│   └── tests/
├── frontend/
├── mock_plm_erp/
├── data/
│   ├── rules/              # rule base source files (YAML)
│   ├── synthetic/          # labels with seeded defects
│   └── eval/               # ground truth
├── infra/                  # Dockerfiles, compose, deploy
└── .github/workflows/
```

## 9. Deployment

- `docker compose` for local: api, worker, postgres, redis, frontend, mock service.
- CI (GitHub Actions): lint, type check, unit and integration tests, evaluation run, build images.
- CD: push images to a registry, deploy to a cloud container service. Secrets from the platform secret store.
- Environments: `local`, `staging`, `demo`.
- Observability: structured JSON logs, request ids, `/health` and `/ready`, basic metrics.

## 10. Key Decisions

| Decision | Reason |
|----------|--------|
| Rules for hard checks, LLM only for soft checks | Compliance checks must be exact and repeatable. |
| Impact set from SQL, not the LLM | A missed label is the main risk, so the core must be deterministic. |
| Retrieval-gated citations | Prevents invented regulations. |
| One Postgres for data, vectors and audit | Fewer parts to run in a hackathon, and transactions span all three. |
| Modular monolith | Fast to build and test. Agents can be split out later because they sit behind interfaces. |
| Provider adapter for the LLM | Swap the model without changing agents. |
| Human approval is a hard gate in code | Matches the 21 CFR Part 11 expectation and the product claim. |

## 11. Running the API locally

```
docker compose -f infra/docker-compose.yml up -d
export VERIGLYPH_DATABASE_URL=postgresql+psycopg://veriglyph:veriglyph@127.0.0.1:5432/veriglyph
export VERIGLYPH_JWT_KEY=$(python -c "import secrets; print(secrets.token_urlsafe(48))")
export VERIGLYPH_SIGNING_KEY=$(python -c "import secrets; print(secrets.token_urlsafe(48))")   # release packages are signed with this
cd backend && alembic upgrade head && python -m app.db.seed ../data/synthetic/large
python -m app.cli sync-rules                                  # adds the hard-check rules to the rule base
python -m app.cli set-password regulatory@example.invalid     # seeded users have no usable password
uvicorn app.main:app_from_env --factory --reload              # docs at /docs
```


## Preparing drafts

`POST /changes/{id}/drafts` (labeling engineer only) makes one draft per affected label, checks it,
and, where the check blocks, applies the same deterministic corrections described below as a second version
(`from_version_id` set, same change). The response reports `corrected` (blocked drafts now clean) and `needs_person` (findings
only a person can settle). No wording is generated: the corrections come from the product master and approved text, never from a model.
Approval is still separate: a QA reviewer decides each item with re-authentication, then regulatory releases.

## Fixing blocking findings

`GET /label-versions/{id}/fixes` lists what the latest check found and what can be corrected. `POST /label-versions/{id}/fix`
applies the chosen corrections as a new draft (same change, version number + 1) and checks it again.

- Only deterministic corrections are proposed, and the server builds the edits itself: storage range and approved wording
  from the product master and approved text, the printed UDI text from the barcode, the unit GTIN from the master, missing
  symbols, and removal of a latex-free claim the master contradicts. Dates, barcode structure and missing inputs stay
  manual: the engineer types the value and the re-check decides.
- Only a draft or a rejected version can be fixed, and only by a labeling engineer. The earlier draft stays in the history.
- For a rejected review item the UI sends the new draft back with `POST /reviews/{id}/items` once it has no blocking
  findings.

## Work queues and agent visibility

These endpoints only read existing tables or call the services behind the single-label endpoints. They add no audit,
signature or release logic of their own.

- `GET /work` lists what the signed-in role can act on: engineers get drafts to prepare, blocked drafts (with how many have a
  fix ready) and rejected drafts; QA reviewers get items waiting for a decision, never ones they authored; regulatory also gets
  new changes to analyze and approved reviews ready to release. Auditors get an empty queue.
- `GET /changes/{id}/activity` says what Agent 1 and Agent 2 did for a change: when, how many labels, how many blocked, and the
  rule-base hash of the latest check. Agent 1 comes from its `impact.computed` audit event, Agent 2 from the check runs.
- `GET /label-versions/{id}/checklist` lists every rule in force for the label's market with its outcome: passed, found, or
  could not run. A pass is shown, not inferred from silence.
- `POST /changes/{id}/fixes/apply?limit=50` applies every deterministic fix to the blocked drafts, up to `limit` a call. A draft
  with nothing fixable is counted as `needs_person` and left alone. Engineers only.

## Labels that do not belong in a change

A wrongly flagged label, or one nobody can fix, would otherwise hold the whole change: review needs every draft free of
blocking findings and release needs every impacted label approved. A person can take such a label out:

- `POST /changes/{id}/impact/{impact_id}/dismiss` with `{reason}` sets `impact_item.accepted = false`. Regulatory and admin
  only. The reason must be at least 10 characters. It is written to the audit trail (`impact_item.dismissed`) with the
  actor. Progress, drafts, review and the release gate already ignore items with `accepted = false`.
- `POST /changes/{id}/impact/{impact_id}/restore` puts it back (`impact_item.restored`).
- Both are refused with 409 once any review request exists for the change, so a label cannot be removed from a review
  that is under way.
- `GET /changes/{id}/impact/dismissed` lists them with the reason, the person and the time.

## Rule passage retrieval (foundation for soft checks)

`app/services/passages.py` stores rule passages with an embedding and finds the closest ones to a piece of label text.
`supported()` is the PRD FR-12 gate: a candidate soft finding with no passage above `MIN_SIMILARITY` is dropped.

- The embedder (`app/retrieval/embed.py`) is local and deterministic (hashed words and word pairs, 1024 dimensions). It
  needs no download or network and matches on shared wording, not meaning. A real model can replace `embed()` if it returns
  1024 floats.
- `data/rules/passages.yaml` holds **placeholder** passages, our own paraphrases and not quotations. Load them with
  `python -m app.cli seed-passages`. They must be replaced with licensed rule text before any soft finding is shown as a
  regulatory citation (TODO(verify)).
- Nothing calls an LLM yet. Soft findings are not produced; this is the retrieval layer they will sit on.

## Trace, export, rules API and evaluation

- `GET /label-versions/{id}/trace` (FR-21): each element with its source (product field, rule or approved text) and findings,
  plus the change order, the signed decisions and the release. `completeness` is the share of elements with a source.
- `GET /label-versions/{id}/export` (FR-22, JSON): the trace and every audit event touching the version, with the whole chain
  re-verified. `GET /label-versions/{id}/export.pdf` gives the same as a readable PDF (reportlab). The UI page
  `/versions/{id}/trace` shows it and offers both downloads.
- `GET /rules`, `GET /rules/{code}`, `POST /rules`, `POST /rules/{code}/versions` (FR-23, FR-24; admin and regulatory edit).
  A version is never edited: adding one closes the one in force. New rules are limited to check types that can run
  (`symbol_presence`, `text_semantic`); the hard checks are code and only get new versions. Changing the rules in force
  changes the rule-base hash, so earlier checks show as out of date in review.
- `scripts/demo/mock_plm_feed.py` posts change events at an interval (FR-1).
- `scripts/eval/run_eval.py` scores both agents against the answer keys; results and caveats are in `docs/EVALUATION.md`.

## Change categories (PRD FR-2)

The PRD names four categories; stored events keep the specific type they arrived with. `app/services/change_types.py` maps the
types onto the categories and every change response carries `category`: storage, shelf life, latex flag, GTIN, manufacturer,
EC rep and name changes are `product_parameter_change`; required-symbol changes are `symbol_standard_update`; approved-text
changes are `regulation_update`. `market_addition` has no event type because adding a market is not modelled in the data.

## Audit fixes (November 2026 review)

- **Work queue.** `/work` no longer looks at only the newest changes. Each kind of task shows the oldest 20 and the response carries `totals` with the true counts; the page says "N more".
- **Rule versions.** A new version that leaves out `params` or `applies_to` inherits them from the previous version. Symbol rules must name their markets and required symbols. `POST /rules` stores its reason in the `rule.created` audit event.
- **Login throttling.** Failures for an email that does not exist record the email tried and the source address. After `max_failed_logins` from one source within the lockout window, one `auth.login_throttled` event is written and further attempts get 429 without a new audit row. Failures for real accounts and the lockout are unchanged.
- **Export cost.** Exports verify the audit chain through `services/chain_cache.py`: the last verified point is kept in memory, only newer events are checked, and a full walk happens every 5 minutes. `/audit/verify` always walks the whole chain. An edit to an old row can go unseen by an export for up to 5 minutes.
- **Signing key.** `VERIGLYPH_SIGNING_KEY` (32+ characters) is required at startup, like the JWT key.

## Admin unlock

`POST /auth/users/{id}/unlock` (admin only) clears a lockout and the failed-login count, and writes an `auth.unlocked` audit event naming the admin. This answers the lockout denial-of-service point: a reviewer locked out by someone else's guesses does not have to wait 15 minutes.

## Second approver for weaker rules

A barcode without an expiry date (AI 17) on a product with a shelf life reports the shelf-life check as not run, and an expiry before the manufacture date is an invalid-date finding. The manufacture date (AI 11) is optional in GS1, so without it the shelf-life limit is not computed and the check does not apply.

Posting a rule version that makes the rule catch less no longer creates it: a lower severity (critical > major > minor > info), a required symbol dropped, or a market dropped. A new version of an existing rule cannot start in the past (it would change which version earlier decisions are shown under) or more than a year ahead, and a proposal approved late starts at the approval time, not at the date it was filed with. It files a row in `rule_change_proposal` (migration 0006) and returns the proposal id. A different admin or regulatory user, with a recent password re-entry, approves or rejects it at `POST /rules/proposals/{id}/decision`; approval creates the version, rejection needs a comment. A database check stops the decider from being the proposer. Keeping or raising a severity still applies at once. The audit trail has `rule.change_proposed`, `rule.change_approved` and `rule.change_rejected`.

## Soft checks and the judge

`services/soft_checks.py` runs wording checks after the hard ones. For each text element it retrieves the closest rule passages (`passages.search`), drops any that are not close enough (`passages.supported`), and asks a judge, a callable `(text, passage) -> Verdict`, whether the text breaks that passage. A violation becomes a `soft` finding that cites the passage. Soft findings are advisory: severity is capped at `minor` so they never block a review, because there is no waiver path yet for a judge's false alarm. `compliance.run(..., judge=None)` runs no soft checks, which is the default; no judge ships yet, since that needs an LLM key. Soft rule versions in force are part of the rule-base hash, so adding one makes earlier checks show as out of date.
## Release signatures (Ed25519)

`services/signing.py` signs the manifest hash. With `VERIGLYPH_SIGNING_PRIVATE_KEY` set, new releases get an Ed25519 signature and the manifest records a `key_id`; anyone with `VERIGLYPH_SIGNING_PUBLIC_KEY` can verify without being able to forge one. Without it, the shared-key HMAC is used as before, and packages already signed that way keep verifying while `VERIGLYPH_SIGNING_KEY` is set. Generate a pair with `python -m app.cli gen-signing-key`. The app starts if either kind of key is configured. The key must be kept secret and backed up: losing the private key means old packages can still be verified but no new ones signed with the same identity. The demo script generates a fresh pair on each run.

## Rules page

`/rules` lists every rule with the severity in force and its versions, and lets an administrator or regulatory user add a version. A version that lowers the severity (or drops a symbol or market) is sent as a proposal; the page shows pending proposals, and a different administrator or regulatory user approves or rejects them with the usual password re-entry. A proposer sees their own proposal but no buttons. The severity field starts at what is in force, so saving without touching it never weakens a rule by accident.
