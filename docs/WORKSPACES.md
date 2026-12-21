# R1 Feature 02 — Workspaces, members and permissions

A workspace is an ownership and access boundary, not a requirement to create one workspace for every agent. Separate projects when their people, confidential data or administrative responsibilities differ. The complete product will also scope agents, tools, knowledge, evaluations and budgets to this boundary; those capabilities are separate releases.

## Included

- Self-service workspace creation for authenticated, active users with completed profiles.
- Separate optional platform-administrator bootstrap command for operational administration.
- Create workspace with name/description; the explicit creation action assigns its creator as that workspace’s administrator.
- Atomic workspace/membership creation and retry-safe creation requests.
- Workspace selection, active-membership-checked overview and switcher.
- Workspace settings and member/role management under the profile menu.
- Add registered/onboarded users, change role/status, revoke and restore access.
- Membership uniqueness, valid role/status database constraints and cross-workspace checks.
- Structured audit details and last-active-administrator protection, including concurrent writes.

Email-bound invitations with explicit acceptance and optional Resend delivery are included. Access-request approval, service accounts and agent execution are later increments. The overview intentionally does not display fake agent/run/cost data.

## Start and review

Use the local app instructions in README.md. PostgreSQL is at `127.0.0.1:55432`. Apply migrations from `backend/`:

```sh
../.venv/bin/alembic upgrade head
../.venv/bin/uvicorn agentops.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

In another terminal, from `frontend/`, use `npm run dev` (or `npm run build` then `npm run start`). Open `http://localhost:3000`.

### First-time setup: create your workspace

1. Sign in with an allowed Google/Microsoft identity and complete your profile.
2. On **Choose your workspace**, select **Create workspace**.
3. Enter the name and optional description, then confirm creation.
4. You become **Workspace admin for that workspace only**. Sign-in itself still creates no memberships, and creating a workspace grants no global platform administration or access to other projects.
5. Open the workspace and use **Members & roles** to invite people by email and choose a role. Recipients sign in and explicitly accept from Workspaces. Registration is not required before invitation creation. Existing membership roles/status can be edited separately.
6. Existing workspaces remain permission-controlled. Signing in, creating another workspace, or knowing another workspace’s URL does not grant entry.

No terminal command is required for ordinary workspace creation. This flow supersedes the earlier operator-first creation policy following the owner’s onboarding correction. See ADR-005.

### Optional global platform administrator

Global administration is distinct from creating/administering your own workspace. The owner-operated `python -m agentops.bootstrap_admin --user-id UUID --confirm` command remains available for explicit operational appointments; it is not part of ordinary onboarding and has not been run on the owner's real account. Global administrative views and user lookup remain restricted. The optional existing `administrator_id` creation API field can appoint another initial administrator only when the caller has this global assignment; ordinary clients cannot assign someone else at creation.

Development users must separately be allowed by the identity provider and server `DEV_ALLOWED_EMAILS`; workspace membership cannot bypass authentication policies. Email invitations are not email/password or OTP authentication; current sign-in uses Google/Microsoft providers only.

## Permission matrix

| Action | Platform admin | Active workspace admin | Developer / Approver / Viewer |
|---|---|---|---|
| Create a new workspace as its administrator | Yes | Yes | Yes |
| List all workspace administrative summaries | Yes | No | No |
| View own active workspace | Only with membership | Yes | Yes |
| Edit workspace metadata/members | Yes, administrative scope | Own workspace | No |
| Grant global platform administration through UI/API | No | No | No |
| Access another workspace's future content implicitly | No | No | No |

Platform administrators can administer metadata/membership without becoming project members. That permission does not authorize agent/document/trace content. No new content API is included in Feature 02.

Only `active` memberships grant workspace entry. Pending/denied/revoked records remain visible to their own account but cannot open the workspace. Access changes take effect on subsequent backend calls; existing sessions do not cache old workspace privileges.

The last active administrator cannot be demoted or revoked. Assign another active administrator first. Global administration does not count as a substitute for an explicit workspace administrator. Privileged metadata/membership writes lock the workspace before reading authority and making changes.

## APIs

All mutations reuse exact-Origin and session-CSRF checks from Feature 01. Backend authorization remains authoritative when the frontend is bypassed.

