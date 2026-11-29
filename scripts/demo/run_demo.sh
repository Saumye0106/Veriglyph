#!/usr/bin/env bash
# One command to a running demo: migrate, load the large synthetic set (first run only), add the hard-check rules,
# give the five demo users a password, then start the API (8000) and the UI (5173).
#
#   export VERIGLYPH_DATABASE_URL=postgresql+psycopg://veriglyph:veriglyph@127.0.0.1:5432/veriglyph   # e.g. from infra/docker-compose.yml
#   scripts/demo/run_demo.sh
#
# Demo only: the password below is for local use on seeded synthetic data. Never reuse it anywhere real.
set -euo pipefail
cd "$(dirname "$0")/../.."
: "${VERIGLYPH_DATABASE_URL:?set VERIGLYPH_DATABASE_URL}"
export VERIGLYPH_JWT_KEY="${VERIGLYPH_JWT_KEY:-$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')}"
export VERIGLYPH_SIGNING_KEY="${VERIGLYPH_SIGNING_KEY:-$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')}"
if [ -z "${VERIGLYPH_SIGNING_PRIVATE_KEY:-}" ]; then
  eval "export $(cd backend && python3 -m app.cli gen-signing-key | grep PRIVATE)"      # a fresh Ed25519 key for this run
fi
DEMO_PASSWORD="${VERIGLYPH_DEMO_PASSWORD:-veriglyph-demo-2026}"

cd backend
python3 -m alembic upgrade head
if [ "$(psql "${VERIGLYPH_DATABASE_URL/+psycopg/}" -Atc 'select count(*) from label' 2>/dev/null || echo 0)" = "0" ]; then
  python3 -m app.db.seed ../data/synthetic/large
fi
python3 -m app.cli sync-rules
for role in admin regulatory labeling_engineer qa_reviewer auditor; do
  VERIGLYPH_NEW_PASSWORD="$DEMO_PASSWORD" python3 -m app.cli set-password "$role@example.invalid"
done

python3 -m uvicorn app.main:app_from_env --factory --port 8000 &
API_PID=$!
trap 'kill $API_PID 2>/dev/null' EXIT
cd ../frontend
[ -d node_modules ] || npm install
echo "Sign in at http://localhost:5173 with any role (for example regulatory@example.invalid) and password: $DEMO_PASSWORD"
VITE_DEMO=1 VITE_DEMO_PASSWORD="$DEMO_PASSWORD" npm run dev
