type ProductModule = {
  slug: string;
  label: string;
  status: "Available" | "Partial" | "Next" | "Planned";
  summary: string;
  capabilities: readonly string[];
  dependency: string;
  next: string;
};

export const productModules: readonly ProductModule[] = [
  {
    slug: "models", label: "Models & Model Management", status: "Available",
    summary: "Manage the model deployments your agents will use.",
    capabilities: ["Workspace model connections", "Provider and deployment configuration", "Credential references and connection status", "Model selection in agent configuration"],
    dependency: "Provider, credential-reference and role design requires approval before implementation. Model access and usage limits must be configured before paid calls.",
    next: "Approve the Azure OpenAI connection design, then build the persisted catalog and agent model selection.",
  },
  {
    slug: "playground", label: "Playground", status: "Available",
    summary: "Test saved agent configurations and inspect real responses.",
    capabilities: ["Agent and version selection", "Conversation sessions and streamed responses", "Run status, errors and cancellation", "Latency, token usage and recorded costs"],
    dependency: "Requires model connections and an approved native runtime. Saving an agent draft does not enable execution.",
    next: "Connect one approved model deployment, then implement and verify one native execution path.",
  },
  {
    slug: "tools", label: "Tools & Integrations", status: "Partial",
    summary: "Register capabilities and control which agents may use them.",
    capabilities: ["Built-in, HTTP and database tool registry", "Input/output schemas and credential references", "Per-agent grants and sensitive-action approvals", "Connection health and optional MCP integration"],
    dependency: "Requires a tool contract, secure invocation controls and grants before agents can invoke registered capabilities.",
    next: "Implement the tool catalog and grants, then introduce a controlled invocation path.",
  },
  {
    slug: "knowledge", label: "Knowledge", status: "Partial",
    summary: "Manage approved sources for access-aware agent retrieval.",
    capabilities: ["Sources, permissions and text/Markdown uploads", "Ingestion status and immutable document revisions", "Keyword retrieval and exact source citations", "Versioned agent attachments and authorized Playground RAG"],
    dependency: "Source access, keyword retrieval and pinned agent RAG are implemented. Live generation requires separately approved model execution.",
    next: "Add approved semantic/hybrid retrieval, broader document formats and retrieval-quality evaluation.",
  },
  {
    slug: "deployments", label: "Deployments & Versions", status: "Partial",
    summary: "Preserve agent configurations and later release them to deployment targets.",
    capabilities: ["Immutable configuration versions — available in Agents & Registry", "Deployment targets and release creation — planned", "Promotion requests and approval checks — planned", "Rollbacks, disable actions and deployment history — planned"],
    dependency: "Configuration versioning works today. Deploying a release requires an approved runtime, hosting target and promotion policy.",
    next: "Use agent version history now. Deployment execution follows the runtime and environment design.",
  },
  {
    slug: "runs", label: "Observability & Runs", status: "Partial",
    summary: "Inspect executions, failures, traces and sessions from real runtime data.",
    capabilities: ["Execution search and status filters", "Trace and span detail", "Session, latency and error analysis", "External-agent telemetry coverage"],
    dependency: "Requires recorded executions or authenticated external telemetry. Registered external agents currently report Not connected.",
    next: "Instrument the first execution path and confirm the Phoenix/telemetry integration contract.",
  },
  {
    slug: "evaluations", label: "Evaluations", status: "Planned",
    summary: "Compare agent versions against datasets and detect regressions.",
    capabilities: ["Versioned datasets and test cases", "Evaluator configuration", "Experiments and case-level results", "Baseline comparisons and quality gates"],
    dependency: "Requires reproducible execution and evaluator contracts. A saved configuration version is not evaluation evidence.",
    next: "Implement datasets and deterministic checks once the execution path is working.",
  },
  {
    slug: "governance", label: "Governance & Approvals", status: "Partial",
    summary: "Review sensitive actions and apply policies where AgentOps mediates execution.",
    capabilities: ["Exact-action approval requests", "Policies and effective permissions", "Violations and review evidence", "Emergency execution controls"],
    dependency: "Workspace access permissions already work. Agent-action enforcement requires a mediated runtime or gateway; telemetry alone cannot block external actions.",
    next: "Extend the local exact-action approval path to approved invocation adapters and versioned policies.",
  },
  {
    slug: "costs", label: "Cost & Usage", status: "Planned",
    summary: "Understand recorded usage and manage operating limits.",
    capabilities: ["Token and provider usage", "Estimated costs and price versions", "Workspace budgets and quotas", "Agent and environment breakdowns"],
    dependency: "Requires usage records and price metadata. Missing usage is unknown, rather than zero; estimates are distinct from provider invoices.",
    next: "Record usage with the first model execution, then add price-based estimates and limits.",
  },
] as const;

export function findProductModule(slug: string) {
  return productModules.find(module => module.slug === slug);
}
