<div align="center">
  <img src="docs/images/logo.svg" alt="Veriglyph logo" width="96" height="96">
  <h1>Veriglyph</h1>
  <p><strong>One detail changes. Every label follows.</strong><br>Change-driven compliance for medical device labels: software finds and checks them, a person signs each one.</p>
  <p>
    <img alt="Node.js 22" src="https://img.shields.io/badge/Node.js-22-0B0B0C">
    <img alt="React 19" src="https://img.shields.io/badge/React-19-0B0B0C">
    <img alt="Python 3.12" src="https://img.shields.io/badge/Python-3.12-0B0B0C">
    <img alt="FastAPI" src="https://img.shields.io/badge/API-FastAPI-0B0B0C">
    <img alt="PostgreSQL 16 with pgvector" src="https://img.shields.io/badge/PostgreSQL-16_+_pgvector-0B0B0C">
    <a href="https://github.com/Saumye0106/Veriglyph/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/Saumye0106/Veriglyph/actions/workflows/ci.yml/badge.svg?branch=main"></a>
    <a href="LICENSE.md"><img alt="MIT licence" src="https://img.shields.io/badge/licence-MIT-1F6FB5"></a>
  </p>
  <p>
    <a href="https://veriglyph.vercel.app">Live demo</a> |
    <a href="#features">Features</a> |
    <a href="#run-it-on-your-computer">Run it</a> |
    <a href="#put-it-online">Put it online</a> |
    <a href="docs/TESTING.md">Testing</a>
  </p>
</div>

![The front page: "One detail changes. Every label follows." beside a wall of labels, on a dark background](docs/images/landing.webp)

> **This is a demo.** All product, label and change data is synthetic. Nothing here is legal or regulatory advice, and the release signature is not a qualified electronic signature.

## Why Veriglyph

A supplier changes a product field, or a regulation is revised. That one change can reach hundreds of labels across markets, languages and packaging levels, and a missed one ends up on a real box. Veriglyph handles the change from start to finish:

- It finds the labels linked to the change and gives the reason for each one.
- It checks every corrected draft against fixed rules, and each finding carries a citation.
- Nothing is released without a signed approval from a named person who did not write the draft.
- Every step goes into a hash-chained audit log, so an edited entry shows.

## Try it

