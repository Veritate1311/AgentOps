# Reference-driven AgentOps delivery — 20 December 2026

## Status and decision boundary

Engineering owner directs accelerated development using established reference platforms, preserving existing work, approved stack and palette. Audit UI is explicitly deferred until the core platform and its audience are defined; backend evidence recording is retained. This document is an implementation proposal, not a claim that referenced capabilities already work in AgentOps or a production readiness certification.

Reviewed in order: Product Overview v0.3, BRD, PRD, SRS, original Architecture Decision Register, Delivery Plan, current approved ADRs and implementation. Existing authenticated workspaces, roles, invitations, Resend integration and dashboard are the starting milestone. Microsoft live authentication and Resend real-inbox verification remain outstanding. Registry/configuration/immutable versions are implemented and verified in commit f611ed5. Models connection metadata is implemented under owner-approved ADR-009. The initial local native Playground is implemented under ADR-010; the initial private native run-investigation UI/API is implemented under ADR-011. The initial Tools catalog/grants/local-test increment is implemented under ADR-012, with browser review deferred by owner direction. The initial R6 Knowledge backend adds source grants, immutable text revisions, local ingestion, lexical search and citations; its Knowledge UI is now implemented with source permissions, uploads/history, retrieval and citations; native-agent integration and deferred browser acceptance remain pending. End-to-end functional testing is deferred until features are complete by owner direction on 21 December 2026; backend/migration/build checks continue locally. The CI browser opt-in change is preserved on local feature/ci-defer-e2e pending workflow-capable GitHub credentials; this backend push uses [skip ci] to defer all Actions checks for this push. See REMAINING_WORK.md for the grouped backlog. Live Azure verification, Phoenix spans, external telemetry and external tool invocation remain outstanding.

Full documented R1–R10 delivery cannot responsibly be guaranteed in two days. Treat two days as a timebox for a narrow pilot; the full product scope remains intact. No cloud purchase/provisioning or paid model calls are authorized by this proposal.

## Reference evidence and reuse policy

Public official documentation, public repository READMEs and available UI image references were inspected. Authenticated vendor consoles were not accessed and their workflows were not interactively tested. Links below are evidence sources, not dependencies to install. Do not copy proprietary code/assets. Review license and version-specific APIs before reusing any open-source implementation.

| Reference | Reviewed source | Patterns to adapt |
|---|---|---|
| Microsoft Foundry | https://learn.microsoft.com/en-us/azure/foundry/what-is-foundry | Workspace/project shell; agent configuration with models/tools/knowledge; test context separate from published configuration |
| LangSmith | https://docs.langchain.com/langsmith/deploy-overview | Separate agent definition, runtime and hosting; versioned deployment targets; execution/diagnostic drill-down |
| Microsoft Agent 365 | https://learn.microsoft.com/en-us/microsoft-agent-365/admin/agent-365-overview | Central inventory, agent ownership/classification, lifecycle and access/governance context |
| AWS Agentic Governance Platform | https://github.com/aws-samples/sample-agentic-governance-platform | Registration wizard; inventory distinct from invocation access; mediated tool-policy enforcement; explicit external instrumentation limits |
| Phoenix | https://arize.com/phoenix/ and https://github.com/Arize-ai/phoenix | Trace list → trace/span hierarchy → timing and model/tool metadata; instrumentation rather than migration of external applications |
| Langfuse | https://langfuse.com/docs/observability/overview and https://github.com/langfuse/langfuse | Trace/session hierarchy; latency, usage/cost and metadata filters; trace detail UI reference: https://langfuse.com/images/docs/tracing-overview.png |
| Opik | https://www.comet.com/docs/opik/evaluation/overview and https://github.com/comet-ml/opik | Dataset cases → experiment → case-level results → version comparison and regression investigation |

The AWS repository explicitly says it is a sample, not intended for production use. Its README also distinguishes automatic instrumentation of its deployed runtime from other registered platforms, and registration from future automatic inventory discovery. Borrow the separation of concerns, not unsupported production/enforcement claims or an AWS migration. Phoenix remains the preferred observability candidate; studying Langfuse/Opik does not authorize running three telemetry/evaluation backends.

