# Threat model

Assets: workspace documents, generated answers, provider credentials, API keys, token allowance, identity mapping, and audit metadata.

| Boundary / threat | Control | Remaining risk |
|---|---|---|
| Browser → API / stolen session, CSRF | HTTPS Secure HttpOnly SameSite cookies, CSRF header, Origin check, CSP | Signed cookies remain valid until expiry; browser compromise can act as the user |
| Tenant → tenant / IDOR | Server-side membership and workspace-constrained document/vector queries; isolation tests | Application authorization is not backed by PostgreSQL RLS |
| Identity → membership / email impersonation | Validated OIDC token, verified email, unique email identity | Identity-provider policy and account recovery remain trusted |
| API keys / theft and escalation | Random 256-bit secrets, SHA-256 hashes, expiry, revocation, explicit scopes; admin sessions required for administration | Key holder can access everything its granted scopes allow |
| Documents → model / prompt injection | Untrusted evidence, no model tools, authorization outside model | Answer manipulation and misleading prose remain possible |
| Provider → UI / unsafe output | Plain text rendering, bounded model output, citation membership checks | Membership is not factual-entailment verification; provisional output is visible while streaming |
| Client → provider / cost abuse | Distributed admission, workspace chat-token reservation, fixed endpoint, timeouts | Embedding spend needs provider-side caps; small-budget workspaces may reject admission conservatively |
| Upload → parser / resource exhaustion | Byte, page, extracted-text limits; no retained executable files | PDF parser runs in the web process; needs sandboxing for broad public access |
| Worker → database / duplication | Row locks, savepoint rollback, unique chunk positions | Queue commit gap requires manual recovery; no transactional outbox |
| Operators → logs / data leakage | No prompt/document/credential logging; generated request IDs | DB admins and privileged infrastructure operators remain trusted; audit is not immutable |

Deployment responsibilities: restrict Railway project access, use private networking, rotate credentials, enable database backups, configure OIDC allowlists and provider spending limits, and verify restore procedures. Do not advertise this as a fully hardened public SaaS without resolving the listed limits.
