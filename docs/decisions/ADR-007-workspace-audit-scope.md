# ADR-007 — Explicit workspace audit attribution and safe read projection

Status: implementation decision within the owner-authorized R1 dashboard/audit increment, 19 December 2026. No new role, infrastructure, release acceptance or main merge approval.

Workspace audit evidence needs a dedicated tenant identifier; resource strings and arbitrary JSON are not safe read-time isolation boundaries. Add nullable workspace_id with a workspace/time/ID index, explicitly attach it to new scoped writes/denials, and backfill only unambiguous historical records. Existing global authentication rows remain outside workspace audit APIs.

Dashboard access requires active membership. Audit access requires an active Workspace admin membership, using current backend data on every request. Global operational appointments do not implicitly expose a project's audit evidence. Lower workspace roles see their dashboard without invitation/admin activity data.

Audit responses use a whitelist projection rather than returning raw details. Include actor name/ID, action/result/time, workspace and safe resource IDs, correlation ID, role/status changes, field names changed and safe UUID references. Exclude arbitrary JSON, email payloads, credentials, provider error bodies and free-text before/after values. Avoid a CSV/export endpoint in this scope. Read failures are audited; successful list browsing does not create self-referential audit noise.

Use keyset pagination on (created_at, id) with scope/filter-bound cursor validation and a fixed browser-selected time window. This avoids new dependencies and preserves membership revocation checks. Retention, external immutable storage and global audit administration remain later approved operational decisions.

See [the implementation plan](../plans/R1-feature-03-dashboard-audit.md) for requirements and verification.

## Owner revision — audit presentation deferred

The engineering owner has deferred the audit UI until the core platform and its intended audience are defined. Sidebar/dashboard audit links and the technical event feed are removed. Existing /audit page URLs return to the workspace dashboard. Dashboard responses no longer include audit records. Backend recording, storage, restricted internal read APIs and permission/redaction tests remain intact. Historical screenshots describe the earlier implementation, not current navigation. See docs/plans/REFERENCE_DRIVEN_DELIVERY.md for the next proposed registry increment and approval gates.
