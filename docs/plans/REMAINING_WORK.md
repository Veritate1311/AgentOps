# Remaining AgentOps work — 22 December 2026

After the initial Knowledge/RAG and Governance increments, **11 major implementation workstreams remain**. This is an engineering grouping of the full product backlog, including completion of partial modules. Each workstream requires smaller scoped increments; it is not a count of tickets or an estimate of equal effort.

The full baseline remains Product Overview v0.3, BRD, PRD, SRS, Architecture Decision Register and Delivery Plan. A completed initial increment is not full-release acceptance. End-to-end functional testing will follow feature completion by owner direction; backend/migration/build checks continue during implementation.

| # | Remaining workstream | Current starting point and remaining behavior |
| --- | --- | --- |
| 1 | Complete agent RAG | Source/document/permission/retrieval/citation UI and backend exist; browser acceptance remains deferred. Agent/version attachments and lexical runtime retrieval with references are implemented and code-verified; live-provider/browser acceptance remains deferred. Remaining: approved semantic/hybrid retrieval, broader parsing/connectors, freshness/retention and retrieval evaluation. |
| 2 | Tool invocation and MCP | Catalog, versions, native grants and two manual local built-ins exist. Build mediated HTTP/data/knowledge invocation, credential custody, timeouts/retries/side-effect controls, runtime tool calling and authorized MCP connections/discovery. |
| 3 | Governance, guardrails and approvals | Exact-action approval queue, separate review, expiry and one-time resume now exist for fixed local built-ins. Remaining: runtime/external adapters, configurable policy definitions/versioning, safety/DLP/PII controls, autonomy boundaries and kill switch. |
| 4 | Phoenix observability and telemetry | Private native run history, summaries and persisted details exist. Add real OTel/Phoenix spans, trace investigation/correlation, external telemetry contracts, redaction, comparisons/replay/export and operational alerts. |
| 5 | Agent configuration and lifecycle completion | Native/external registry, forms, immutable versions and comparison exist. Complete governed prompt/tool/knowledge/policy bindings, prompt lifecycle, clone/templates/manifest import-export and publication/release semantics. |
| 6 | Advanced runtime and execution controls | A bounded single-process LangGraph Playground model path exists. Add governed multi-step/tool/retrieval execution, durable queues/state, retry/fallback/timeouts, production invocation interfaces, schedules/webhooks and later subagent/agent-to-agent capabilities. |
| 7 | Deployments and release management | Immutable configuration versions exist. Build environments, immutable releases, promotion/approval gates, deployment execution, health/drift, pause/rollback and later independent/canary/scheduled hosting. |
| 8 | Evaluations and experiments | Navigation/planning exists. Build versioned datasets/cases, evaluator definitions, experiments/results, version/baseline comparisons, regression thresholds and release quality gates. |
| 9 | Cost, usage, budgets and quotas | Native run usage is recorded where reported, with missing values labelled unknown. Build price versions, cost attribution/estimates, dashboards, budgets/alerts/hard limits, rate/token quotas and later routing/cache/forecast/showback. |
| 10 | BYO agent integration adapters | External-agent metadata registration exists with truthful unsupported coverage. Implement concrete invocation/telemetry/evaluation contracts for selected integration modes, measured health/usage and appropriate enforceability/independent hosting. |
| 11 | Administration, audit and operational readiness | Authentication, membership, invitations and backend audit recording exist. Complete audience-approved audit presentation, platform administration/API keys/policies/environment controls, service health, retention, backup/restore, operational runbooks and cross-cutting production security/reliability gates. |

Some workstreams depend on each other: tool side effects require governance/approval controls; native tool/RAG execution needs version-pinned configuration and live authorization; deployment/evaluation gates need reproducible supported execution. External providers and cloud services still need their corresponding access/architecture/cost approvals. Browser/end-to-end, live-provider and full-release acceptance evidence remain separate delivery gates.

## Document inconsistencies retained for owner reconciliation

The reference-driven delivery proposal labels Evaluations EV/R8 and Deployment DP/R7, while the Product Overview places evaluation/quality at R7 and deployment/releases at R7+. The original Delivery Plan combines evaluation and release management at R7. This backlog preserves all of those capabilities without silently redefining the release baseline. Source architecture choices for semantic/hybrid retrieval remain open; the approved lexical increment does not settle that broader decision.

Agents.md still describes repository initialization while the repository contains approved feature ADRs and implemented increments. Specific owner approvals and feature ADRs establish the current implementation scope; the full-product governance and approval rules remain applicable.
