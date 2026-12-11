# R1 Feature 01 — Authentication & Account Access

Status: implemented for local review; Google live sign-in verified on 11 December 2026. Microsoft setup/live verification and full feature acceptance remain outstanding. No production deployment, Feature 02, merge or push is included.

## Microsoft: start without assuming a tenant

1. Sign in to [Azure Portal](https://portal.azure.com/) with your own Microsoft account. Inspect **Microsoft Entra ID → Overview** for a directory and **Tenant type**. A personal Microsoft login alone is not an Entra workforce tenant. If no workforce directory is available, check your account's tenant creation eligibility/subscription or obtain access to an existing development workforce directory. Do not buy a licence or create paid resources without approval. Tenant creation eligibility varies; this feature does not assume a free tenant is already provisioned.
2. In [Entra admin center](https://entra.microsoft.com/), switch to that workforce directory. You need permission to register applications (for example Application Developer or an administrator-enabled app registration policy).
3. **Entra ID → App registrations → New registration**. Name: `AgentOps Local`. Select **Accounts in this organizational directory only**. Do not choose `common`, `organizations`, personal-only, or a customer/external tenant for this approved architecture.
4. Add the **Web** platform redirect URI exactly: `http://localhost:3000/api/auth/microsoft/callback`. This is a confidential server-side client, not an SPA registration. Keep implicit access/ID-token grants disabled.
5. Copy **Directory (tenant) ID** and **Application (client) ID** from Overview into `MICROSOFT_TENANT_ID` and `MICROSOFT_CLIENT_ID` in the private root `.env`.
6. **Certificates & secrets → Client secrets → New client secret**. Use a short development lifetime and copy the **Value**, not the secret ID, into `MICROSOFT_CLIENT_SECRET`. Never send it in chat or commit it. Record its expiry privately for rotation. Production credential lifecycle remains a deployment requirement.
7. Use a directory member, or explicitly invite your development account as a guest in that workforce tenant and accept the invitation. If application assignment is required, the directory admin must assign the user. Directory consent/Conditional Access policies may also need administrator approval.
8. Add the exact email/username claim of the allowed development identity to `DEV_ALLOWED_EMAILS`. Restart the backend. No Microsoft Graph permission is required for this feature; request only OIDC `openid profile email`. Review/remove default Graph `User.Read` if present and unused.

Microsoft authentication validates the configured tenant and issuer after library token validation. Account creation in AgentOps does not create a Microsoft account or grant Entra directory privileges.

References: [register an app](https://learn.microsoft.com/en-us/entra/identity-platform/quickstart-register-app), [add redirect URI](https://learn.microsoft.com/en-us/entra/identity-platform/how-to-add-redirect-uri), [workforce versus external tenants](https://learn.microsoft.com/en-us/entra/external-id/external-identities-overview).

## Google: personal Gmail development sign-in

1. Open [Google Cloud Console](https://console.cloud.google.com/) and select/create a development project. Do not enable paid APIs; Gmail/Drive/AI services are not needed for sign-in.
2. Open **Google Auth Platform**. Configure **Branding** with app name `AgentOps Local`, support email and developer contact.
3. Under **Audience**, choose **External** for personal Gmail accounts, keep publishing status **Testing**, and add your intended test account(s). A Workspace-only internal audience cannot be used by arbitrary personal Gmail identities.
4. **Clients → Create client → Web application**. Name `AgentOps Local Web`.
5. Add authorized redirect URI exactly: `http://localhost:3000/api/auth/google/callback`. Client-side JavaScript origins are not used by this server-side redirect integration; do not substitute a JavaScript/GIS token flow.
6. Put client ID and secret into `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in private root `.env`.
7. Add the same exact email address(es), comma separated, to `DEV_ALLOWED_EMAILS`. Both Google's test-user setting and AgentOps' backend allowlist must permit the account. Empty allowlist denies all development sign-ins.
8. Restart FastAPI. Choose **Continue with Google** at `http://localhost:3000/signin`. Only `openid profile email` is requested; no refresh token or offline scope is needed.

A verified Google email is required. Personal Gmail is development-only. If Google is enabled in production, `GOOGLE_WORKSPACE_DOMAINS` must be configured and the signed `hd` claim must match; an email suffix alone is insufficient. Production `DEV_ALLOWED_EMAILS` is rejected. A valid provider identity still receives zero workspace memberships by default.

References: [web-server credentials and redirects](https://developers.google.com/identity/protocols/oauth2/web-server), [ID-token validation](https://developers.google.com/identity/gsi/web/guides/verify-google-id-token).

## Environment

Copy `.env.example` to root `.env` only if it does not exist. The backend resolves that file from the repository root regardless of the current working directory. The frontend uses its default loopback backend target; to change it, set `BACKEND_URL` in the frontend process environment consistently at build and runtime. Root `.env` is never included in client bundles. Never prefix server secrets with `NEXT_PUBLIC_`.

| Variable | Meaning |
|---|---|
| `APP_ENV` | `development`, `test`, or `production` |
| `APP_BASE_URL` | Exact public origin; local `http://localhost:3000`, production HTTPS |
| `POSTGRES_PASSWORD` | Compose-local PostgreSQL password |
| `DATABASE_URL` | SQLAlchemy PostgreSQL URL, local port 55432; password must match Compose |
| `SESSION_SECRET` | Random >=32 characters for request-token derivation; rotate with session invalidation planning |
| `MICROSOFT_TENANT_ID` | Workforce tenant UUID |
| `MICROSOFT_CLIENT_ID`, `MICROSOFT_CLIENT_SECRET` | Confidential Web app credentials |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Google Web application credentials |
| `DEV_ALLOWED_EMAILS` | Exact case-insensitive development email identities; empty denies all |
| `GOOGLE_WORKSPACE_DOMAINS` | Required signed hosted-domain allowlist when Google is enabled in production |
| `BACKEND_URL` | Next.js server-to-server API target; default `http://127.0.0.1:8000` |

No provider secrets, tokens or production data belong in screenshots or test output. `.env` is ignored. `.env.example` contains placeholders only.

## APIs and flow

All browser APIs use the Next.js origin. FastAPI accepts the original configured Origin on mutations, not arbitrary forwarded host headers. Frontend SSR forwards the user's cookie to FastAPI and checks the server session before rendering onboarding/workspace pages. Backend checks remain authoritative even when called directly.

| Method and path | Behavior |
|---|---|
| `GET /api/health` | Process health; no account data |
| `GET /api/auth/providers` | Provider configuration availability, no credentials |
| `POST /api/auth/{microsoft,google}/login` | Origin-checked provider handoff and ten-minute server transaction |
| `GET /api/auth/{provider}/callback` | Atomic transaction consumption, Authlib validation, account/session creation, fixed redirect |
| `GET /api/auth/session` | Authenticated minimal profile, CSRF token and absolute expiry |
| `POST /api/auth/session/rotate` | Requires session/Origin/CSRF; rotates token without extending deadlines |
| `POST /api/auth/session/activity` | Requires session/Origin/CSRF; activity-only idle renewal |
| `POST /api/auth/logout` | Revoke current application session and clear cookies |
| `PATCH /api/me/profile` | Validate name/job title; mark onboarding complete |
| `GET /api/me/workspaces` | Only this user's memberships; requires completed profile |
| `GET /api/workspaces/{id}/access` | Require active membership; indistinguishable denial for missing/unauthorized workspace |

Provider registration is a first-login upsert of `(provider, issuer, subject)`, protected by a database unique constraint. An identity collision returns a retry state; it cannot create duplicate users through the same identity. Same-email accounts are deliberately not merged. Workspace membership has a unique `(user_id, workspace_id)` constraint. No role/admin assignment endpoint is implemented in Feature 01.

User journey: sign in → validate identity/allowlist → new user profile or returning-user workspace access → active membership check. An account with no memberships sees an honest empty state. “Open workspace” currently verifies access only; workspace functionality is a subsequent feature.

## Security and operations

- ID-token signatures, issuer, audience, expiry and nonce are validated by Authlib; S256 PKCE and state are library-managed. Transactions are browser-bound, row-locked, consumed before external exchange and cannot be reused after success/failure. Restarting sign-in invalidates the browser's previous pending transaction.
- Database stores session token hashes, not raw session tokens. Tokens rotate after login and during active use; a rotated or logged-out token is rejected. A session cannot outlive eight hours or 30 minutes of inactivity. Background session inspection/rotation does not renew inactivity. Browser activity heartbeats are sent only after actual input.
- The browser does not store provider tokens or session credentials in Web Storage. Cookies are HttpOnly, SameSite=Lax, host-only; Secure/`__Host-` under HTTPS. Local HTTP is only for development. Fixed callback and landing URLs prevent open redirects.
- CSRF requires exact Origin and a session-bound HMAC token. Authentication entry also requires a valid Origin. Backend callback responses use no-referrer/no-store; frontend strict-origin-when-cross-origin preserves legitimate form Origin while removing cross-origin URL paths.
- Audit events are fixed metadata, with actor where known, resource/action/result/time/correlation. Provider tokens, codes, nonce, verifier and raw exceptions are not logged. Uvicorn should run with `--no-access-log`; production proxies must redact callback query strings too.
- Server-side sessions use database row locks. Concurrent rotations can cause a stale request to receive 401/403; it cannot continue using revoked credentials. A stale response does not clear a newer cookie. Clients can retry after reading the current session. No claim of global provider logout is made.
- Run cleanup every 15 minutes using the deployment's scheduler: from `backend/`, `../.venv/bin/python -m agentops.cleanup`. It deletes expired/idle sessions and expired auth transactions, retaining audit evidence. Expiry is enforced on requests even if cleanup is delayed.
- Before external/production exposure: configure trusted TLS/proxy, ingress authentication throttling, least-privilege DB role, database encryption/backups, secret rotation, audit retention/access and cleanup scheduling. The local Compose owner role is for development. Production hosting and cost approval remain separate.

## Automated verification

From the root, create isolated databases (once). Do not run destructive migration/test commands against an operational database:

```sh
docker compose exec -T postgres createdb -U agentops agentops_test
docker compose exec -T postgres createdb -U agentops agentops_e2e
```

Run unit tests with SQLite (no service) and integration tests with PostgreSQL:

```sh
cd backend
../.venv/bin/pytest -q
# Set TEST_DATABASE_URL privately with the same local password and /agentops_test database.
TEST_DATABASE_URL='postgresql+psycopg://agentops:YOUR_LOCAL_PASSWORD@127.0.0.1:55432/agentops_test' ../.venv/bin/pytest -q
```

Tests refuse a non-SQLite database whose name is not exactly `agentops_test`; tables there are cleared per test. PostgreSQL additionally exercises concurrent callback consumption. CI checks migration upgrade/drift/downgrade/upgrade on an isolated database.

Full-stack browser checks (stop app servers on ports 3000/8000 first):

```sh
cd frontend
npm run build
# On CI install Playwright Chromium once: npx playwright install --with-deps chromium
cd ..
# On this Mac reuse installed Chrome:
PLAYWRIGHT_CHANNEL=chrome .venv/bin/python scripts/test-e2e.py
```

The runner uses only `agentops_e2e`, applies migrations and launches `backend/tests/e2e_server.py` with explicit guards. It exercises real Authlib HTTP code exchange, PKCE and signed-token validation, Next.js proxying, cookies, SSR protection, profile, memberships, logout and expiry. The provider is simulated **only in this explicit test entrypoint**; no application flag activates it. These tests are not evidence of live Microsoft/Google credentials or consent.

`.github/workflows/ci.yml` installs locked dependencies, runs Python lint/format, PostgreSQL migrations, SQLite/PostgreSQL tests, TypeScript/build, and desktop/mobile Playwright tests. Screenshots and reports are uploaded as CI artifacts. Remote CI has not run until the branch is pushed and a workflow executes.

## Live-provider acceptance checklist — blocked on credentials

- Microsoft authorized tenant member/guest signs in and reaches onboarding; disallowed tenant/account cannot establish a session.
- Allowlisted Google test user signs in; nonallowlisted Google identity is denied; removal of membership denies subsequent workspace access.
- First login registers once, profile persists after backend restart, returning login goes to workspace access.
- Cancellation, replay/tampering and session expiry produce usable UI states; logout rejects the prior session.
- Confirm actual consent requests only `openid profile email`; no secrets or tokens appear in browser storage, logs or database provider-token columns.
- Review desktop/mobile screenshots, approve Feature 01, then authorize merge and the next feature separately.
