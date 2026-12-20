# R2 — Agents, configuration and versions

## Implemented scope

This increment implements the owner-approved registry/configuration proposal in REFERENCE_DRIVEN_DELIVERY.md. It preserves the approved Next.js/TypeScript, FastAPI, PostgreSQL, SQLAlchemy/Alembic and same-origin session architecture and Midnight Navy/Soft Lavender palette. It introduces no new dependency or paid service.

Use **Agents & Registry** in the workspace sidebar or **Open agent registry** on the dashboard. The registry includes search by name, native/external, lifecycle, risk and owned-by-me filters, paginated results and a proper empty state. The live database is not seeded with demo agents.

### Native agent

Create agent → Basics (name, description, owner, risk, tags) → Configuration (instructions, model deployment reference, temperature, output limit) → Review → Save draft. Open the resulting record's Overview, Configuration and Versions sections. Save configuration explicitly; create an immutable snapshot separately. Reload latest recovers from a stale edit after user confirmation.

Model references are declared metadata for a future connection to a model deployment, not a verified model catalog or provider credential. Saving/creating a version never invokes a model, deploys an agent or starts a run. Native records are labeled Configuration only; execution is Not enabled, telemetry Not verified and policy enforcement Not enforced. No unimplemented tool/knowledge/policy controls are offered as working features.

### External agent

Register external agent → Basics → Framework/platform, optional HTTPS endpoint and declared capabilities → Review → Register. Existing application infrastructure is not migrated. The record is labeled Registered / Not connected, with no latency, costs or healthy/enforced status fabricated. Declared traces/usage/evaluation/invocation support is not verified capability coverage.

Registration performs no outbound request. Endpoint metadata rejects userinfo (including empty userinfo), query parameters, fragments, non-HTTPS URLs, local IP literals and localhost. Future invocation adapters must separately validate actual resolved destinations, redirects, authentication and network policy; metadata validation is not a universal SSRF solution. Do not put credentials in endpoint paths, instructions, descriptions or other registry fields. No credential field is introduced.

## Ownership and permissions

| Capability | Active Admin | Active Agent developer | Active Approver / Viewer |
|---|---|---|---|
| List/read agents and immutable versions in own workspace | Yes | Yes | Yes |
| Create/edit/archive/restore agent configuration | Yes | Yes | No |
| Create versions | Yes | Yes | No |
| Assign another active workspace member as owner | Yes | No | No |
| Edit a record while retaining its existing owner | Yes | Yes | No |
| Enter another workspace or obtain global privileges | No implicit access | No | No |

Ownership is attribution, not a permission grant. New owners must be active/onboarded members of the same workspace. A global platform admin without an active workspace membership has no agent-content access. Permission and current membership are read from the backend for every request. UI state cannot authorize a write.

Names are case-insensitively unique within a workspace, including archived agents. Agent type is immutable. Native lifecycle is draft/archived; external lifecycle is registered/archived. Archive preserves the record/history and does not claim to disable an external service. Restore selects the type's draft/registered state. There is no delete, publish, deployment or execution API in this increment.

## Version semantics and safety

Agent is the working configuration. AgentVersion is a separate immutable snapshot with a per-agent sequence, schema version 1, author, timestamp and note. It contains name, description, kind, owner ID, risk, tags and the validated configuration. A version is not a production release. Configuration-schema validation does not prove endpoint/model connectivity or evaluator quality.

Create a version from saved changes, inspect a snapshot, and compare two loaded versions field by field. Role/status metadata is not inferred from model output. Old snapshots do not change when working configuration is edited. The version history is bounded and supports older-page loading, and details are fetched on demand rather than returning every prompt in the list response.

There is no version update/delete API. A PostgreSQL BEFORE UPDATE trigger rejects direct version-row updates, including note changes; an administrative database owner can still change/drop schema, so this is not an external tamper-proof audit store. Migration rollback removes the new registry tables; take backups before rollback on real data. Existing foundation records are preserved.

Create-agent and create-version requests require a request UUID. Repeating the same request returns the persisted result; reusing it for another body/actor conflicts. The client preserves keys on retries. Updates/version creation require expected_revision. All writes lock the parent workspace before reading membership, and updates increment the revision. Concurrent stale writes return 409 instead of overwriting changes; names and request keys also have database uniqueness constraints. Publishing duplicate snapshots without saved changes is rejected.

Agent-related audit events contain record IDs/revisions only, not instructions, endpoint credentials or configuration payloads. The audit UI remains deferred.

## API inventory

All endpoints require an active server-side session and workspace membership. Mutations also use existing exact-Origin and CSRF checks. Unknown fields are rejected.

- GET/POST /api/workspaces/{workspace_id}/agents
- GET /api/workspaces/{workspace_id}/agent-owners — safe member names/IDs; assignment choices scoped to caller's role
- GET/PATCH /api/workspaces/{workspace_id}/agents/{agent_id}
- GET/POST /api/workspaces/{workspace_id}/agents/{agent_id}/versions
- GET /api/workspaces/{workspace_id}/agents/{agent_id}/versions/{version_id}

List agents: search (100 chars), kind/lifecycle/risk, exact owner_id, limit 1–100 (default 25), offset. Stable updated-time/ID ordering; results reflect current records, not an immutable paginated snapshot. Version history uses descending sequence and before/limit pagination (default 50, maximum 100). Agent/version IDs are UUIDs. Cross-workspace agents or versions never return content.

## Verification and review

Apply Alembic migrations from backend and build/start the frontend as in README.md. Existing user/workspace data is retained. Verification uses isolated agentops_test/agentops_e2e/agentops_migrations databases; the test backend cleans up agent versions before agents and never runs in production. The migration check verifies both historical-data preservation and the actual PostgreSQL version-update trigger.

Backend tests cover native/external records, truthful coverage, no outbound registration, unsafe endpoint metadata, owner/role/isolation/revocation checks, CSRF, retry conflicts, version history/immutability, archiving, literal search and PostgreSQL concurrency. Browser tests exercise the native draft, two versions, configuration comparison, stale edit recovery, external registration, filters and Viewer read-only behavior on desktop and mobile.

Reference mapping: Product Overview §5 RG/AB/BY, PRD §4 RG/AB and §5 Agent Studio, SRS FR-RG-01–06 and AB, Delivery Plan §2 R2. The current owner directive brings external metadata registration forward from the original R10 adapter roadmap. Public reference sources and reviewed patterns are in REFERENCE_DRIVEN_DELIVERY.md; authenticated vendor consoles were not used.

Models connection configuration and the approved local LangGraph Playground increment are now implemented; see MODELS.md and PLAYGROUND.md. Live Azure verification remains pending. Remaining: BYO invocation and telemetry contracts, ingestion credentials, tools/knowledge/governance integrations, deployment releases and cost/evaluation data. Azure spending and hosting remain separate approvals. Microsoft live authentication and live Resend inbox verification remain outstanding. No main merge is implied by feature verification.
