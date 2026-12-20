# ADR-008 — Workspace registry and immutable agent snapshots

Status: registry proposal approved by the engineering owner's instruction to start implementation, 20 December 2026. Scope: native configuration drafts, external metadata registration, ownership/lifecycle, immutable versions and comparison. No runtime, provider spend, BYO invocation adapter, deployment or main-merge approval.

Retain the approved application/database stack. Add workspace-scoped Agent and AgentVersion tables. Working records have optimistic revisions, normalized workspace-unique names and retry keys. Version sequences and retry keys are unique per agent; snapshots have schema version 1. Serialize writes on the workspace row so membership and owner checks use current authority. A PostgreSQL trigger rejects updates to version rows. No version update/delete or agent delete endpoint is offered.

Admin and Agent developer write; Approver and Viewer read. Only Admin reassigns ownership to a different active workspace member. Global administration does not imply workspace agent-content access. Ownership is attribution, not permission.

External registration is metadata-only and labeled Not connected. No network probe occurs during save. Native model references are unverified configuration values. Both types report execution disabled, telemetry unverified and policies not enforced. Integration depth is expanded only by subsequent approved and tested adapters.

Reuse existing forms/tables, navy/lavender tokens, same-origin API client, session/CSRF guard and backend audit recorder. Registration and versioning are fully persisted, with genuine empty/error/denied/conflict paths and isolated browser evidence. Audit presentation remains deferred.

See [AGENT_REGISTRY.md](../AGENT_REGISTRY.md) for API/validation semantics and [the reference-driven plan](../plans/REFERENCE_DRIVEN_DELIVERY.md) for source mapping and remaining decisions.
