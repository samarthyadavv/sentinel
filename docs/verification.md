# Verification record

Verified locally during implementation, 16 November 2026 (Asia/Kolkata).

| Check | Result |
|---|---|
| Backend security/integration tests against PostgreSQL 16 + pgvector and Redis 7 | 13 passed |
| Playwright Chromium browser flow | 1 passed |
| Mock retrieval evaluation | 3/3 passed; not a real-model quality benchmark |
| TypeScript check and Vite production build | Passed |
| Fresh initial Alembic migration | Passed |
| Alembic schema comparison against application metadata | No upgrade operations detected |
| Python dependency lock consistency | Passed |
| Docker Compose configuration | Valid |
| Railway web and worker TOML | Valid syntax |
| Desktop and mobile screenshots | Inspected; mobile browser test checks no horizontal overflow at 390 px |
| Docker image build | Blocked during base image extraction by host disk exhaustion |
| Railway live deployment | Not performed: no authenticated Railway account/project connection |
| Real AI-provider calls | Not performed: mock provider used, no provider secret configured |
| External production identity provider | Not configured; browser test used a disposable, signed-token OIDC issuer |

The browser test exercised OIDC authorization-code sign-in and signature validation, workspace creation, upload, actual RQ ingestion, cited answer, document deletion, API key creation, and revocation. No authentication bypass is present in the application.

Backend tests cover unauthenticated access, cross-workspace list/get/query/delete rejection, scoped/expired/revoked API keys, CSRF and Origin checks, concurrent budget reservations, retry rollback and idempotence, malicious document text without execution authority, upload validation, citation rejection, interrupted-response accounting, rate/concurrency enforcement, and failing closed when Redis is unavailable.

Two non-failing library deprecation warnings occurred for the httpx compatibility paths in Authlib and Starlette. Dependencies are locked. No real-provider performance or penetration-testing claim is made.

Screenshots from the browser workflow are under `frontend/test-results/` after a successful run. They contain only synthetic test data.
