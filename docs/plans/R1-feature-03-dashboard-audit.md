# R1 Feature 03 — Workspace dashboard and audit viewer

Implementation authorized by the owner's 19 December 2026 instruction to start the next increment after verifying the existing push. Base: merged PR #1, main commit bcc539e. Conventional feature commits; no main-branch merge authorized.

## Requirement and release boundary

Product Overview §6 “Home / workspace dashboard”; PRD §4 “PF — Platform foundation” and §8 “Quality and UX expectations”; SRS FR-PF-01/02/04/06 and NFR-SEC-01/02; Delivery Plan §2 “Release roadmap and measurable outcomes”, R1 platform foundation.

This increment supplies a workspace dashboard and usable workspace audit baseline. PRD/SRS tag broader searchable operational audit under R10; the small R1 viewer supports the existing foundation journey and does not implement that full operations module. Service credentials (FR-PF-03), environment/feature-flag configuration (FR-PF-05), operational hardening and outstanding provider verification remain separate work. This is not full R1 or full-product acceptance. R2 agent creation remains configuration-based.

## Behavior

- Dashboard uses recorded active member counts, current role, and admin-only pending-invitation/email-attention counts and recent activity. No agent, deployment, run, quality or cost counters are fabricated before those capabilities exist.
- Dashboard and Audit are primary workspace sidebar destinations; the sidebar selector/profile settings remain in the approved shell. Mobile uses the existing navigation drawer. The approved palette and reusable tokens remain unchanged.
- Active members may open their dashboard. Only an active Workspace admin membership permits audit reading; the visible label remains Admin. A global platform-administrator assignment alone grants no workspace audit evidence or dashboard entry.
- Admins filter by action, result, period and exact correlation ID, traverse cursor pages, inspect an event, and copy its correlation ID. Empty, loading, retry and denied states are implemented. No audit update/delete/export API is introduced.

## APIs and storage

- GET /api/workspaces/{id}/dashboard
- GET /api/workspaces/{id}/audit with limit (1–100), cursor, action, result, since/until timezone-aware dates and correlation_id.
- GET /api/workspaces/{id}/audit/{event_id}

Every endpoint checks the server-side session and current active membership. Detail reads are scoped before lookup, and cursor lookup is scoped to both workspace and applied filters. Stable descending (created_at, id) pagination avoids offsets and duplicate pages when newer events arrive.

Add nullable audit_events.workspace_id and an indexed (workspace_id, created_at, id) read path. New workspace changes and scoped denial events explicitly record that workspace context. Migration backfills only known workspace actions whose resource exactly matches an existing workspace. Global authentication records and ambiguous historical denials are not guessed into a workspace. Audit workspace/actor identifiers have no cascading foreign key, preserving evidence if entities are later removed; deletion/retention policy is still a separate governance decision.

The API returns an explicit safe projection. Arbitrary details, provider payloads/errors, email addresses, API keys and workspace free-text before/after contents are not serialized. Access role/status changes and safe UUID references remain inspectable. All audit endpoints are read-only; denied reads generate scoped audit evidence. Global authentication history is outside this viewer.

## Verification and remaining limitations

Test actual authorized writes, cross-workspace and lower-role denials, revocation, global-admin non-membership, sensitive-detail exclusion, stable paging/filtering, schema upgrade/backfill/rollback and desktop/mobile browser journeys. Test-only data/providers stay in isolated databases. No live email is sent as part of this increment. The owner-configured Resend key still needs its separately authorized real-provider acceptance test; a domain remains required for other recipients.

No new dependencies, paid infrastructure, runtime, or hosting provider. Local Colima/PostgreSQL are existing development services. Audit browsing adds no retention purge or immutable external audit storage; those deployment decisions remain open.

## Owner revision — audit presentation deferred

The engineering owner has deferred the audit UI until the core platform and its intended audience are defined. Sidebar/dashboard audit links and the technical event feed are removed. Existing /audit page URLs return to the workspace dashboard. Dashboard responses no longer include audit records. Backend recording, storage, restricted internal read APIs and permission/redaction tests remain intact. Historical screenshots describe the earlier implementation, not current navigation. See docs/plans/REFERENCE_DRIVEN_DELIVERY.md for the next proposed registry increment and approval gates.
