# Incident runbook

## Provider failure
Check readiness separately from provider availability. Examine answer.failed/interrupted events and request IDs without copying prompts into logs. Verify provider account status and configured model. Avoid repeated retries of ambiguous paid requests. The gateway retains reservations on interruption; inspect provider usage before an administrator raises the lifetime budget. No automatic refund is claimed.

## Leaked API key
Revoke the key from Settings using an admin session. Confirm subsequent requests receive 403. Create a replacement with the minimum scopes; update the consuming application. Review recent workspace audit events. If the provider secret leaked, rotate it at the provider and update both Railway services.

## Exhausted budget
Check current usage and provider usage. Determine whether retained reservations followed failed requests. Raise the budget only after review; the system has no automatic monthly resets. Embedding usage is excluded and must be checked at the provider.

## Failed or stuck ingestion
For failed documents, inspect worker health and provider access; use Retry in Documents. For queued documents stuck after a web crash, first confirm no matching active/scheduled RQ job exists. An operator may enqueue `app.jobs.ingest(document_id)` from a trusted backend shell. Ingestion is idempotent and serializes duplicate jobs. Never run tenant-supplied Python or SQL. Deleting and re-uploading is also possible if the user has the source file. Keep an independent worker running with the scheduler enabled.

## Identity or session incident
Disable affected accounts at the IdP and remove membership directly through a controlled operator procedure (member removal UI is not implemented). OIDC logout alone does not revoke signed app sessions. Rotate SESSION_SECRET to invalidate all app sessions, then investigate. Preserve restricted audit evidence without recording document content.

## Storage and recovery
Back up PostgreSQL including the vector extension and restore into a private staging environment before switching traffic. Redis should use persistence and noeviction. Lost queue state can be repaired by re-enqueueing documents; lost rate counters reset the current minute window. Budgets remain durable in PostgreSQL.
