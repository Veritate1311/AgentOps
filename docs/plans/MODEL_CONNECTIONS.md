# Next vertical slice — Models & Model Management

Status: approved by the engineering owner’s “Approve Models first” response, 20 December 2026. Implemented behavior and setup are documented in ../MODELS.md. Dedicated Models navigation was requested by the owner on 20 December 2026. This document does not approve cloud costs or execution. The Models screen now provides persisted connection configuration; live execution is a later increment.

## Proposed implementation

Start with workspace-scoped Azure OpenAI deployment connections using the existing Next.js/FastAPI/PostgreSQL stack. Admin manages connections; active workspace members read safe connection metadata. Credentials stay in backend environment variables under a dedicated model-credential namespace; database rows hold only the approved credential reference. Never return keys or arbitrary environment values to clients. Confirm the exact Azure SDK/API contract against current official documentation before coding it.

Persist a model connection name, Azure endpoint, deployment identifier, model label, credential reference, enabled status and optimistic revision. Distinguish configuration validity from verified connectivity. Database constraints provide workspace-unique names and retry-safe creates. Membership/CSRF checks and safe audit metadata reuse the foundation. No secret fields in browser forms or database snapshots.

Screens: searchable catalog with true empty/error states, add/edit connection, connection details and safe status. Replace free-text model references in native configuration with catalog selection while preserving existing drafts and snapshots. Define compatibility for old references before migrating them; do not silently rewrite historical versions.

## Proposed API surface

- GET/POST /api/workspaces/{workspace_id}/models
- GET/PATCH /api/workspaces/{workspace_id}/models/{model_id}
- GET /api/workspaces/{workspace_id}/model-credential-references — safe configured labels only, scoped by role

A live verification endpoint is a separate approval: its exact operation, network destination validation and whether it can incur token usage must be established first. Saving metadata must not make a paid model call. Model connections are not model training, provider-side deployment creation or a hosting purchase.

## Acceptance and sequence

Create/edit/reload a connection, reject duplicates and stale updates, isolate workspaces, prevent lower-role mutations, expose no credentials, select a connection in native configuration, preserve historical snapshots, and verify actual desktop/mobile journeys plus CI. After this slice, approve the native runtime and usage ceiling for real Playground sessions, persisted runs and execution errors.

Later dependencies remain explicit: Tools requires schemas/grants and controlled invocation; Knowledge requires approved storage/index/ACL design; Deployments requires runtime/targets/promotion policies. Audit presentation remains deferred. Reference mapping is in REFERENCE_DRIVEN_DELIVERY.md; original product scope remains unchanged.
