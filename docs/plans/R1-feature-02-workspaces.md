# R1 Feature 02 — Workspaces, membership and permissions

Status: implementation authorized by the engineering owner’s explicit request to build Feature 02 following this design discussion (12 December 2026). Microsoft live verification remains deferred and is not being marked complete. Real administrator assignment and merge remain separately gated.

Update: the operator-first creation proposal below is historical. The owner subsequently directed self-service creation; ADR-005 and WORKSPACES.md define the current flow.

## Why this is next

Google sign-in is implemented and live sign-in has been checked. Users still have no way to create a governed workspace or receive membership through the production UI. Workspace access currently has schema/read/check endpoints only. This increment completes that foundation before agent creation (R2).

Traceability: Product Overview §2 Users and §4 Journey A; PRD §2 Personas, §4 PF and §7 R1; SRS §3 FR-PF-01/02/04/06 and §6 NFR-SEC-01; Delivery Plan §2 R1 exit acceptance. Feature numbering is an engineering decomposition within R1, not a change to the full R1–R10 scope.

## Proposed first vertical increment

An explicitly appointed platform administrator creates a workspace and assigns an existing onboarded user as its workspace administrator. That administrator adds existing registered users with workspace roles. Members can select only workspaces they are allowed to access. Membership revocation is effective on the next backend permission check. Every privileged mutation and denied administrative request is audited.

Preserve approved palette and selected workspace creation/selection layouts. Workspace/member settings remain under the profile menu, with role-aware actions. No separate top-level Administration navigation, no demo role selector, no automatic first-user administrator.

## Permission model to approve

- Platform administrator is an explicit global assignment, separate from workspace membership. Can create workspaces and appoint initial workspace admins; no automatic access to future agent content is implied.
- Workspace administrator can manage that workspace's settings and membership. Cannot appoint platform administrators or manage a different workspace.
- Agent developer, Approver and Viewer can access their active memberships but cannot change workspace settings or membership. Their agent/tool/release permissions are implemented with those later capabilities, not fabricated now.
- Server checks are mandatory for every endpoint. UI visibility is an aid, not authorization.
- Administrators cannot remove, revoke or demote the last active administrator of an active workspace; enforce under a workspace row lock.
- Explicit add-existing-user operations only in this increment. Registration does not imply admission; ambiguous same-email provider accounts must be identified by internal UUID.

## Bootstrap decision to approve

Recommended: an owner-operated CLI appoints the first platform administrator by existing internal user UUID, with explicit confirmation and audit evidence. It does not use an email allowlist, first-login detection, default password, public HTTP endpoint or seed migration. The tool is documented but not run on the owner's account without explicit authorization.

Alternative: an approved infrastructure-managed assignment during deployment. It requires a deployment identity/configuration decision that is currently absent.

## Proposed data and APIs

Add global-role assignment and workspace metadata (description, creation/actor fields); validate role/status values and maintain membership uniqueness. Use Alembic migrations; preserve existing users/sessions. No new service or paid dependency.

| API | Purpose |
|---|---|
| GET /api/me/permissions | Current effective platform/workspace permissions |
| POST /api/workspaces | Platform admin creates workspace and initial administrator atomically |
| GET /api/workspaces/{id} | Permitted workspace summary |
| PATCH /api/workspaces/{id} | Authorized settings update |
| GET /api/workspaces/{id}/members | Authorized membership management view |
| POST /api/workspaces/{id}/members | Add an existing registered user with an explicit role |
| PATCH /api/workspaces/{id}/members/{membership_id} | Role/status change, protecting final administrator |
| GET /api/admin/users | Permission-restricted existing-user lookup for assignment |

Retain GET /api/me/workspaces and GET /api/workspaces/{id}/access; reuse the existing session, Origin, CSRF and audit boundary. Permission reads use database state so revoked memberships do not survive in session claims. No arbitrary public workspace or user-directory enumeration.

## Screens and evidence

1. Workspace access with honest no-membership state and authorized creation action.
2. Create workspace form: name, optional description, explicit administrator.
3. Workspace created confirmation and open workspace.
4. Profile-menu Workspace settings.
5. Members and roles: existing-user assignment, role change and revoke confirmation.
6. Role-aware empty workspace shell; no unimplemented agent controls pretending to work.

Test platform/workspace scope separation, denied direct API calls, CSRF, atomic creation/rollback, duplicate membership, last-admin protection including concurrency, immediate revocation, audit metadata and migrations. Add desktop/mobile browser journeys and real screenshots.

## Boundaries and approval dependencies

- Microsoft tenant setup/live verification remains unfinished in Feature 01. Owner must explicitly approve proceeding with this dependency recorded as deferred; this does not mark Microsoft authentication verified or production-ready.
- Git push of commit 9a6d22c is still blocked by the saved GitHub token's missing workflow permission. No CI file will be removed to bypass that permission, and main will not be merged.
- Email invitations, access-request review, service accounts, environment administration and full agent/dashboard features are separate increments. No email is sent and no paid service introduced by this proposal.
- Confirm the permission/bootstrap design before implementation, as required by Agents.md Engineering workflow steps 4–5. Approving this proposal does not authorize running the bootstrap tool on a real account or merging main.
