# Railway deployment

No deployment is claimed until a live URL and full sign-in flow have been verified.

1. Push this repository to a Git host connected to your Railway project. Create a PostgreSQL service using `pgvector/pgvector:pg16`, mount its data directory on a Railway volume, and configure unique production credentials. A plain PostgreSQL image may not contain pgvector: check `SELECT * FROM pg_available_extensions WHERE name='vector'`. The initial migration enables it. Confirm the extension is present before accepting traffic.
2. Add Redis with private networking, persistence, and `maxmemory-policy noeviction`. Use Railway's protected/private connection URL, not a public exposed port.
3. Create a web service from the repository using `railway.toml`. It builds the multi-stage Dockerfile, runs `alembic upgrade head` as a pre-deploy command, checks `/ready`, and starts the web process bound to `$PORT`. Do not run concurrent migration deploys against the same database.
4. Create a worker service from the same repository. In its Railway settings, set the config file path to `railway.worker.toml`. It has no public domain and no HTTP health check. Run it with the scheduler so delayed retries execute.
5. Set these variables for web and worker using Railway's variable UI or authenticated tooling:
   - `DATABASE_URL`: the private PostgreSQL URL, using a Railway service reference such as `${{Postgres.DATABASE_URL}}`. The application normalizes `postgresql://` to the psycopg SQLAlchemy scheme.
   - `REDIS_URL`: private Redis URL.
   - `SESSION_SECRET`: a generated random value of at least 32 characters.
   - `ENVIRONMENT=production`.
   - `BASE_URL=https://<your-web-service-domain>` (exact origin, no trailing slash).
   - `OIDC_METADATA_URL`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET` for your web application.
   - `AI_MODE=mock` initially, or `openai` plus `OPENAI_API_KEY`.
   - Optional `CHAT_MODEL`, `EMBEDDING_MODEL` (1536-dimensional embeddings required).
6. Add `https://<domain>/api/auth/callback` to the IdP callback allowlist. Require verified email. Never point production OIDC at the loopback test issuer.
7. Verify `/health` and `/ready`, sign in, create a workspace, upload, wait for ready, ask, inspect a citation, revoke a key, and delete the document. Confirm the worker received its job and a second workspace cannot retrieve the first workspace's content.

No Railway credentials or logged-in CLI were available in the implementation environment. Deployment therefore requires connecting an authorized Railway account/project, selecting the source repository, and configuring the identity/provider secrets above. Do not paste tokens into chat or commit them.

## Rollback
Redeploy the previously verified image. This initial migration is additive. For later schema changes, use expand/contract migrations so the previous application version remains compatible. Take a backup before destructive schema changes.
