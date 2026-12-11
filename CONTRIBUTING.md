# Contributing to Veriglyph

Thanks for helping. This guide covers how to run the project, how to propose a change, and the few rules that are not up for debate.

## What you need

Docker, Python 3.12 and Node 22.

```bash
make setup    # start Postgres, install dependencies, build the synthetic data
make demo     # migrate, load data, start the API (8000) and the UI (5173)
```

`make help` lists every task. The [README](README.md) explains what the project does, and [docs/](docs/) holds the detail: [PRD](docs/PRD.md), [architecture](docs/ARCHITECTURE.md), [database](docs/DATABASE.md), [security](docs/SECURITY.md), [code style](docs/CODE_STYLE.md), [testing](docs/TESTING.md) and the [design system](docs/DESIGN_SYSTEM.md). Read the ones that match the part you are changing.

## Making a change

1. Open an issue first for anything larger than a small fix, so we can agree on the approach.
2. Branch from `main`. Use a short name such as `fix/expiry-check` or `feat/waivers`.
3. Keep the change small and focused. Do not refactor unrelated code in the same pull request.
4. Add or update tests with the change. For a rule check, add a passing case, a failing case and an edge case.
5. If behaviour changes, update the matching file in `docs/` in the same pull request.
6. Run the checks below, then open a pull request that says what changed, how you tested it, and anything left open.

Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/): `feat:`, `fix:`, `docs:`, `test:`, `refactor:`, with a scope when it helps, for example `fix(rules): reject a 29 February expiry in a non-leap year`.

## Checks before you push

```bash
make lint     # ruff, mypy and the front-end type check
make test     # backend and frontend tests
```

The backend tests need Postgres with pgvector, which `make setup` starts. Continuous integration runs the same checks, plus the evaluation set (see [docs/TESTING.md](docs/TESTING.md)). If your change touches the rules or the agents, run the evaluation and make sure no score dropped.

## Rules that do not bend

These are product guarantees. A pull request that weakens one will not be merged.

1. **A person approves, always.** No code path releases a label package without a decision from an authorised, re-authenticated reviewer who is not the author. Software never calls approval or release.
2. **Hard checks are plain code.** Symbol, UDI, GS1 and required-element checks are deterministic. Do not replace them with a model call.
3. **Every finding cites a rule.** A finding needs a rule code, a citation and evidence. If there is no citation, the finding is dropped.
4. **The affected-label list comes from the database.** A model may explain it or suggest extras (marked as suggested). It cannot remove an item.
5. **The audit trail is append-only and hash-chained.** Write to it only through `services/audit.py`, in the same transaction as the change. Never add an update or delete on `audit_event` or `decision`.
6. **Synthetic data only.** Do not add real company, patient or regulatory documents that we have no right to include.
7. **No invented regulations.** Rule content comes from the cited source. If you are unsure of a clause number, write `TODO(verify)` in the YAML and say so in the pull request. Do not guess.

Also: the application code, agents and prompts must never read `data/eval/ground_truth.json`. Only the evaluation harness may.

Ask before you change the data model in a way that needs a destructive migration, add a heavy dependency or new external service, change the audit, signature or release logic, or send data to anything other than the configured model provider.

## Writing for the screen

The interface is meant for people with no compliance or IT background. Use plain words, and keep the exact term in the docs and the code. Add new terms to `frontend/src/lib/glossary.ts` so they get a tap-to-explain note. See [docs/DESIGN_SYSTEM.md](docs/DESIGN_SYSTEM.md) for the wording rules and the visual tokens.

## Reporting a problem

Open an issue with what you did, what you expected and what happened. Do not paste secrets, keys or real data. For a security problem, use GitHub's private vulnerability reporting if it is enabled on the repository, or contact a maintainer directly instead of opening a public issue.

## Licence

By contributing you agree that your work is released under the [MIT licence](LICENSE.md).
