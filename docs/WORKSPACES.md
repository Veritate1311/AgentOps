# R1 Feature 02 — Workspaces, members and permissions

A workspace is an ownership and access boundary, not a requirement to create one workspace for every agent. Separate projects when their people, confidential data or administrative responsibilities differ. The complete product will also scope agents, tools, knowledge, evaluations and budgets to this boundary; those capabilities are separate releases.

## Included

- Explicit platform-administrator bootstrap command, audit event and idempotent re-run.
- Create workspace with name, optional description and explicit existing-user administrator.
- Atomic workspace/membership creation and retry-safe creation requests.
- Workspace selection, active-membership-checked overview and switcher.
- Workspace settings and member/role management under the profile menu.
- Add registered/onboarded users, change role/status, revoke and restore access.
- Membership uniqueness, valid role/status database constraints and cross-workspace checks.
- Structured audit details and last-active-administrator protection, including concurrent writes.

No email is sent. Invitations, access-request approval, service accounts and agent execution are later increments. The overview intentionally does not display fake agent/run/cost data.

## Start and review

Use the local app instructions in README.md. PostgreSQL is at `127.0.0.1:55432`. Apply migrations from `backend/`:

```sh
../.venv/bin/alembic upgrade head
../.venv/bin/uvicorn agentops.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

In another terminal, from `frontend/`, use `npm run dev` (or `npm run build` then `npm run start`). Open `http://localhost:3000`.

### Appoint the initial platform administrator

This is a privileged operator action. It has **not** been executed on the owner's real account by the coding agent.

1. Sign in and complete your profile.
2. In that authenticated browser, open `http://localhost:3000/api/auth/session`. Copy your own `user.id` UUID, not the CSRF token. This endpoint is authenticated and exposes no session cookie/provider secret.
3. Review the target UUID and, if you intend to grant it platform administration, run from `backend/`:

```sh
../.venv/bin/python -m agentops.bootstrap_admin --user-id YOUR_INTERNAL_USER_UUID --confirm
```

The command accepts only an existing active/onboarded UUID and requires explicit confirmation. It records a system/operator audit event; repeating it is a no-op. It grants no workspace membership by itself. No public HTTP endpoint, email allowlist or first-login rule can appoint a platform administrator.

4. Reload **Choose your workspace**. Platform admins see **Create workspace** and **Manage workspaces**.
5. Create a workspace. Select an existing administrator using exact email search, or explicitly choose **Assign myself**. That choice creates the workspace membership; it is not an automatic sign-in privilege.
6. Open the workspace. Use the profile menu for **Workspace settings** and **Members & roles**.
7. Another person must first sign in and complete their profile. An authorized workspace admin can find their exact registered email and select the correct UUID/provider entry before assigning a role.

Development users must separately be allowed by the identity provider and server `DEV_ALLOWED_EMAILS`; workspace membership cannot bypass the authentication allowlist. Do not share one account between people. No user credentials should be pasted into chat.

## Permission matrix

| Action | Platform admin | Active workspace admin | Developer / Approver / Viewer |
|---|---|---|---|
| Create workspace | Yes | No | No |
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
| POST /api/workspaces | Platform admin, complete profile; explicit administrator and creation request UUID |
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

Microsoft tenant/live verification is deferred, not claimed complete. The owner must authorize real administrator assignment and review Feature 02 before release/merge. The previous GitHub push was blocked by the token's missing workflow permission; CI has not been removed to bypass that restriction. No push or merge is performed by this implementation task.
