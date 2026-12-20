# R1 Feature 03 — Dashboard and workspace audit history

## Review the feature

Start the existing local PostgreSQL service, apply migrations, then start FastAPI and Next.js as described in README.md. Sign in and open a workspace.

- **Dashboard** is the workspace landing page and first sidebar destination. It shows real active-member counts and your role. Admins also see pending invitations, email sends needing attention, and the five latest workspace events from the last seven days. Quick actions open members/invitations, settings and audit history.
- **Audit** is visible to active workspace Admins. Filter by action, result, period and exact correlation ID; apply/clear filters; refresh; use previous/next pages; inspect an event; copy its correlation ID.
- Events show UTC time, actor, action, result, event/workspace/resource/correlation IDs and recorded role/status changes. Name/description field changes are identified without returning their free-text contents. Arbitrary audit details and email/provider payloads are excluded.
- No matching events, backend/network failures and loading have explicit UI states. Retry works without reauthentication when the session remains valid. Expired/revoked membership is checked by the backend on each request.

This increment has no agent/run/deployment/cost data because those releases are not implemented yet. It adds no demo data to the live application. Screenshots and automated test identities are confined to the test databases.

## Permissions

| Capability | Active workspace Admin | Other active workspace member | Global platform admin without workspace Admin membership |
|---|---|---|---|
| Open dashboard and view active member count/own role | Yes | Yes | No |
| View invitation metrics/recent administrative events | Yes | No | No |
| List/filter/read workspace audit events | Yes | No | No |
| Modify/delete audit events through UI/API | No | No | No |

The backend role identifier remains `Workspace admin`; the UI displays Admin. Workspace metadata administration and access to a project's evidence are separate permissions. A revoked, denied or pending membership never grants dashboard/audit entry. Attempts to read another workspace's evidence return no event data and generate scoped denial evidence where a valid workspace identifier was supplied.

## APIs

| Endpoint | Behavior |
|---|---|
| GET /api/workspaces/{id}/dashboard | Recorded counts; admin-only invitation/activity fields |
| GET /api/workspaces/{id}/audit | Read-only scoped event page |
| GET /api/workspaces/{id}/audit/{event_id} | Safe event detail projection; other-workspace IDs return no evidence |

Audit filters: `limit` 1–100 (default 25), `cursor` event UUID, exact `action`/`result`, timezone-aware `since`/`until`, exact UUID `correlation_id`. Pagination orders by event time and ID descending. A cursor must exist within the current workspace and filters; changing filters resets pagination. The UI freezes its date window while paging and refreshes it on Apply/Clear/Refresh. No export or mutation endpoint exists.

## Migration and historical evidence

Migration c385a1d2927b adds a nullable workspace identifier and composite read index to audit_events. New workspace writes and denials explicitly record the identifier. Existing records are backfilled only if their resource matches an existing workspace and their action is a known workspace/membership/invitation action or workspace-access event. Global authentication and ambiguous historical events remain unscoped and are not shown in this viewer. No audit rows are deleted by upgrade or downgrade.

As with existing actor identifiers, workspace audit attribution has no cascading foreign key. Evidence survives future removal of entities. External immutable storage, retention, global audit administration and deletion policies require later operational decisions. This UI does not claim that a privileged database operator cannot change audit data.

## Validation and remaining work

See docs/evidence/dashboard-audit/ for browser screenshots and verification. Backend tests cover real scoped changes, denial, revocation, global-admin non-membership, safe details, date/UUID bounds, stable pagination and cross-workspace cursors/details. Migration checks seed legacy events and verify conservative backfill and downgrade preservation. Desktop/mobile tests exercise real application APIs, filters/pages/details, an empty result, temporary backend failure/retry and a lower-role account.

No additional dependency, cloud service, paid resource or live email send is part of this increment. Resend remains integrated from Feature 02, but live key/inbox acceptance is still a separate unverified check. R1 service credentials, environment/feature flags and remaining deployment readiness are not completed by this increment. R2 agent registry/configuration creation is the next product module after the remaining foundation scope is resolved.

## Owner revision — audit presentation deferred

The engineering owner has deferred the audit UI until the core platform and its intended audience are defined. Sidebar/dashboard audit links and the technical event feed are removed. Existing /audit page URLs return to the workspace dashboard. Dashboard responses no longer include audit records. Backend recording, storage, restricted internal read APIs and permission/redaction tests remain intact. Historical screenshots describe the earlier implementation, not current navigation. See docs/plans/REFERENCE_DRIVEN_DELIVERY.md for the next proposed registry increment and approval gates.