Open the [live demo](https://veriglyph.vercel.app) and choose **Try the demo**. The sign-in page fills in the account for the role you pick. The free server sleeps when unused, so the first sign-in can take about a minute.

| Email | Role | What they do |
|---|---|---|
| `labeling_engineer@example.invalid` | Labeling engineer | Prepares and fixes drafts |
| `qa_reviewer@example.invalid` | QA reviewer | Approves or rejects |
| `regulatory@example.invalid` | Regulatory affairs | Approves or rejects, releases the package |
| `auditor@example.invalid` | Auditor | Reads the record |
| `admin@example.invalid` | Admin | Manages rules, unlocks accounts |

The password for all five is `veriglyph-demo-2026`. It is public, so never put real data behind it.

A good first run: as regulatory, open a change and find the affected labels. As the labeling engineer, prepare the drafts, fix any that are blocked and open the review. As the QA reviewer, approve. Then, as regulatory, release the package and verify it.

## Screenshots

These show the real app, filled with synthetic data.

| Change | Review |
|---|---|
| ![A change with its six steps, and the 30 of 13,230 labels it affects](docs/images/change.webp) | ![A label in review: why it is affected, its check results, and the approve and reject buttons](docs/images/review.webp) |
| **Release** | **Audit trail** |
| ![A released package whose stored hash matches the one worked out in the browser](docs/images/release.webp) | ![Audit entries, each with its own hash and the hash of the entry before it](docs/images/audit.webp) |

<p align="center">
  <img src="docs/images/phone-landing.webp" alt="The front page on a phone" width="30%">
  <img src="docs/images/phone-work.webp" alt="Your work on a phone" width="30%">
  <img src="docs/images/phone-release.webp" alt="A release package on a phone" width="30%">
</p>

## Features

```mermaid
flowchart LR
  A[Change received] --> B[Affected labels found]
  B --> C[Drafts prepared]
  C --> D[Ten checks run]
  D --> E[A person signs]
  E --> F[Package released]
```

| Area | What you get |
|---|---|
| **Your work** | A queue for each role, with the most urgent item first |
| **Impact (Agent 1)** | A SQL pass from the changed field or text to every label element linked to it. No model is involved, so the same change gives the same list |
| **Drafts and fixes** | Drafts prepared in bulk. Where the right value follows from the data, the system proposes the exact correction. Dates and barcode structure are fixed by hand |
| **Checks (Agent 2)** | Ten hard checks on every draft. A check that cannot run is reported, never skipped |
| **Review** | The diff, the reasons and the findings for each label, then approve or reject with your password |
| **Release** | Approved labels sealed into one package with a content hash and a signature. Your browser re-hashes it and compares |
| **Audit trail** | Every event, each hash covering the one before it, and a button that verifies the whole chain |
| **Trace** | Where each element of a label came from, with JSON and PDF export |
| **Rules** | The rule base with its versions. Lowering a severity or narrowing a rule needs a second person's approval |

### What the checks look for

The checks are plain code in [`hard_checks.py`](backend/app/rules/hard_checks.py), not a model. An open critical or major finding blocks the release.

| Check | Severity |
|---|---|
| The GTIN check digit is valid | Critical |
| The GTIN belongs to this variant and packaging level | Critical |
| The barcode's application identifiers are well formed | Critical |
| The printed UDI text matches the barcode data | Critical |
| Barcode dates are real calendar dates | Critical |
| The expiry is within the validated shelf life | Critical |
| Claims agree with the product master | Critical |
| All required symbols are present | Major |
| The wording is the current approved text | Major |
| The storage range agrees with the product master | Major |

A clause nobody has verified against the source standard is marked `TODO(verify)` and shown as "source clause not yet verified". Nothing is invented.

### Not built yet

- A judge for the soft checks, meaning wording problems the hard rules cannot catch. The code is there, but stays off until a judge is configured.
- Reading labels from PDF files.
- Adding a market as a type of change.
- Refresh tokens, finding waivers, and relinking after text edits.
- Runs on real GUDID files.

Known gaps are listed in [docs/SECURITY.md](docs/SECURITY.md) and [docs/CODE_REVIEW.md](docs/CODE_REVIEW.md).

## Built with

| Part | Tools |
|---|---|
| Screens | React 19, TypeScript, Vite, Tailwind CSS, TanStack Query, Radix UI, Lenis |
| Server | Python, FastAPI, Pydantic, Uvicorn |
| Database | PostgreSQL 16 with pgvector, SQLAlchemy, Alembic |
| Signing and export | Argon2id, JWT, Ed25519, ReportLab (PDF) |
| Tests | pytest, Vitest, Ruff, mypy, on every push and pull request |

```mermaid
flowchart LR
  B[Browser] -->|pages| V[Vercel]
  B -->|"/api"| V
  V -->|"/api, forwarded"| F[Render: FastAPI]
  F --> D[(PostgreSQL 16 + pgvector)]
```

## Run it on your computer

You need Docker, Python 3.12, [Node.js 22](https://nodejs.org) and the `psql` client. With `make`, it is two commands:

```sh
make setup     # Postgres, dependencies, synthetic data
make demo      # migrate, seed, start the API and the screens
```

<details>
<summary><strong>The same steps by hand</strong></summary>

```sh
docker compose -f infra/docker-compose.yml up -d
pip install -r backend/requirements-dev.txt
python -I scripts/data/generate_large.py . --families 100 --seed 777 --events 1000 --recalls data/eval/recall_patterns.json
(cd frontend && npm ci)

export VERIGLYPH_DATABASE_URL=postgresql+psycopg://veriglyph:veriglyph@127.0.0.1:5432/veriglyph
scripts/demo/run_demo.sh
```

</details>

Then open <http://localhost:5173>. The first run loads 13,230 synthetic labels. The script also adds the check rules, sets the demo password for the five accounts, and starts the API on port 8000.

## Settings

`make demo` sets everything it needs. The API reads these when you run it yourself.

<details>
<summary><strong>All settings</strong></summary>

| Setting | What it does | Default |
|---|---|---|
| `VERIGLYPH_DATABASE_URL` | API: your database, as `postgresql+psycopg://...` | required |
| `VERIGLYPH_JWT_KEY` | API: signs sessions. A random string of at least 32 characters | required; the demo script makes one |
| `VERIGLYPH_SIGNING_PRIVATE_KEY` | API: Ed25519 key that signs release packages. Make one with `python -m app.cli gen-signing-key` in `backend/` | this or the next one is required |
| `VERIGLYPH_SIGNING_KEY` | API: shared HMAC key of at least 32 characters, used when there is no private key | this or the one above is required |
| `VERIGLYPH_SIGNING_PUBLIC_KEY` | API: Ed25519 public key, to verify packages without being able to sign them | unset |
| `VERIGLYPH_ACCESS_TOKEN_MINUTES` | API: how long a sign-in lasts | `15` |
| `VERIGLYPH_REAUTH_WINDOW_MINUTES` | API: how long a password check counts for signing | `5` |
| `VERIGLYPH_DEMO_PASSWORD` | Demo and deploy scripts: password for the five demo accounts | `veriglyph-demo-2026` |
| `VERIGLYPH_API` | Frontend dev server: where to forward `/api` | `http://127.0.0.1:8000` |
| `VITE_DEMO` | Frontend, at build time: `1` lists the demo accounts on the sign-in page | off |
| `VITE_DEMO_PASSWORD` | Frontend, at build time: the password the demo sign-in fills in | unset |
| `VERIGLYPH_TEST_ADMIN_URL` | Tests: a Postgres login that can create databases. Without it, the database tests are skipped | unset |

</details>

## Put it online

The screens run on Vercel, and the API and its database on Render. Both have free plans.

1. **Render:** choose New, Blueprint, and pick this repository. [`render.yaml`](render.yaml) creates the database and the API, and generates the keys.
2. **Vercel:** import the repository with root directory `frontend`. For a public demo, set `VITE_DEMO=1` and `VITE_DEMO_PASSWORD=veriglyph-demo-2026`.
3. **Connect them:** in [`frontend/vercel.json`](frontend/vercel.json), change the `onrender.com` address to yours.
4. **Check:** `/api/v1/health` on your Vercel address should return `{"status":"ok"}`.

Render's free database expires 30 days after it is created. [docs/DEPLOY.md](docs/DEPLOY.md) covers that and the other free-plan limits.

## Tests

```sh
make test      # backend and frontend tests
make lint      # Ruff, mypy and the frontend type check
```

The backend tests need the database and the synthetic data from `make setup`. [docs/TESTING.md](docs/TESTING.md) describes the test plan.

### What has been measured

| Measure | Result |
|---|---|
| Seeded defects caught by the hard checks | 1,327 of 1,327 |
| False alarms on 5,000 clean labels | 0 |
| Affected labels found | 98.1% of all, 100% of those with a link to follow |
| Time to list the affected labels | 25 ms per change, on average |

These scores use defects that this project's own generator made to match the checks, plus a hand-written set of messy cases. They show the checks work, not how they would do on real labels. [docs/EVALUATION.md](docs/EVALUATION.md) has the full results and their limits.

## How sign-in and approval work

- Passwords are stored as Argon2id hashes. Five failed attempts lock an account for 15 minutes, and an admin can unlock it sooner.
- Approving, rejecting or releasing asks for your password again.
- The author of a draft cannot approve it. The database enforces this as well as the API.
- The software never approves or releases anything.
- The audit log is append-only. Change a past entry and every later hash stops matching.
- Releases are signed with Ed25519 when a private key is set, otherwise with a shared key. Either one reveals tampering.

The API describes itself at `http://localhost:8000/docs`.

## Where things are

| Folder | What's in it |
|---|---|
| `backend/app` | The API: routes, agents, rules, services, database models |
| `backend/alembic` | Database changes, in order |
| `backend/tests` | API, database and rule tests |
| `frontend/src/pages` | The app: one file for each screen |
| `frontend/src/components`, `frontend/src/lib` | Shared pieces, sign-in, queries and helpers |
| `data` | Reference files, rules and the synthetic label set ([data/README.md](data/README.md)) |
| `scripts` | Data generator, demo, deploy and evaluation scripts |
| `infra` | Docker Compose file for the local database |
| `docs` | Product, architecture, database, security and design notes, and the images on this page |

Start with [docs/PRD.md](docs/PRD.md) for what it does and why, then [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Contributing

[CONTRIBUTING.md](CONTRIBUTING.md) explains how to run, test and propose a change. [AGENTS.md](AGENTS.md) holds the rules for anyone changing the code, human or AI.

## Team

Vineet Sahoo (lead), Pallem Venkata Panendar Reddy and Saumye Singh.

Veriglyph started as an entry for Tata Elxsi TELIPORT Season 4, Case Study 4 (end-to-end medical device labeling automation management), and is now developed as a project of its own.

## Licence

[MIT](LICENSE.md).
