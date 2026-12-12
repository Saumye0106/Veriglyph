# Hosting the demo

The website runs on Vercel and the API plus its database run on Render, all on free plans. Everything in the demo is fictional data.

```
browser ──▶ Vercel (static website) ──/api/*──▶ Render web service (Docker) ──▶ Render Postgres 16 + pgvector
```

## What is where

| Part | Host | Defined in |
|---|---|---|
| Website (React build) | Vercel, project root `frontend` | `frontend/vercel.json` |
| API | Render web service, Docker | `Dockerfile`, `render.yaml` |
| Database | Render Postgres 16 (pgvector is enabled by the first migration) | `render.yaml` |

`frontend/vercel.json` forwards `/api/*` to the API, so the browser only ever talks to one address and no CORS setup is needed. If the API's address changes, edit the `destination` there.

## What the API does on every start (`scripts/deploy/start.sh`)

1. Runs the database migrations.
2. Loads the fictional demo data (about 5,400 labels) if the database is empty. The data is generated while the image is built.
3. Adds any missing hard-check rules.
4. Sets the five demo sign-ins (`admin`, `regulatory`, `labeling_engineer`, `qa_reviewer`, `auditor` at `@example.invalid`) to `VERIGLYPH_DEMO_PASSWORD`, default `veriglyph-demo-2026`. It is the same public demo password as in local development, so never put real data here.
5. Starts the server.

## Secrets

`render.yaml` makes Render generate `VERIGLYPH_JWT_KEY` and `VERIGLYPH_SIGNING_KEY` and wires the database address in. Nothing secret is stored in the repository. Release signatures made with the generated signing key stay valid only while that key is kept. For a stronger setup, set `VERIGLYPH_SIGNING_PRIVATE_KEY` and `VERIGLYPH_SIGNING_PUBLIC_KEY` (run `python -m app.cli gen-signing-key`) in the Render dashboard.

## Free-plan limits (checked on Render's docs, December 2026)

- The API sleeps after 15 minutes without visitors; the first visit afterwards waits about a minute.
- The free database holds 1 GB (the demo uses about 45 MB), has no backups, and **expires 30 days after creation**, with a 14-day grace period. When it expires, create a new database and redeploy; the demo data comes back by itself.
- Render allows 750 free instance hours a month per workspace.

## Putting it up again from scratch

1. Render: New, Blueprint, pick this repository. It creates the database and the API.
2. Vercel: import the repository with root directory `frontend`. Add the build variables `VITE_DEMO=1` and `VITE_DEMO_PASSWORD=veriglyph-demo-2026` (they fill in the demo sign-in).
3. Check `/api/v1/health` on the website's address returns `{"status":"ok"}`.
