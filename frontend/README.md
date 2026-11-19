# Veriglyph reviewer UI

React, TypeScript and Vite. It talks to the FastAPI backend and holds no business rules: impact, checks, separation of
duties and the release gate all live on the server. Styling follows `docs/DESIGN_SYSTEM.md` (tokens as CSS variables).

## Run it

From the repo root, with a Postgres 16 + pgvector database:

    export VERIGLYPH_DATABASE_URL=postgresql+psycopg://veriglyph:veriglyph@127.0.0.1:5432/veriglyph
    scripts/demo/run_demo.sh

The script migrates, loads the 13,230-label synthetic set on first run, adds the hard-check rules, sets a demo password
for the five demo accounts, and starts the API (8000) and this UI (5173). The login page lists the demo accounts
only when `VITE_DEMO=1`. Set `VERIGLYPH_API` to point the dev proxy at another API.

## Scripts

    npm run dev | typecheck | test | build

## What is where

- `src/pages`: Login, Work (home: queue per role), Inbox (all changes), ChangeDetail (pipeline, agent cards, label field, impact table), Review (with the full check list), Release, Audit.
- `src/components`: LabelField (canvas, one dot per label), DiffView, FindingCard, SignDialog, PipelineRail, Shell.
- `src/lib/format.ts`: `canonicalJson` and `sha256Hex` match the server's hashing, so the release page can re-hash the
  manifest in the browser and compare it with the stored hash.

## Choices worth knowing

- A finding always shows its citation. A clause marked `TODO(verify)` is shown as "source clause not yet verified".
- Signing asks for the password again (`/auth/reauth`), then posts the decision. The sealed receipt shows the audit entry
  number and hash.
- The token lives in memory and `sessionStorage`; there are no refresh tokens yet.