## Reconciled navigation and implementation gaps

| Proposed module | Existing approved label / decision | Reference | Requirement mapping and current gap |
|---|---|---|---|
| Dashboard | Dashboard | Foundry / Phoenix | PRD PF and Overview §6; workspace counts exist, agent/runtime health metrics need actual run data |
| Agents & Registry | Agents | Foundry / Agent 365 | PRD RG/AB, SRS FR-RG-01–06; next proposed build: registry, configuration, immutable versions |
| Models | New dedicated placement, currently an agent configuration concern | Foundry | AB/model configuration and later model administration; approve dedicated sidebar placement and provider contract |
| Playground | Playground | Foundry / LangSmith | RT/R3; needs approved runtime, model access and real streamed execution |
| Tools & Integrations | Same label | Foundry / AWS AGP | TL/R5 and MCP/R9; schema/grants/secret references before invocation; optional MCP |
| Knowledge | Knowledge | Foundry | KB/R6; ingestion, source ACLs, index and retrieval testing not implemented |
| Deployments & Versions | Deployments; agent Versions tab retained | LangSmith | DP/R7 and RG immutable versions; a saved configuration is not a deployed release |
| Observability & Runs | Runs | Phoenix / Langfuse | OB/R4; instrumented runs, traces/spans and diagnostics; Phoenix adapter not implemented |
| Evaluations | Evaluations | Opik | EV/R8; versioned datasets, evaluator definitions and experiment runs not implemented |
| Governance & Approvals | Governance | Agent 365 / AWS AGP | GV/R5; manual exact-action approval and one-time local built-in resume implemented; external/runtime mediation and broader policies pending |
| Cost & Usage | Same label | Phoenix / Langfuse | CU/R8; recorded usage + versioned price metadata; estimates distinct from invoices |
| Audit Logs | Deferred by owner | Audience-specific design later | FR-PF-04/06 recording remains; present categories/filters/audience postponed |
| Administration | Existing profile-menu workspace settings/members | Agent 365 | Keep contextual settings in profile menu; separate platform-admin area requires approved global-admin scope |

Owner update, 20 December 2026: show the requested modules in navigation now. Each destination explicitly states its implemented/planned status and dependencies; these planning screens must not imply completed operational functionality. Retain approved navy/lavender tokens and familiar tables, forms, drawers, status chips and context selectors. Native creation remains configuration-based, without a workflow canvas. Proposed merged navigation labels are design reconciliation; they do not change release acceptance or authorize new infrastructure.

## Next proposed vertical feature: Agent registry and configuration

Reference: Foundry agent configuration and Agent 365 inventory. Traceability: PRD §4 RG/AB and §5 Agent Studio; SRS FR-RG-01–06 and AB; Delivery Plan §2 R2. The original plan places full BYO adapters in R10; the owner's current directive prioritizes BYO. Bring metadata registration forward explicitly, while treating invocation/telemetry/enforcement adapters as separate tested contracts.

Screens and interactions:

1. Registry: searchable table, native/external type, owner, lifecycle, risk, latest version and integration coverage. Filters only for implemented, meaningful fields; clear empty/loading/error states.
2. Create native agent: Basics → Instructions & model reference → Review/save draft. Tools/knowledge/policy attachments become functional only when their backing catalogs exist. Do not pretend unimplemented grants exist.
3. Register external agent: identity, description, owner, framework/platform metadata, optional declared endpoint and claimed capabilities. No automatic outbound request at registration, and no bearer credentials in URLs or registry metadata.
4. Agent detail: overview/configuration and immutable versions with compare. Show the supported tabs first. A registered external agent starts as Not connected / telemetry not verified, not Healthy or Governed.
5. Version detail: immutable configuration snapshot with author/time, previous version comparison, validation result and clear draft/published distinction. Publishing a version is not deployment or execution.

Data: workspace-scoped Agent (UUID, type, name, owner user ID, description, tags, risk, lifecycle, optimistic revision) and immutable AgentVersion (per-agent unique sequence, schema version, validated configuration, author/time). Server validates active workspace membership; Admin/Agent developer may create/edit/version; Approver/Viewer read; no cross-workspace owner references or implicit global content access. Use existing PostgreSQL/SQLAlchemy/Alembic, auth/CSRF, audit recorder and same-origin API client. No new service needed for metadata/configuration.