| Method/path | Scope |
|---|---|
| GET /api/me/permissions | Current authenticated user's effective roles/action flags |
| POST /api/workspaces | Authenticated active user, complete profile; creator becomes workspace admin; creation request UUID required |
| GET /api/admin/workspaces | Platform-admin metadata list |
| GET /api/admin/users?email=... | Platform-admin exact account lookup |
| GET /api/workspaces/{id} | Active member or administrative summary authority |
| PATCH /api/workspaces/{id} | Workspace/global administrator |
| GET /api/workspaces/{id}/members | Workspace/global administrator |
| GET /api/workspaces/{id}/eligible-users?email=... | Workspace/global administrator; exact email only |
| POST /api/workspaces/{id}/members | Add an existing eligible account by UUID |
| PATCH /api/workspaces/{id}/members/{membership_id} | Explicit role/status change; last-admin protection |

Existing `/api/me/workspaces` and `/api/workspaces/{id}/access` remain membership-scoped. Roles: Workspace admin, Agent developer, Approver, Viewer. Status: active, pending, denied, revoked. Client fields cannot set platform privileges or impersonate the audit actor. Names are trimmed and limited; workspace UUIDs, not display-name uniqueness, identify workspaces.

Repeated create requests with the same request UUID, actor and normalized body return the same workspace; changing actor/payload is a conflict. Member assignment duplicates return conflict and direct the administrator to edit the existing membership.

## Verification

Run the authentication/workspace suite with SQLite and the separate `agentops_test` PostgreSQL database as documented in AUTHENTICATION.md. PostgreSQL enables the concurrency tests; SQLite deliberately skips them. No test grants roles to live users.

For migration preservation checks, create the disposable database once:

```sh
docker compose exec -T postgres createdb -U agentops agentops_migrations
.venv/bin/python scripts/check-migrations.py
```

This runner refuses any database name other than `agentops_migrations`, migrates a legacy account/workspace/membership forward and backward, checks role/status constraints, and verifies zero automatic platform-admin assignments. Do not use a real workspace database for rollback testing. Downgrade removes new Feature 02 metadata while preserving legacy authentication/membership rows; backups are still required for real deployment rollback.

Browser tests use `PLAYWRIGHT_CHANNEL=chrome .venv/bin/python scripts/test-e2e.py` after building the frontend and stopping app servers. The explicitly selected `backend/tests/e2e_server.py` can bootstrap only test identities inside `agentops_e2e`; production never imports it. See `docs/evidence/workspaces/` for actual browser screenshots and verification evidence. Remote CI remains unexecuted until an authorized push succeeds.

## Remaining approvals and dependencies

Microsoft tenant/live verification is deferred, not claimed complete. The owner must separately authorize global platform-administrator assignment and review Feature 02 before release/merge. Ordinary workspace roles follow explicit user creation/member-assignment actions. The previous GitHub push was blocked by the token's missing workflow permission; CI has not been removed to bypass that restriction. No push or merge is performed by this implementation task.

## Email-bound invitations and sidebar navigation

Admins now invite a recipient by email and select a workspace role before creating the invitation. Registration is not required beforehand. Invitations appear on the recipient’s Workspaces page after provider sign-in and profile completion with the matching email. Acceptance is explicit; creating an invitation does not grant membership.

Invitations expire after seven days and may be revoked. Acceptance checks the intended account, current inviter authority, expiry and pending status, and serializes against membership changes using the workspace row lock. Existing memberships are never silently overwritten. A database partial unique index prevents multiple pending invitations for the same workspace/email. Creation, acceptance and revocation are audited. Authentication allowlists/provider test-user restrictions still apply independently of an invitation.

Delivery is **in-app by default**, with optional Resend email delivery. Without a domain, configure development-only Resend test sending to your Resend account email; other recipients remain in-app only. With a verified domain, normal sending can be enabled. Emails link to the application, not a bearer acceptance endpoint. Provider acceptance is distinguished from confirmed delivery. See [EMAIL_DELIVERY.md](EMAIL_DELIVERY.md) for setup, safe retries and remaining release requirements.

The workspace selector lives in the left sidebar (inside the navigation drawer on mobile). The display label “Admin” maps to the existing `Workspace admin` role; backend permission identifiers and scope remain unchanged.

## Dashboard and audit evidence

Feature 03 replaces the initial workspace-ready placeholder with a dashboard and adds a scoped read-only audit viewer for active workspace Admins. Other members retain dashboard entry with aggregate membership/own-role data. A global operational role alone does not expose workspace audit history. See [DASHBOARD_AUDIT.md](DASHBOARD_AUDIT.md) for permissions, APIs and migration behavior.
