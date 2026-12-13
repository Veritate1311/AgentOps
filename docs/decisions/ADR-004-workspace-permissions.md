# ADR-004 — Workspace access and administrative authority

Status: implementation follows the workspace design discussed with the engineering owner and the explicit request to build R1 Feature 02. Recorded 13 December 2026. Feature acceptance and real-account privilege assignment remain separate actions.

Creation/onboarding policy superseded by [ADR-005](ADR-005-self-service-workspaces.md), following the owner’s explicit correction. The permission-isolation and concurrency decisions below still apply.

## Requirements

Product Overview §2 and §4 Journey A, PRD §2 and §4 PF, SRS §3 FR-PF-01/02/04/06 and §6 NFR-SEC-01, Delivery Plan §2 R1. Workspaces are access/ownership boundaries; they are not mandatory one-per-agent or one-per-project labels. Projects with shared people/resources can share a workspace, but project tags alone do not isolate permissions.

## Decisions

- Keep the approved Next.js/FastAPI/PostgreSQL stack and palette. No new dependency or cloud service.
- Platform administration uses a separate `platform_admins` assignment keyed by persistent application UUID. It never comes from first login, provider email, development allowlist, client form fields or migrations.
- Owner-operated `python -m agentops.bootstrap_admin --user-id UUID --confirm` grants platform administration to an existing active/onboarded user, recording an operator/system audit event. The CLI is implemented and tested but is not executed on the owner's real account without instruction. Database credentials remain the operational trust boundary for this tool.
- Platform admins can create workspaces, explicitly appoint their initial workspace administrator, and manage workspace metadata/membership. They receive no implicit workspace membership or content access. Future agent/trace/document APIs must continue to check membership; metadata administration is not content authorization.
- Workspace admins can manage only their own workspace's metadata and members. Agent developers, Approvers and Viewers can enter active memberships but have no membership-administration capabilities. Future agent/action permissions are not implemented or implied here.
- Workspace creation and initial membership are atomic. A caller-supplied random request UUID, unique in PostgreSQL, binds the creation to actor and normalized payload fingerprint. An identical retry returns the same workspace; reuse for a different payload/actor is rejected. Workspace display names need not be globally unique; UUID is the identity.
- Workspace memberships remain unique by `(user_id, workspace_id)` and preserve historical rows. States are active/pending/denied/revoked; only active membership grants entry. Roles/status are validated by API models and database checks. No delete endpoint is needed to revoke access.
- Every membership/settings write locks its workspace row first and re-reads the caller's authority. Changes that would demote/revoke the last active administrator are denied. Concurrent self-demotions are tested with PostgreSQL. Revocation is read from the database on subsequent requests rather than embedded permanently in session claims.
- Adding a member requires a registered, active, onboarded user selected by UUID. Lookup is permission-restricted and requires an exact email. Multiple accounts with the same email are displayed separately with UUID/provider indicators. No automatic provider-account merge and no public directory browsing.
- Audit metadata captures actor/action/result/resource/time/correlation and structured before/after role/status or metadata. Tokens, session values and email lookup query values are not copied into audit details. Authorization denials are auditable; ordinary validation conflicts are not treated as successful changes.
- Same-origin Origin/CSRF/session protections from Feature 01 apply to every mutation. Public frontend forms cannot set platform roles, creation ownership or audit attribution.

## UI

Retain approved workspace creation/selection design and Midnight Navy & Soft Lavender tokens. Administrative links appear through the profile menu and context-appropriate workspace controls; no standalone Administration main-navigation module. The workspace overview shows actual membership and readiness, not fabricated agents, runs or costs. Responsive desktop/mobile screenshots are stored under `docs/evidence/workspaces/`.

## Migration and rollback

The additive migration creates the global assignment table, adds workspace metadata/idempotency fields and structured audit details, and constrains existing role/status columns. It preserves authentication identities, users, sessions and memberships; no administrator/membership seed is run. Legacy workspace creation timestamps use migration time because the old schema did not retain creation time. Invalid pre-existing role/status data stops the migration rather than being silently mapped into privileges.

Downgrading removes Feature 02 metadata/role assignments/audit-detail columns; the old authentication and membership records remain. Use backups and deploy matching application/schema versions for a real rollback. The disposable-database migration check proves preservation, constraint installation, downgrade and re-upgrade; it never runs against the owner's operational database.

## Boundaries

Email invitations, access-request approval workflows, service accounts, projects with finer-grained isolation, full agent/runtime dashboards and global content visibility are outside this increment. They remain in the full-product roadmap.

Microsoft live authentication verification remains pending under the owner's instruction to continue to this increment. GitHub push remains blocked until the token permits workflow updates; this increment neither removes CI nor merges main. Test-only bootstrap/member-session endpoints exist solely in the guarded E2E test server and are never imported by the production application.

## References

- [SQLAlchemy 2.1 populate_existing](https://docs.sqlalchemy.org/en/21/orm/queryguide/api.html#populate-existing): refresh state rather than relying on identity-map values after locking.
- [Feature 02 plan](../plans/R1-feature-02-workspaces.md)
- [Authentication ADR](ADR-003-authentication.md)
