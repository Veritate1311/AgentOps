# Governance & Approvals — initial local action flow

Open a configured built-in under Tools, select a native agent with a current grant, enter its exact arguments and choose Request approval. Admins and Agent developers may propose; a different active workspace Admin or Approver must approve or reject. Rejection requires a reason. The requester opens Governance, inspects the decision and explicitly runs the approved local test. Approval alone performs no execution.

This path supports only UTC time and text statistics, including built-ins classified high risk. Direct high-risk tests remain denied. HTTP, database, knowledge-tool and MCP invocation, automatic Playground tool loops and configurable safety policies remain pending. Governance is marked Partial.

## Authorization and stored inputs

Proposals freeze the workspace, requester, agent revision, tool version, grant revision/byte limit, exact arguments, policy and deadline. Reviewers cannot edit arguments. Changed actions require a new request. Requesters see their own requests; active workspace Admins/Approvers see workspace requests and their exact inputs. Viewer status or global platform-admin status grants no additional review access.

Exact arguments and decision reasons are retained for that review audience. Queue summaries and audit events exclude them; successful direct tool tests retain no original input text. Do not submit secrets. This increment has no history deletion/retention management API. UI text displays submitted JSON as text.

Before review or resume, the server rechecks current account/membership/role, native agent state/revision, tool enablement/version and grant revision/limit. Relevant changes invalidate an open request. An approval never extends the original one-hour deadline. The requester may withdraw a pending or approved request. Rejected, expired, cancelled, invalidated and failed requests cannot execute.

## API and replay behavior

Base: `/api/workspaces/{workspace_id}/governance`.

- `GET /approvals`: status filter, limit 1–100 (default 25), offset and permission-filtered total; summaries omit arguments/reasons.
- `POST /approvals`: `agent_id`, `tool_id`, `arguments`, `request_id` UUID. Same UUID/body recovers the saved proposal; changed reuse returns 409.
- `GET /approvals/{id}`: authorized exact proposal, decision and result detail.
- `POST /approvals/{id}/decision`: `decision` approve/reject, optional `reason` (required for reject), plus the action proof below. A saved decision is immutable.
- `POST /approvals/{id}/cancel`: requester withdrawal with action proof.
- `POST /approvals/{id}/resume`: requester continuation with action proof; this consumes approval and saves the local result atomically.

Action proof is `expected_revision`, `action_fingerprint` from the displayed proposal and a client `request_id` UUID. Preserve the resume UUID and body after a transport failure. An identical retry recovers the terminal result without running again; competing or changed resume requests return 409. Current authorization/context is checked even for result recovery. A failed built-in consumes the approval and records a generic failure. This guarantee covers only the implemented local operations and transaction boundary.

Policy `manual-builtins-v1` permits at most 20 open requests per requester, 100 per workspace and 10,000 retained proposals per workspace. Transport is limited to 128,000 bytes, arguments to the current grant (at most 16,384 encoded JSON bytes), and reasons to 500 characters. Open requests are reconciled for expiry and context changes before queue filters and counts.

## Storage, migration and verification

Migration `eb54891df897` adds proposals, decisions and progress. PostgreSQL triggers reject proposal/decision UPDATE and DELETE. Downgrade to the previous revision is supported only before any approval history exists; otherwise it refuses rather than discard evidence. Restore a compatible backup or arrange an approved data retirement plan. Apply migrations through the normal local/deployment process before using the new API; verification used isolated databases and did not migrate application data.

See [design](plans/GOVERNANCE_APPROVALS.md), [ADR-015](decisions/ADR-015-governance-approvals.md) and [verification](evidence/governance/verification.md). Requirements include PRD UJ-05, SRS FR-GV-02/04 and FR-TL-02/04/05 on this manual path. Full R5 acceptance remains outstanding.

Reference patterns: [Foundry host-enforced tool approval](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/tools/use-toolbox-hosted-agent), [Microsoft function approvals](https://learn.microsoft.com/en-us/agent-framework/agents/tools/tool-approval) and [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts). AgentOps uses its own PostgreSQL queue; this is not a Foundry deployment or a durable LangGraph interrupt/checkpointer integration.
