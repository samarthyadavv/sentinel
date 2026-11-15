#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export SESSION_SECRET=browser-tests-only-secret-012345678901234567890
export DATABASE_URL=${E2E_DATABASE_URL:-postgresql+psycopg://sentinel:sentinel@localhost:5432/sentinel_e2e_test}
export REDIS_URL=${E2E_REDIS_URL:-redis://localhost:6379/14}
export BASE_URL=http://127.0.0.1:9100 AI_MODE=mock
export OIDC_METADATA_URL=http://127.0.0.1:9101/.well-known/openid-configuration
export OIDC_CLIENT_ID=browser-test OIDC_CLIENT_SECRET=test-only
[[ "$DATABASE_URL" == *"_e2e_test" ]] || { echo 'Use an isolated database ending in _e2e_test'; exit 1; }
python - <<'PYPORT'
import socket
for port in (9100,9101):
    with socket.socket() as sock:
        try:sock.bind(('127.0.0.1',port))
        except OSError:raise SystemExit(f'Test port {port} is occupied; stop the old test services first')
PYPORT
cd backend
uv run alembic upgrade head
uv run uvicorn tests.oidc_server:app --host 127.0.0.1 --port 9101 --no-access-log > /tmp/sentinel-test-oidc.log 2>&1 & oidc_pid=$!
uv run uvicorn app.main:app --host 127.0.0.1 --port 9100 --no-access-log > /tmp/sentinel-test-web.log 2>&1 & web_pid=$!
uv run rq worker --with-scheduler --url "$REDIS_URL" ingest > /tmp/sentinel-test-worker.log 2>&1 & worker_pid=$!
trap 'kill "$oidc_pid" "$web_pid" "$worker_pid" 2>/dev/null || true' EXIT
uv run python - <<'PY'
import time,urllib.request
for url in ['http://127.0.0.1:9101/.well-known/openid-configuration','http://127.0.0.1:9100/ready']:
    for i in range(40):
        try:urllib.request.urlopen(url);break
        except Exception:time.sleep(.25)
    else:raise SystemExit('Test services not ready')
PY
cd ../frontend
npx playwright test
