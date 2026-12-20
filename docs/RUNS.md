# Observability & Runs — native investigation increment

## Implemented

Open Observability & Runs in your workspace to investigate your native Playground history. Search run ID, session ID or execution-time agent name; filter agent, run status and the last 7/30/90 days or all recorded history. Results are paginated in stable descending start-time/ID order. Explicit refresh reloads recorded status and does not restart an execution.

Summary cards show matching run count, completed count, failed/interrupted count and average recorded execution duration. Counts cover all matching records, not just the displayed page. Cancelled runs are not counted as failures. Timing with missing values is excluded from the average. Duration is total recorded execution time, not a model-span latency measurement.

Open a run to inspect its pinned version or draft revision, model deployment/connection revision, actor identity, session, duration, reported tokens, safe failure explanation, recorded input/output and lifecycle timestamps. A direct link opens that exact private Playground session; another link opens the agent's current registry page. The current agent configuration may differ from the run's pinned configuration.

Lists do not include conversation text. Details display recorded input/output as plain text, not executable markup. Unknown usage remains Unknown; valid reported zero remains zero. Costs are Not calculated. Interrupted hard-crash records use the time recovery was recorded; missing actual duration remains Unknown. Refreshing/listing applies the existing stale-worker recovery rules from PLAYGROUND.md.

## Scope and permissions

The owner authorized this next feature on 21 December 2026, following the completed Playground commit/push. Existing private-session access remains unchanged: active onboarded members see only their own records. Another workspace Admin cannot inspect your conversations. A platform Admin without membership cannot enter the workspace. Revoked or expired access is rejected server-side. Agent dropdown choices include up to 100 current agent names with your own run history; row/search names retain execution-time names.

No new service, provider call or dependency is needed. A composite workspace/owner/start-time/ID index supports history queries. The additive Alembic migration creates the index; its rollback preserves run/session data. Results reflect the current database rather than a frozen paginated snapshot, so new records can shift offset pages.

## APIs

- GET /api/workspaces/{workspace_id}/runs
- GET /api/workspaces/{workspace_id}/runs/{run_id}

List parameters: search (maximum 100 characters), status (running/completed/failed/cancelled/interrupted), agent_id (UUID), period (7d/30d/90d/all), limit (1–100, default 25), offset (0–1,000,000). Search treats wildcard characters literally. Default period is the last seven days. Responses contain private native-run metadata, matching summaries and scoped agent filter choices. List responses exclude prompts, outputs and credentials.

Detail lookup scopes both run and session to the requesting user/workspace, returning 404 for unavailable records without disclosing their existence. It returns stable actor ID/current display name, pinned execution identity, recorded input/output, safe usage fields and a start/terminal timeline when those timestamps exist. Credential values/references and endpoint URLs are omitted from this investigation response. Trace identifiers are null and traceCoverage is not_collected.

## What remains open

This first R4 increment is not full Phoenix observability. There are no model/tool/retrieval spans, verified external-agent telemetry, trace search/ingestion, exports, operational alerts, run replay or workspace-wide conversation audience in this change. The sidebar marks the module Partial. Do not infer enforcement or telemetry merely because an external agent was registered.

SRS FR-OB-01 is partially covered through run-to-agent/configuration/actor correlation; a true trace identifier is pending. FR-OB-03 has execution duration, reported usage and failure investigation; tool activity awaits tool invocation. Native search/filtering contributes to FR-OB-04; trace/export/retention requirements remain open. Phoenix hosting/instrumentation and any expanded observability permissions require the corresponding architecture/access decisions. Audit presentation remains deferred.

The [Phoenix sessions reference](https://arize.com/docs/phoenix/tracing/llm-traces/sessions) informed the run → conversation investigation journey. AgentOps does not claim Phoenix span/session integration from this UI reference. Other primary source mappings are in plans/REFERENCE_DRIVEN_DELIVERY.md.

## Verification and review

Tests use isolated PostgreSQL/SQLite and the guarded offline browser provider. They cover filtering, all-result metrics, pagination, literal search, unknown versus zero, frozen identity, private ownership including another Admin, cross-workspace lookup, Viewer history/revocation, invalid filters and stale recovery. Desktop/mobile browser tests exercise real LangGraph-generated test records, failure inspection, exact session navigation, empty filters and another member's denial.

See [browser evidence and executed checks](evidence/runs/verification.md). Live Azure execution remains disabled pending approved access/usage. No main merge or broader operational release is implied.
