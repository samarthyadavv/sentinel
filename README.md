# Sentinel

Ask a question about a document and expand the citation to check the exact passage behind the answer.

[Watch the 25-second walkthrough](https://github.com/samarthyadavv/sentinel/blob/main/docs/demo.mp4) · [Architecture](docs/architecture.md) · [CI runs](https://github.com/samarthyadavv/sentinel/actions/workflows/ci.yml) · [Changelog](CHANGELOG.md)

[![Sentinel with synthetic data from the browser test](docs/workflow.png)](docs/demo.mp4)

The walkthrough uses five screens from a local Chromium test with mock data.

## Local verification · 16 December 2026

18 tests passed on PostgreSQL 16 with pgvector and Redis. Statement coverage was 74%. All three mock retrieval checks passed. The production frontend build and Chromium workflow passed.

Mock embedding of a 128-word input took **517.78 µs** per call. This measures one Python function on an Apple M2 running Python 3.13.1. The figure is the median of seven batches of 1,000 calls and excludes network and database time. Reproduce it from `backend` with `uv run python ../scripts/benchmark.py`.

**Status:** portfolio implementation, not a security certification. Mock AI mode is functional without an AI API key; sign-in always requires OIDC. No production auth bypass or default accounts are included.

## Run locally

Requires Docker Compose and an OIDC web application (for example Auth0, Keycloak, or an equivalent standards-compliant provider).

```bash
cp .env.example .env
openssl rand -hex 32
# Put the generated value in SESSION_SECRET and configure the three OIDC values.
# Register http://localhost:8000/api/auth/callback as an allowed callback.
docker compose up --build
```

Open http://localhost:8000. Sign in with an identity whose email is verified, create a workspace, upload a PDF/Markdown/text file, and wait for `ready`. Ask a question containing terms from the document. Expand a citation to inspect the evidence. Settings provides API keys, members, and a lifetime chat-token budget. A user must sign in before an admin can add their verified email to a workspace.

Local database credentials in Compose are development-only. The database and Redis have no host port exposure. Set `AI_MODE=openai` and `OPENAI_API_KEY` for real embeddings and streamed answers. Model names are server configuration. **Do not switch embedding mode/model on an existing library:** delete and re-upload its documents first.

## Architecture

```mermaid
flowchart LR
  B[Browser] -->|Same origin / signed HttpOnly cookie + CSRF| A[FastAPI]
  I[OIDC provider] -->|Validated ID token| A
  K[API client] -->|Scoped bearer key| A
  A -->|Membership-constrained queries| P[(PostgreSQL + pgvector)]
  A -->|Rate limit / concurrency / queue| R[(Redis)]
  R --> W[RQ worker]
  W --> P
  W -->|Embeddings| M[Fixed AI provider]
  A -->|Authorized passages / no tools| M
```

Documents are limited to 2 MB / 100 PDF pages / 200,000 extracted characters. The original file is not retained. Extracted text is stored privately in PostgreSQL, so no public file URLs or object-storage bucket are required. Chunks cascade-delete with their document.

See [architecture decisions](docs/architecture.md), [threat model](docs/threat-model.md), [operations](docs/runbook.md), and [Railway deployment](docs/railway.md).

## Development

```bash
cd backend
uv sync --frozen
# Set SESSION_SECRET, DATABASE_URL and REDIS_URL in the process environment.
uv run alembic upgrade head
uv run uvicorn app.main:app --host 127.0.0.1 --port 9100 --no-access-log
# In another terminal, from backend/:
uv run rq worker --with-scheduler --url "$REDIS_URL" ingest
# Frontend build (served by FastAPI):
cd ../frontend
npm ci
npm run build
```

`BASE_URL` must match the origin exactly. For Vite hot reload, configure its proxy and use a matching same-origin auth setup; the normal documented workflow serves the built frontend from FastAPI.

## Tests

Backend integration tests require a **dedicated database ending in `_test` and Redis database 15**. They reset both; never point them at live data.

```bash
cd backend
DATABASE_URL=postgresql+psycopg://sentinel:sentinel@localhost:5432/sentinel_test \
REDIS_URL=redis://localhost:6379/15 uv run pytest -q
cd ../frontend
npm ci
npm run build
npx playwright install chromium
# From the repository root, with a local PostgreSQL/Redis available:
bash scripts/e2e.sh
```

The E2E runner uses a disposable, loopback-only OIDC issuer and a separate database ending in `_e2e_test`. It performs a real authorization-code redirect and signed ID-token validation, then upload → actual RQ worker → retrieval → citation → deletion. It also creates and revokes an API key. The issuer is test code, not part of the production image.

Machine-readable OpenAPI documentation: `/api/docs` (redirects to `/api/openapi.json`; no external Swagger scripts). Liveness: `/health`; readiness: `/ready` checks PostgreSQL, schema, pgvector, and Redis.

## API example

Use an admin-created key with `read`, `write`, and/or `ask` scope. Keep it in a process environment variable; never put it in browser storage.

```bash
curl -H "Authorization: Bearer $SENTINEL_API_KEY" "$SENTINEL_URL/api/me"
curl -N -H "Authorization: Bearer $SENTINEL_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"question":"What does the security policy require?"}' \
  "$SENTINEL_URL/api/w/$WORKSPACE_ID/ask"
```

The answer endpoint streams newline-delimited JSON events: `delta`, `sources`, `replace`, `error`, and `done`. Citations are withheld until number validation completes. Clients must honor `replace`, since provisional streamed output may contain invalid citation numbers. Citation validation proves source membership, **not that a claim is supported**.

## Deliberate limits

- Authorization is at workspace level: members may access all documents in their workspace. No per-document ACLs.
- Budget is a lifetime **chat-token** limit, not a currency estimate. Embedding calls are excluded; use provider-side spend caps. Mock calls reconcile to zero. Failed/cancelled requests keep reservations rather than undercount uncertain provider usage.
- Admission reserves 32,768 tokens per request. This is conservative for the bounded question, four passages, fixed system instruction, and 700-token output. A remaining budget below that cannot admit a new request.
- Redis serializes one answer per workspace and allows 20 attempts per minute. It fails closed. A 300-second lease survives the bounded request lifetime; a process crash can temporarily block the workspace until expiry.
- Queue publication and the database commit are not transactional. A process crash between them can leave a queued document stuck; use the runbook recovery procedure. A transactional outbox is the next reliability improvement.
- PDF parsing has page/text/file caps but is not sandboxed. For untrusted public uploads, move parsing to a resource-limited isolated service before opening registration broadly.
- Logs include generated request IDs and timing. No OpenTelemetry exporter is configured. Audit records are mutable by database administrators.
- No malware scanning, SSO administration UI, billing, workspace deletion, or member removal flow in this version.
- No production provider, Railway deployment, or external identity tenant is assumed to have been verified merely because local tests pass.

## Earlier verification record

See [verification record](docs/verification.md): 13 backend tests, 1 browser workflow, and 3 mock retrieval checks passed. Frontend build and a fresh migration passed. The Docker image build was blocked by the implementation host's disk capacity; no Railway deployment or real-provider verification is claimed.

## Oracle Cloud VM

For a single-VM deployment with automatic HTTPS and private database ports, see [Oracle deployment](docs/oracle.md). Use `compose.production.yaml`, not the development Compose configuration. The setup requires a VM, a working DNS hostname, and OIDC credentials; it does not provision or incur cloud resources automatically.