Proposed APIs:

- GET/POST /api/workspaces/{workspace_id}/agents
- GET/PATCH /api/workspaces/{workspace_id}/agents/{agent_id}
- POST /api/workspaces/{workspace_id}/agents/{agent_id}/versions
- GET /api/workspaces/{workspace_id}/agents/{agent_id}/versions
- GET /api/workspaces/{workspace_id}/agents/{agent_id}/versions/{version_id}

Acceptance: create native draft and external registry record; edit/reload persisted data; create two immutable versions and compare; optimistic conflict handling; deny lower-role mutation/cross-workspace access; ensure external registration does not imply telemetry or enforcement; actual desktop/mobile browser journey. Conventional commits, CI and reviewable feature branch. No main merge without owner approval.

## Native and BYO capability contract

| Integration depth | What can be shown | What cannot be claimed |
|---|---|---|
| Registry metadata only | Declared owner/model/framework/endpoint and registration history | Working connectivity, latency, costs, trace coverage or enforced policies |
| Authenticated telemetry adapter | Received runs/spans/errors/usage with provenance and last-seen status | Blocking external tool/model calls outside AgentOps |
| Invocation adapter | Requests routed through AgentOps, timeout/error handling and recorded results | Control over work started directly in the external application |
| Mediated gateway/runtime | Enforced checks for operations actually routed through the gateway/runtime | Universal enforcement across unmediated paths |

Framework/infrastructure independence means documented adapters and standards, not automatically compatible payloads. For the legal example: register Contract Analysis, Due Diligence and Legal Research independently, preserve their runtimes, then attach a verified telemetry adapter to each. Unreported tokens/costs are Unknown, not zero. Approval requires mediation of the exact action; an observation event alone cannot enforce a policy.

## Proposed two-day pilot timebox (requires scope confirmation)

Day 1: complete registry/configuration/version journey, including native draft and external metadata registration, permissions, migrations and browser tests. Model endpoint/deployment/credential-reference contract follows before any paid call.

Day 2: target ONE approved execution path: native Playground against one configured Azure deployment, OR one external agent invocation/telemetry adapter. Persist real run status/output/latency and inspect one trace. Do not promise both paths plus evaluations, RAG, deployment orchestration, governance and FinOps in the same timebox. Scope external adapter early only after the owner supplies a real contract and approved access.

Daily cadence: one or two meaningful vertical slices, reusable components/API patterns, incremental conventional commits and CI; acceptance includes success, denial and failure paths plus browser evidence. Keep demo/sample data separate and explicitly labeled. Existing work is not restarted.

## Decisions needing owner approval before the corresponding implementation

Decision tracker update, 20 December 2026: registry/versioning, the Models provider/credential contract and local LangGraph are now approved and implemented. Phoenix integration, paid usage limits, hosting and the later integration contracts remain open; historical proposal bullets below describe their original review gates.

- Approve this registry/version data model and role matrix before the major new feature (Agents.md workflow steps 3–5).
- Confirm the two-day pilot's execution path and whether BYO metadata registration is prioritized ahead of its original R10 release.
- Confirm LangGraph as the native runtime rather than only a candidate, and Phoenix/OTel as the telemetry integration when execution begins. No extra Langfuse/Opik deployment is proposed.
- Approve Azure model/deployment access, usage limits and any hosting cost before calls/provisioning. Credentials stay private.
- Approve a concrete external agent request/response/stream/telemetry contract and credential scope before invoking it. Enforce destination/SSRF restrictions and expiry/scoped ingestion credentials; registration alone makes no network call.
- Confirm Models as a separate sidebar module and keep Administration contextual vs globally privileged. Audit UX/audience remains deferred.

These are concrete review gates, not additional product modules or changes to the approved core web/database stack. Scope confirmation is required by the existing engineering instructions; a two-day deadline does not silently approve unresolved architectures or cloud costs.
