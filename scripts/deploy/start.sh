#!/bin/sh
# Start the hosted API: migrate, load the demo data once, add the hard-check rules, set the demo passwords, then serve.
# Safe to run on every start. Needs DATABASE_URL (or VERIGLYPH_DATABASE_URL) and VERIGLYPH_JWT_KEY; see docs/DEPLOY.md.
set -eu
cd "$(dirname "$0")/../../backend"

# Hosts hand out postgresql://...; the app wants the psycopg driver name.
URL="${VERIGLYPH_DATABASE_URL:-${DATABASE_URL:?set DATABASE_URL}}"
case "$URL" in
  postgresql+psycopg://*) ;;
  postgresql://*) URL="postgresql+psycopg://${URL#postgresql://}" ;;
  postgres://*)   URL="postgresql+psycopg://${URL#postgres://}" ;;
esac
export VERIGLYPH_DATABASE_URL="$URL"
: "${VERIGLYPH_JWT_KEY:?set VERIGLYPH_JWT_KEY (32+ random characters)}"
if [ -z "${VERIGLYPH_SIGNING_PRIVATE_KEY:-}" ] && [ -z "${VERIGLYPH_SIGNING_KEY:-}" ]; then
  echo "set VERIGLYPH_SIGNING_KEY or VERIGLYPH_SIGNING_PRIVATE_KEY" >&2; exit 1
fi

python -m alembic upgrade head

python - <<'PY'
import os, subprocess, sys
import psycopg
url = os.environ["VERIGLYPH_DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
with psycopg.connect(url) as conn:
    empty = conn.execute("select count(*) from label").fetchone()[0] == 0
if empty:
    print("empty database: loading the fictional demo data", flush=True)
    subprocess.run([sys.executable, "-m", "app.db.seed", "../data/synthetic/large"], check=True)
else:
    print("demo data already loaded", flush=True)
PY

python -m app.cli sync-rules
PASSWORD="${VERIGLYPH_DEMO_PASSWORD:-veriglyph-demo-2026}"
for role in admin regulatory labeling_engineer qa_reviewer auditor; do
  VERIGLYPH_NEW_PASSWORD="$PASSWORD" python -m app.cli set-password "$role@example.invalid"
done

exec python -m uvicorn app.main:app_from_env --factory --host 0.0.0.0 --port "${PORT:-8000}"
