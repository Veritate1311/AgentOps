# ADR-003 — R1 Feature 01 authentication and account access

Status: approved by engineering owner in this conversation, 10 December 2026.
Implementation branch: `feature/r1-authentication`. This records that approval; it does not approve a production release or Feature 02.

## Context and requirement mapping

The Product Overview §2 and §4 Journey A require workspace-scoped account access. PRD §2 and §4 PF define personas and authentication. SRS §3 FR-PF-01/02/04/06 and §6 NFR-SEC-01/02 require identity, access boundaries, attribution and secret protection. The original Architecture Decision Register §3 ADR-03/04/06/12 remains the historical draft; this decision resolves the authentication slice only. Service accounts (FR-PF-03), workspace administration and the rest of R1 are separate increments.

## Approved architecture

- Next.js and TypeScript frontend; FastAPI backend; PostgreSQL with SQLAlchemy and Alembic.
- Authlib OIDC authorization-code flows for Microsoft Entra workforce single-tenant sign-in and direct Google sign-in. Use discovery, validated signed ID tokens, nonce/state and S256 PKCE; no implicit flow, app passwords or custom OAuth implementation.
- Same-origin `/api/*` reverse routing through Next.js. FastAPI listens on loopback locally. Public origin and callback URLs come only from trusted configuration, never incoming Host headers.
- Local PostgreSQL through Docker Compose, loopback port 55432 (5432 is already occupied on the development host). No paid cloud resources.
- Persistent application UUIDs; unique `(provider, issuer, subject)` identities. Email is contact/display data, not a global identity or automatic linking key. Matching emails do not merge accounts.
- First successful permitted sign-in creates a user with no membership and no admin privilege. Incomplete profiles go to onboarding; returning users go to workspace access. Every workspace access is checked server-side against active membership. Only the minimum workspace/membership schema and access endpoint are included here; no workspace creation/administration UI.
- Revocable opaque 256-bit random session tokens; only SHA-256 hashes stored in the database. Login replaces the browser's previous session. Explicit rotation invalidates the old token while preserving the original absolute deadline. Client rotates during active use; all mutation requests require origin and CSRF checks.
- 30-minute inactivity timeout; 8-hour absolute limit. Session inspection and rotation do not extend inactivity. Activity heartbeat occurs only following browser interaction. Expired sessions are rejected before touching activity timestamps. A cleanup CLI deletes expired sessions and transactions; scheduling is an operational step, not an application authentication fallback.
- HttpOnly, host-only, SameSite=Lax cookies; Secure and `__Host-` names under HTTPS. HTTP is local development only. Local logout revokes AgentOps access and clears cookies; it does not globally sign out Microsoft/Google.
- Single-use, ten-minute database authentication transactions. Browser binding token is hashed; Authlib state/nonce/PKCE data stays server-side and is erased on consumption. PostgreSQL row lock and commit before token exchange prevent duplicate callback use. Provider failure requires a fresh attempt.
- Minimum scopes `openid profile email`. No offline access, Graph, Gmail or Drive permissions. Provider access/refresh/ID tokens are not persisted. No browser localStorage/sessionStorage authentication.
- Exact server-side development email allowlist; empty denies all sign-ins. Google requires verified email. Microsoft requires the configured issuer/tenant. Production rejects development allowlists and requires explicit Google Workspace `hd` domains when Google is enabled; personal Gmail support is development-only.
- Auth audit events contain actor where known, fixed event/result codes, resource, UTC timestamp and generated correlation ID. Tokens, codes, nonce, PKCE verifiers, provider errors and raw request headers are not audit data.

## UI decision

Retain selected `design-exploration/board-01-sign-in/b-split-introduction.png` (the selection register resolves the conversation's A/B naming discrepancy). Retain all approved Midnight Navy & Soft Lavender tokens. Responsive spacing, provider marks, loading/errors/expiry/access denial refine the existing layout; no replacement visual direction was introduced. `wireframe/` and historical PNGs are preserved.

## Alternatives and consequences

- Entra External ID external tenant: useful for a customer product but not the approved internal workforce audience. It would change tenant/user-flow configuration and requires a separate decision.
- Browser-held bearer tokens: unnecessary for this same-origin web application; server sessions simplify revocation and avoid exposing provider tokens.
- JWT application sessions: rejected for this increment because immediate revocation requires additional state anyway.
- Auth.js frontend identity plus separate API credentials: would add a second authentication boundary; backend Authlib owns provider verification instead.
- Redis sessions: not required for the approved session workload; PostgreSQL provides durability and atomic consumption without another local service.

## Verification and remaining deployment decisions

Unit/integration tests run real Authlib token validation with test-signed RSA identities. Browser E2E uses an explicitly selected test-only server under `backend/tests/`, isolated database and simulated provider HTTP; production `agentops.main:app` has no import path or switch to it. Real-provider acceptance still requires tenant/client credentials and account consent, followed by both provider smoke tests.

Before production: approved host/TLS/reverse proxy and login throttling, secret storage/rotation, privileged DB ownership and least-privilege runtime role, backups, audit retention/access, cleanup scheduling and production user population. No cloud hosting choice or paid expenditure is authorized by this ADR.

## Verified references

- [Authlib Starlette OIDC integration](https://docs.authlib.org/en/stable/oauth2/client/web/starlette.html)
- [Authlib web clients and PKCE](https://docs.authlib.org/en/stable/oauth2/client/web/index.html)
- [Microsoft app registration](https://learn.microsoft.com/en-us/entra/identity-platform/quickstart-register-app)
- [Microsoft workforce and external tenant distinction](https://learn.microsoft.com/en-us/entra/external-id/external-identities-overview)
- [Google web-server flow](https://developers.google.com/identity/protocols/oauth2/web-server)
- [Google token validation and hosted-domain rules](https://developers.google.com/identity/gsi/web/guides/verify-google-id-token)
- [Next.js same-origin API rewrites](https://nextjs.org/docs/app/api-reference/config/next-config-js/rewrites)

Current installed Authlib and Starlette recommend HTTPX2; `requirements.lock` pins the tested dependency set instead of retaining their deprecated HTTPX integration.
