# Playground — native execution increment

## What works

Select a native agent and saved draft or version, create a private session, send a test message, receive live streamed text, inspect recorded status/time/reported tokens, reload history and request cancellation. Instructions and model connection configuration are pinned when creating a session. Editing the original draft does not rewrite a session. External agents are excluded until invocation adapters are implemented. Tools and knowledge are not invoked by this graph.

This implements the first R3 execution slice mapped to SRS FR-RT-01–04. It does not complete all R3/full-product runtime requirements: human-decision pause/resume, durable queues, scheduling, webhooks, fallback and distributed workers remain later work. The initial Observability & Runs investigation view is now implemented over these private execution records; see RUNS.md. Full span tracing remains open.

## Enablement and cost boundary

The production entrypoint has no mock provider. Without live access, screens and session preparation work; sending is disabled. Real Azure validation/inference has not been performed and no paid calls were authorized in this implementation task.

Before enabling, the engineering owner must approve model access and usage limits. An operator then configures the existing workspace-scoped MODEL_CREDENTIAL_BINDINGS and:

```dotenv
PLAYGROUND_ENABLED=false
PLAYGROUND_MAX_OUTPUT_TOKENS=512
PLAYGROUND_TIMEOUT_SECONDS=45
```

Keep enabled=false until approval; changing it to true enables live billing-capable requests. Restart FastAPI after changing settings. The output cap is validated between 1 and 2048 tokens, timeout between 1 and 60 seconds. Effective output is the lower of the agent's requested maximum and server cap. Character/concurrency limits reduce exposure but are not provider invoice limits. Cancellation/disconnection can occur after the provider has performed billable work. The server makes no automatic retry; a deliberate new submission can incur new usage. Costs are Not calculated and absent token usage is Unknown, not zero.

A connection must have a configured credential reference, be enabled and match the pinned revision. Save the agent against the current connection before starting a new session if it has changed. Historical versions with old connection revisions are rejected, rather than upgraded. Existing unlinked references require selecting a workspace connection first. Model API/parameter compatibility is validated by the real provider only when live access is approved; an unsupported deployment/parameter fails safely.

## Lifecycle and persistence

Session creation and run admission have request UUIDs. Replaying an identical request returns its existing record; conflicting reuse returns 409. Run transitions are running → completed/failed/cancelled/interrupted. Partial text remains labeled with the terminal status. Only completed exchanges enter future model context. Twelve total submissions cap each session; create a new session when that or the 32,000-character context bound is reached. Prompts are limited to 8,000 characters and persisted output to 32,000 characters.

Status and text are streamed from persisted run snapshots, so reloading/reconnecting only observes an existing run. Closing a browser or switching sessions does not itself cancel billable work; use Cancel run. SSE verifies active membership and session validity during observation. Streaming responses use identity encoding/no-transform headers to prevent proxy compression buffering; the Next.js rewrite timeout is 75 seconds, above the 60-second maximum runtime deadline. Workers verify session/account/membership and the model connection while awaiting provider output; role revocation, expiry, logout, account disablement, archival, disabling the connection or changing its revision stops work. Rotating the authentication session also invalidates the old execution token; the user can start a fresh run from the new authenticated session. Permission checks are periodic, so revocation is bounded by the active polling/DB scheduling interval rather than instantaneous upstream cancellation.

Execution uses bounded in-process tasks, with one active run per user/workspace and two per workspace. No queue is installed. Graceful shutdown cancels/records interruption. Hard-crashed runs are recovered from stale heartbeats on the next scoped read after 90 seconds; they are not automatically replayed. This is recovery of evidence, not durable resume. Run/session records are private to the creating user, even for another workspace Admin. Later workspace observability audiences need their own policy.

## API inventory

- GET /api/workspaces/{workspace_id}/playground — permissions, execution gate/limits, latest 50 private sessions
- POST /api/workspaces/{workspace_id}/playground/sessions — pin agent/version/model configuration
- GET /api/workspaces/{workspace_id}/playground/sessions/{session_id} — pinned configuration and run history
- POST /api/workspaces/{workspace_id}/playground/sessions/{session_id}/runs — admit one idempotent run
- POST /api/workspaces/{workspace_id}/playground/sessions/{session_id}/runs/{run_id}/cancel
- GET /api/workspaces/{workspace_id}/playground/sessions/{session_id}/runs/{run_id}/events — authenticated same-origin SSE

Mutations require existing Origin/CSRF protection and Admin/Agent developer authority. Reads require active onboarded membership and exact private session ownership. API responses expose no provider credentials. New runtime records have an additive Alembic migration; rollback removes them, so take a backup before rolling back real history.

## Provider and network handling

Use the current Azure OpenAI v1 route with a deployment name, not a presumed model-name deployment. A dedicated SDK client uses max_retries=0, a request timeout, disabled redirects and no proxy-environment inheritance. Validate the public Azure resource origin again before invocation and reject DNS results containing non-global addresses. Custom gateways, private endpoints and sovereign-cloud destinations are outside the approved first contract. No server bearer credential is accepted in a URL.

LangGraph runs locally with a single async model node and custom stream events. Credentials are resolved only inside the provider adapter, not stored in graph state, run rows or session snapshots. LangSmith tracing is explicitly disabled. Raw provider errors are replaced with stable safe error codes; prompt/response content is excluded from audit metadata. This does not prevent an authorized user from placing sensitive content in their conversation, so normal environment retention/backup controls remain necessary before hosting.

Official references reviewed:

- [LangGraph streaming/custom events](https://docs.langchain.com/oss/python/langgraph/streaming)
- [LangGraph StateGraph](https://reference.langchain.com/python/langgraph/graphs/)
- [Maintained provider SDK and retry/timeout behavior](https://developers.openai.com/api/reference/python)
- [Azure OpenAI v1 endpoint contract](https://learn.microsoft.com/en-us/azure/foundry/foundry-models/concepts/endpoints)

LangGraph 1.3.5 and SDK 3.74.1 were resolved against the existing dependency lock without upgrading existing packages; the full new dependency graph is pinned. Offline SDK tests inspect real serialized requests using a mock transport. Guarded browser-test provider code lives only in backend/tests/e2e_server.py, which refuses to load without the test environment/database guard. It is never imported by the production app. Offline tests do not establish live Azure interoperability or billing behavior.
