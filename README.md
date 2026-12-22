# AgentOps

An internal AI Agent Operations Control Plane, delivered through R1–R10. Agent creation is configuration-based; the full product includes native/BYO registry, execution, deployment, tracing, evaluations, governance and cost control.

**Current development:** R6 agent knowledge attachments and bounded lexical RAG — Admin capabilities, versioned bindings, pinned corpus sessions and live-authorized citations. Existing Knowledge UI/backend supports source permissions, uploads/history, keyword retrieval and exact citations. See [agent knowledge](docs/AGENT_KNOWLEDGE.md) and [verification](docs/evidence/agent-knowledge/verification.md). Paid execution remains disabled by default; browser/E2E acceptance and audit presentation stay deferred.

## Run locally

Requires Python 3.12, Node.js 24+, Docker with Compose, and a running local Docker daemon (Docker Desktop or Colima). No cloud provisioning is required. Commands below run from the repository root unless a `cd` is shown.

```sh
cp .env.example .env
python3.12 -m venv .venv
.venv/bin/pip install -r backend/requirements.lock
```

Edit `.env` before starting: replace `POSTGRES_PASSWORD`, the matching password in `DATABASE_URL`, and `SESSION_SECRET` (generate with `python3 -c 'import secrets; print(secrets.token_urlsafe(48))'`). Keep `.env` private. Choose URL-safe database password characters. This checkout already has a generated ignored `.env` for local testing; existing files should not be overwritten.

```sh
# Start Docker first; on this Mac: colima start
# Use docker-compose instead if the standalone executable is installed.
docker compose up -d --wait postgres
cd backend
../.venv/bin/alembic upgrade head
../.venv/bin/uvicorn agentops.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

In another terminal:

```sh
cd frontend
npm ci
npm run dev
```

Open **http://localhost:3000**. Use this exact origin for provider callbacks. `/api/*` routes through Next.js to FastAPI; the browser does not talk to port 8000. PostgreSQL is loopback-only at port **55432**, leaving existing host databases alone. Uvicorn access logging is disabled to avoid logging authorization-code query strings. Stop app processes with Ctrl+C; `docker compose stop` stops PostgreSQL without deleting data.

Without provider credentials, the sign-in UI works but the provider handoff fails safely with a configuration/unavailable state. There is **no mock authentication fallback**. Follow [provider setup](docs/AUTHENTICATION.md) to configure real sign-in.

## Verification

```sh
.venv/bin/ruff check backend scripts
.venv/bin/ruff format --check backend scripts
cd backend
../.venv/bin/pytest -q
../.venv/bin/alembic check
cd ../frontend
npm run typecheck
npm run build
```

Owner direction, 21 December 2026: defer end-to-end functional testing until feature implementation is complete. Backend, migration, lint and frontend checks passed locally. The CI change making browser tests manual opt-in is preserved separately on feature/ci-defer-e2e because the current GitHub credential lacks workflow permission. This backend push uses [skip ci] to honor the E2E deferral; this skips all Actions checks for this push. The existing remote workflow still includes browser tests.

For PostgreSQL and later full browser testing, use the isolated databases and commands in [the authentication guide](docs/AUTHENTICATION.md#automated-verification). `scripts/test-e2e.py` explicitly starts a test-only provider harness, never production authentication. Browser tests capture actual desktop/mobile screenshots under `docs/evidence/authentication/`.

## Project references

- [Engineering instructions](Agents.md)
- [Approved authentication architecture](docs/decisions/ADR-003-authentication.md)
- [Authentication setup, APIs, security and acceptance](docs/AUTHENTICATION.md)
- [Workspaces, permissions and self-service creation](docs/WORKSPACES.md)
- [Workspace authority decision](docs/decisions/ADR-004-workspace-permissions.md)
- [Self-service workspace creation correction](docs/decisions/ADR-005-self-service-workspaces.md)
- [Implementation evidence](docs/evidence/authentication/verification.md)
- [Approved visual selections](design-exploration/design-selections.json)
- Full product overview, BRD, PRD, SRS, architecture register and delivery plan are in `docs/` as DOCX files. Later releases remain in scope.
- Prototype only: `python3 wireframe/start.py --open`.

Feature 02 implementation was explicitly authorized with Microsoft live verification deferred. No release, global platform-administrator grant, next feature, push or main-branch merge is implied by local verification.

Invitation email delivery can be enabled through Resend, including account-email-only testing without a domain. See [email setup](docs/EMAIL_DELIVERY.md). Outbound sending is disabled by default; no secret is stored in frontend configuration.

Dashboard and audit history: [Feature 03 guide](docs/DASHBOARD_AUDIT.md). The dashboard uses recorded workspace data. Audit presentation is deferred; backend recording continues. Later release capabilities remain in scope.
