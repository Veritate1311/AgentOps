
# AgentOps — Engineering Instructions

## Product

AgentOps is a complete internal AI Agent Operations
Control Plane.

It supports:
- Configuration-based agent creation
- Bring-your-own-agent registration
- Agent registry and versioning
- Shared and independently hosted deployments
- Agent execution and Playground
- Built-in, HTTP, database and optional MCP tools
- Knowledge management and RAG
- Tracing and observability
- Evaluations and experiments
- Guardrails and human approvals
- Cost management, budgets and quotas
- Governance, RBAC and audit logging
- Administration and operational monitoring

The product has a full scope delivered through
phased releases. Do not treat the first release
as the complete product.

## Product boundaries

- No drag-and-drop workflow builder.
- No n8n/Dify-style automation platform.
- Agent creation is configuration-based.
- MCP is an optional integration mechanism.
- Phoenix is the preferred observability candidate.
- LangGraph is the preferred native runtime candidate.
- BYO agents may have different governance guarantees
  depending on their integration method.

## Documentation

Before making design decisions, inspect the project
documents in this repository.

Read the Product Overview first, followed by:
BRD, PRD, SRS, Architecture Decision Register,
and Delivery Plan.

The documents define the intended full product.
Report inconsistencies instead of guessing.

## Engineering workflow

1. Understand the requirement.
2. Identify its release and dependencies.
3. Review architectural options and trade-offs.
4. Propose a design before major implementation.
5. Wait for approval on significant decisions.
6. Implement in small, testable increments.
7. Validate against PRD/SRS acceptance criteria.
8. Report tests, limitations and unresolved risks.

Do not make unapproved scope or technology changes.

## Current status

Repository initialization and project onboarding.

Do not generate application code or infrastructure
until the engineering owner approves the first task.

## Project governance

The engineering owner approves product scope,
architecture, cloud costs and major changes.

Codex is responsible for analysis, recommendations,
implementation and verification within approved scope.
