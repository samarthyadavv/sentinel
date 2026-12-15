# Architecture decisions

## Same-origin application and OIDC
FastAPI serves the compiled React application. Authlib verifies authorization-code responses, signature, issuer, audience, nonce, expiry, and state through provider discovery. Verified email is required for membership invitations. Signed, HttpOnly, SameSite=Lax cookies contain the user ID and CSRF token, not provider tokens. Production requires HTTPS and Secure cookies. Mutations require a CSRF header for session users and reject a mismatched Origin. Bearer API clients use scoped hashed keys instead of cookies.

A cookie is stateless, valid for eight hours, and not individually revocable. Logout removes the browser cookie; emergency global revocation rotates SESSION_SECRET. Use server-side revocable sessions for stricter requirements. OIDC logout does not terminate the upstream identity-provider session.

## PostgreSQL and application authorization
Membership comes from the database on each request. Keys are constrained to one workspace and their creator's current membership. Queries constrain document/chunk ownership before retrieval. PostgreSQL foreign keys cascade document deletion into chunks. Vector retrieval uses exact cosine search, appropriate for small libraries. No approximate index or row-level security is claimed. RLS is a valuable second layer if the schema grows.

### Decision · Apply workspace and readiness filters before the four-passage limit

**Status** — Implemented in [`ask`](../backend/app/main.py).

A member of Alpha asks a question. Four passages in Beta match exactly and a
fifth in Alpha is close enough to answer. Taking the closest four across both
workspaces and filtering in Python would leave Alpha with no evidence. Hiding
citations after generation would also be too late to control what the model sees.

The retrieval query joins each chunk to its document and requires all three
conditions before applying the similarity order and limit.

| Required condition | Why it has its own check |
| --- | --- |
| The chunk belongs to Alpha | A matching document ID alone does not establish chunk ownership. |
| The parent document belongs to Alpha | A chunk marked Alpha could reference a document in Beta. |
| The document is ready | Partial or failed ingestion must not supply evidence. |

The [schema](../backend/app/db.py) checks both workspace references independently.
It does not enforce equality between them. A composite foreign key could reject
inconsistent pairs at write time, but would require validating existing data and
migrating the schema. Such a constraint would still leave workspace selection
and readiness to the query.

**Regression check.** [Five parameterized cases](../backend/tests/test_retrieval.py)
give each excluded chunk distance 0 and the eligible chunk distance 0.2.
The test inspects the input to generation as well as the final citation.
It uses the real PostgreSQL vector query and substitutes deterministic functions
for the embedding and generation calls.

Run `uv run pytest -q tests/test_retrieval.py` from `backend/` using the
[isolated test services](../README.md#tests). The fixtures reset the test
database and Redis database 15.

## Jobs and persistence
RQ runs independently from the web service. Ingestion takes a document row lock, replaces chunks in a savepoint, and commits all chunks plus ready status together. Retry does not append duplicate chunks. Parser limits apply at upload; ingestion makes fixed-host embedding requests. Extracted text is persisted in PostgreSQL; originals are discarded.

## Gateway and budgets
Redis controls request rate and one in-flight answer per workspace. PostgreSQL performs atomic conditional budget admission; concurrent callers cannot reserve the same remaining balance. Reservations are not automatically refunded after ambiguous errors. Provider usage reconciles only after complete generation. Spending is measured in chat tokens, excluding embedding usage; this is intentionally not presented as a monetary cap.

The fixed upstream endpoint prevents model callers selecting arbitrary URLs. The AI receives only authorized evidence and has no tools. Real responses stream from the provider. A cancellation closes the generator and HTTP connection, but already generated tokens can still be billed by the provider. A 90-second generation deadline and conservative lease constrain resource occupation.

## UI
Four task-focused screens share one neutral/sage visual system. No fabricated analytics. The browser renders answer text, not untrusted HTML. Source excerpts are inspectable; model mode is always visible. Request failures and job failures have explicit states. Credentials are held only in component memory and can be dismissed after creation.
