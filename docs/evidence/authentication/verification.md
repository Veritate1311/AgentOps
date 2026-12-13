# Feature 01 verification evidence

Implementation branch: `feature/r1-authentication`. Local checks completed 10 December 2026; credential setup follow-up 11 December 2026. No push, merge or Feature 02 implementation.

## Executed checks

| Check | Result |
|---|---|
| Python lint and formatting | Passed, backend and E2E runner |
| SQLite authentication tests | 27 passed; PostgreSQL-only concurrency test intentionally skipped |
| PostgreSQL authentication tests | 28 passed, including concurrent callback consumption |
| Migration upgrade, drift check, downgrade, upgrade | Passed on isolated PostgreSQL database |
| Next.js production build and TypeScript | Passed |
| Browser desktop/mobile suite | 10 passed using installed Chrome through Playwright |
| Frontend dependency audit | 0 reported vulnerabilities |
| Python dependency consistency | pip check passed; not a vulnerability audit |
| Configured local secret scan | No local secret values in reviewable files |
| Original wireframe | Preserved; standalone/source consistency and syntax checked during inspection |

## Browser evidence

Actual rendered screenshots, not generated mockups:

- [Desktop sign-in](signin-desktop.png), [mobile sign-in](signin-mobile.png)
- [Desktop profile](onboarding-desktop.png), [mobile profile](onboarding-mobile.png)
- [Desktop workspace access](workspaces-desktop.png), [mobile workspace access](workspaces-mobile.png)
- [Desktop failure](failure-desktop.png), [mobile failure](failure-mobile.png)

Desktop viewport: 1440 × 1000. Mobile uses Playwright iPhone 13 dimensions in Chromium (not a claim of Safari verification). Signed-in screenshots contain test identities from an isolated, explicitly launched OIDC test harness. The harness performs HTTP authorization-code/PKCE exchanges and signed-token verification through real Authlib. It is never imported by production `agentops.main:app`.

Security tests cover issuer/audience/expiry/nonce/signature rejection, wrong Microsoft tenant, browser binding, single-use/replayed/cancelled callbacks, exact development allowlisting, verified Google identity, production hosted-domain policy, no email-based linking, identity/membership uniqueness, CSRF/origin checks, token rotation, logout revocation, idle/absolute expiry, cleanup, disabled accounts and workspace denial. No account receives automatic membership/admin rights.

## Changed areas

- `backend/agentops/`: configuration, database models, OIDC boundary, sessions, membership validation, audit and cleanup.
- `backend/migrations/`: initial Alembic schema and migration environment.
- `backend/tests/`: security/integration suite and guarded test-only OIDC browser server.
- `frontend/app/` and `frontend/components/`: responsive approved split design, reusable palette tokens, provider controls, protected onboarding/workspace routes and authentication states.
- `compose.yaml`: persistent, loopback-only PostgreSQL at port 55432.
- `.env.example`: server-only configuration placeholders; actual `.env` is ignored.
- `.github/workflows/ci.yml`: migration, lint, tests, build and browser evidence checks. Remote CI not yet executed.
- `scripts/test-e2e.py`: reproducible isolated full-stack browser test runner.
- `README.md`, `docs/AUTHENTICATION.md`, `docs/decisions/ADR-003-authentication.md`: operation, provider setup, approved architecture and limitations.

## Acceptance blockers and limits

Live Google sign-in was checked by the owner on 11 December 2026. A read-only database check confirmed one successful login audit event and a persisted Google identity. No successful profile-completion audit event was present at that check; the complete live onboarding journey is not yet claimed. Google credentials remain only in the ignored local environment. Microsoft tenant/client configuration and live verification remain outstanding. Authentication has not assigned workspace membership or administrator rights.

CI is configured but not run on GitHub because nothing has been pushed. Production deployment additionally requires approved hosting/TLS, ingress throttling, secret rotation, least-privilege database credentials, backups, audit retention/access and scheduled cleanup. Compose is local development infrastructure only. FastAPI and Next.js test processes were stopped; local PostgreSQL remains available through Compose.

The original DOCX ADR register and Agents.md onboarding status remain historical baselines; the explicit owner approval and Feature 01 ADR authorize this slice. Full R1 and full product acceptance are not claimed. Feature 01 remains awaiting Microsoft live verification and full engineering-owner acceptance.
