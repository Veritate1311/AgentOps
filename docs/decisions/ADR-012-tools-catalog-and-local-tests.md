# ADR-012 — Versioned tools, grants and read-only local tests

Status: owner authorized the next Tools & Integrations feature and separate push on 21 December 2026, with browser review explicitly deferred. Implement this increment on the existing application/database stack. No HTTP/database/MCP invocation architecture or paid model usage is approved by this change.

Add a workspace-scoped catalog with schemas, ownership, risk/effect, enabled state and immutable versions. Admin manages contracts and grants; active members read. Admin and Agent developer may test a fixed read-only built-in only when an explicit current-version native-agent grant permits it. Admin does not bypass grants. Updates invalidate prior version reviews. Revocation/disablement/archival and stale versions block tests.

Use maintained Draft 2020-12 validation for bounded inline contracts. References are not accepted, and catalog validation does not retrieve network/file schemas. Built-in schemas/operation identity are fixed. Non-GET/HEAD HTTP metadata is conservatively classified as write and requires approval. High-risk or write capabilities fail closed because the sensitive-action approval engine is not implemented.

Implement only UTC time and text statistics as manual local tests, with argument-schema and per-agent encoded-byte limits. These fixed operations have bounded input, perform no model/external/database calls, and accept no executable code. Persist retry-safe results without raw input text, and record safe attempted/completed decision metadata. Native Playground tool calling remains disconnected.

HTTP/database/knowledge/MCP entries are validated metadata contracts, not live integrations. There are no credential fields, health probes, SQL execution, MCP discovery, arbitrary plugins or external side effects. Label the module Partial and distinguish a configured grant from a working connection. An invocation adapter, mediated approval path and further runtime controls require their own design before external operations are enabled.

Reuse workspace locks, uniqueness, optimistic versions/revisions, session/Origin/CSRF protection and audit recording. A database trigger prevents updates to saved tool snapshots; a database owner can still alter schema. No delete endpoints are offered. JSON Schema validation adds one necessary maintained dependency with its resolved packages pinned. Browser testing is deferred by owner instruction; backend/integration tests and build checks are required before this feature commit/push.
