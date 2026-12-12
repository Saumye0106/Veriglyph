# Veriglyph

Change-driven compliance for medical device labels, with an audit trail you can verify.

A supplier changes a product field or a regulation is revised. One change can reach hundreds of labels across markets,
languages and packaging levels. Veriglyph finds every label the change touches, checks the corrected drafts against
cited rules, puts a named reviewer between the checks and release, and writes every step into a hash-chained audit
log. Nothing is released without a signed human approval.

It started as an entry for Tata Elxsi TELIPORT Season 4, Case Study 4 (end-to-end medical device labeling
automation management) and is now developed as a project of its own. All data in this repository is synthetic.

## How it works

```
change received → impact → drafts → checks → review → release
```

1. **Impact (Agent 1).** A deterministic SQL pass follows the links from the changed field or text to every label
   element that uses it. Each result keeps its reason. No model is involved, so the list is repeatable.
2. **Drafts.** The labeling engineer prepares new drafts for the affected labels, in bulk.
3. **Checks (Agent 2).** Ten hard checks run on every draft: GTIN check digit and variant, barcode structure, printed
   UDI against barcode data, dates, expiry against shelf life, required symbols, approved wording, storage range and
   claims against the product master. A check that cannot run (missing input) is reported, never skipped. Every finding carries a citation. A clause nobody has verified against the source
   standard is marked `TODO(verify)` and shown as "source clause not yet verified"; nothing is invented.
4. **Fix path.** For findings where the right value follows from data, the system proposes the exact correction and
   the engineer applies it. Dates and barcode structure stay manual.
5. **Review.** A reviewer sees the diff, the reasons and the findings for each label, then approves or rejects. Signing
   needs the password again. An author cannot approve their own draft; the database enforces it.
6. **Release.** Approved labels are sealed into one package with a content hash and a signature. The release page
   re-hashes the manifest in your browser and compares it with the stored hash, next to the server's own checks.
7. **Audit.** Every event is an entry whose hash covers the one before it. Change a past entry and every later hash
   stops matching. The audit page can verify the whole chain.

## What is here

| Path | What |
|---|---|
| `backend/` | FastAPI API, agents, rule catalog, services, Alembic migrations, tests |
| `frontend/` | Reviewer UI: React, TypeScript, Vite, Tailwind |
| `scripts/data/` | Builds the synthetic dataset from public reference data |
| `scripts/demo/run_demo.sh` | One command to a running demo |
| `data/` | Reference files and the synthetic label set (see `data/README.md`) |
| `infra/` | `docker-compose.yml` for Postgres 16 with pgvector |
| `docs/` | Product requirements, architecture, database, security, testing, design system |

Start with [docs/PRD.md](docs/PRD.md) for what and why, then [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Rules for
anyone changing the code, human or AI, are in [AGENTS.md](AGENTS.md).

## Run the demo

You need Docker, Python 3.12 and Node 22. With `make`, it is two commands:

```bash
make setup     # Postgres, dependencies, synthetic data
make demo      # migrate, seed, start the API and the UI
```

The same steps by hand:

```bash
docker compose -f infra/docker-compose.yml up -d
pip install -r backend/requirements-dev.txt
python -I scripts/data/generate_large.py . --families 100 --seed 777 --events 1000 --recalls data/eval/recall_patterns.json
(cd frontend && npm ci)

export VERIGLYPH_DATABASE_URL=postgresql+psycopg://veriglyph:veriglyph@127.0.0.1:5432/veriglyph
scripts/demo/run_demo.sh
```

The script migrates the database, loads about 13,000 synthetic labels on the first run, adds the check rules, sets a
demo password for five accounts, and starts the API on port 8000 and the UI on port 5173. Open
<http://127.0.0.1:5173>. The login page lists the accounts (labeling engineer, QA reviewer, regulatory, auditor,
admin). The demo password is for local, seeded data only.

A good first run: sign in as the regulatory user, open a change, find the affected labels, switch to the labeling
engineer and prepare drafts, fix any blocked draft, open the review, then sign in as the QA reviewer to approve, and as
the regulatory user to release and verify.

## Hosting the front end

`npm run build` in `frontend/` produces a static site. `public/_redirects` (Netlify, Cloudflare Pages) and `vercel.json` (Vercel) send every path to `index.html`, so `/welcome` and deep links survive a refresh. The landing page needs nothing else. Signing in needs the API: the UI calls `/api/v1` on its own origin, so the host must forward `/api/*` to wherever the backend runs (a rewrite rule on the host, as the dev server's proxy does locally). The backend needs PostgreSQL 16 with pgvector. The hosted demo setup (Vercel for the website, Render for the API and database, all free plans) is described in [docs/DEPLOY.md](docs/DEPLOY.md).

## Tests

```bash
cd backend
export VERIGLYPH_TEST_ADMIN_URL=postgresql+psycopg://veriglyph:veriglyph@127.0.0.1:5432/postgres
python -m pytest -q          # needs the large synthetic set from the step above (or run `make test`)

cd ../frontend
npm run typecheck && npm test && npm run build
```

CI runs both on every push. The database tests score Agent 1's impact lists against hidden answer keys on the large set
and check that the append-only and separation-of-duties guards hold.

## Status

Working:

- change intake and impact analysis, with a "Your work" queue per role and a view of what each agent did
- bulk drafts, the ten hard checks, the fix path and bulk fix
- review and signing, release with verification, and the hash-chained audit log
- a per-label trace and a JSON/PDF export that carries the audit events
- the rule base through the API: new versions inherit what they leave out, and lowering a severity or narrowing a rule needs a second
  person's approval
- login lockout with an admin unlock, and throttling of guesses at unknown emails
- a public landing page at `/welcome` that explains the product in plain words, with plain-language wording and tap-to-explain terms across the app
- a Rules page for the rule base, with versions and second-person approval of weaker rules
- soft (wording) checks behind a pluggable judge, off until a judge is configured
- an evaluation harness that scores impact analysis and the hard checks (`docs/EVALUATION.md`)

Not built yet: a real judge for the soft checks (an LLM pass for wording problems the hard rules cannot catch), reading
labels from PDF files, the market-addition change type, refresh tokens, finding waivers, relinking after text edits,
and runs on real GUDID files. Release packages are signed with Ed25519 when a private key is set (otherwise a
shared-key HMAC); either reveals tampering, neither is a qualified electronic signature. The evaluation scores use
seeded synthetic defects plus a hand-written messy-case test, so they show the checks work, not how they would do on
real labels.
See [docs/SECURITY.md](docs/SECURITY.md) and [docs/CODE_REVIEW.md](docs/CODE_REVIEW.md) for the known gaps.

## Contributing and licence

See [CONTRIBUTING.md](CONTRIBUTING.md) for how to run, test and propose a change. Veriglyph is released under the [MIT licence](LICENSE.md).

## Team

Vineet Sahoo (lead), Pallem Venkata Panendar Reddy, Saumye Singh.
